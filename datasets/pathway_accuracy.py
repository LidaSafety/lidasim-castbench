#!/usr/bin/env python3
"""pathway_accuracy.py -- three levers to raise pathway-mapping accuracy, each
measured leave-one-out (LOO) on the 57-item corpus against the kNN baseline.

Lever 2  decompose -> invariant -> derive : the LLM extracts two categorical
         invariant components (actor locus, failed-control type); a DETERMINISTIC
         rule table maps them to the pathway (handles the leakage/proliferation
         split via locus). One hard 7-way guess -> two easy sub-classifications.
Lever 3  contrastive few-shot RAG         : retrieve the nearest LOO exemplar of
         EACH pathway (with its coded chain + discriminator) so the model sees the
         contrast, then pick.
Lever 4  self-consistency + abstention    : run lever 3 N times, majority vote,
         vote-margin = confidence -> accuracy-at-coverage curve.

Retrieval/embeddings are deterministic; the LLM makes the categorical/pick calls.
"""
import os, json, re, math, collections, urllib.request, threading
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from pathway_matcher import embed, obs_text

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = os.environ.get("AGENT_MODEL", "claude-sonnet-4-6")
PATHWAYS = ["foreign_free_riding", "enforcement_gap", "capability_leakage",
            "open_proliferation", "governance_lag", "rivalry_acceleration", "systemic_dependency"]
LOCI = ["foreign_out_of_jurisdiction", "domestic_covered", "specific_uncovered_recipient",
        "public_unbounded", "rival_states", "multiple_shared_dependency"]
CTRL = ["scope_coverage", "enforcement_authority", "containment_recall",
        "response_timeliness", "verification", "fallback_resilience"]
# pathway signature: (locus, control) + which control is decisive
SIG = {
 "foreign_free_riding":  ("foreign_out_of_jurisdiction", "scope_coverage"),
 "enforcement_gap":      ("domestic_covered", "enforcement_authority"),
 "capability_leakage":   ("specific_uncovered_recipient", "containment_recall"),
 "open_proliferation":   ("public_unbounded", "containment_recall"),
 "governance_lag":       ("domestic_covered", "response_timeliness"),
 "rivalry_acceleration": ("rival_states", "verification"),
 "systemic_dependency":  ("multiple_shared_dependency", "fallback_resilience"),
}
DISC = {
 "foreign_free_riding": "decisive actor is outside the regulating jurisdiction (out of scope, not merely unpunished)",
 "enforcement_gap": "violation is observable but no authority can impose consequences",
 "capability_leakage": "a covered holder loses control of a capability to a SPECIFIC uncovered actor",
 "open_proliferation": "capability enters a PUBLIC, unbounded channel; no holder remains to reach",
 "governance_lag": "the control exists but is too slow for how fast the hazard moves",
 "rivalry_acceleration": "reciprocal restraint cannot be verified, so actors accelerate",
 "systemic_dependency": "many actors share one component with no fallback, so one fault cascades",
}
_local = threading.local()


def anthropic(prompt, max_tokens=220):
    body = {"model": MODEL, "max_tokens": max_tokens, "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request("https://api.anthropic.com/v1/messages",
        data=json.dumps(body).encode(),
        headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01",
                 "content-type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=120) as r:
        d = json.loads(r.read().decode("utf-8", "replace"))
    return "".join(b.get("text", "") for b in d.get("content", []))


def parse_json(o):
    m = re.search(r"\{.*\}", o, re.S)
    try: return json.loads(m.group(0))
    except Exception: return {}


def wilson(k, n, z=1.96):
    if n == 0: return (0.0, 0.0, 0.0)
    p = k / n; d = 1 + z*z/n; c = (p + z*z/(2*n))/d
    h = (z/d)*math.sqrt(p*(1-p)/n + z*z/(4*n*n))
    return round(p, 3), round(max(0, c-h), 3), round(min(1, c+h), 3)


# ---------- lever 2: decompose -> derive ----------
def rank_from_components(locus, ctrl):
    scored = []
    for p, (sl, sc) in SIG.items():
        s = 2*(ctrl == sc) + 1*(locus == sl)
        scored.append((s, p))
    # containment tie-break by locus
    scored.sort(key=lambda x: -x[0])
    return [p for _, p in scored]


def decompose(item):
    p = ("Extract two categorical features of this governance failure.\n"
         f"ACTOR LOCUS (who the decisive actor is), one of: {', '.join(LOCI)}.\n"
         f"FAILED CONTROL (which closure link failed), one of: {', '.join(CTRL)}.\n\n"
         f"Situation: {obs_text(item)}\n\n"
         'Return ONLY JSON: {"locus":"<one>","control":"<one>"}.')
    d = parse_json(anthropic(p, 120))
    locus = d.get("locus", "") if d.get("locus") in LOCI else ""
    ctrl = d.get("control", "") if d.get("control") in CTRL else ""
    return rank_from_components(locus, ctrl), {"locus": locus, "control": ctrl}


# ---------- lever 3: contrastive few-shot RAG ----------
def contrastive_prompt(item, exemplars):
    ex = "\n".join(
        f"- {p}: e.g. \"{s}\" | chain: {g} -> {mv} -> {c} -> {e} | rule: {DISC[p]}"
        for p, (s, g, mv, c, e) in exemplars.items())
    return ("Assign the AI-governance case to exactly ONE of seven failure pathways, and a runner-up. "
            "Each pathway is a distinct failed governance closure link; use the discriminating rule.\n\n"
            f"Reference cases (one per pathway):\n{ex}\n\n"
            f"CASE TO CLASSIFY: {obs_text(item)}\n\n"
            'Return ONLY JSON: {"pathway":"<one>","secondary":"<one>","why":"<short>"}.')


def rag_pick(item, exemplars):
    d = parse_json(anthropic(contrastive_prompt(item, exemplars)))
    pri = d.get("pathway", "") if d.get("pathway") in PATHWAYS else ""
    sec = d.get("secondary", "") if d.get("secondary") in PATHWAYS else ""
    return pri, sec


def main():
    rows = [json.loads(l) for l in open(os.path.join(HERE, "chains.jsonl"))]
    for r in rows:
        r["_p"] = r["chain_label"]["pathway"]
        r["_s"] = r["chain_label"].get("pathway_secondary", "")
    X, backend = embed([obs_text(r) for r in rows])
    n = len(rows)
    gold = [r["_p"] for r in rows]
    goldset = [{r["_p"], r["_s"]} - {""} for r in rows]

    # baseline kNN LOO (deterministic)
    K = 5
    kb1 = kb2 = 0
    for i in range(n):
        s = X @ X[i]; s[i] = -1e9
        order = np.argsort(-s)[:K]
        votes = collections.Counter(rows[j]["_p"] for j in order).most_common()
        top2 = [p for p, _ in votes[:2]]
        kb1 += (votes[0][0] == gold[i]); kb2 += (gold[i] in top2)

    # precompute per-query contrastive exemplars (nearest LOO item of each pathway)
    def exemplars_for(i):
        out = {}
        s = X @ X[i]; s[i] = -1e9
        for p in PATHWAYS:
            idx = [j for j in range(n) if rows[j]["_p"] == p and j != i]
            if not idx: continue
            j = max(idx, key=lambda j: s[j])
            cl = rows[j]["chain_label"]
            out[p] = (obs_text(rows[j])[:120], cl["governance_gap"], cl["capability_movement"],
                      cl["control_failed"], cl["endpoint_or_harm"])
        return out

    pool = ThreadPoolExecutor(max_workers=8)
    # lever 2
    dec = list(pool.map(lambda i: decompose(rows[i]), range(n)))
    # lever 3
    rag = list(pool.map(lambda i: rag_pick(rows[i], exemplars_for(i)), range(n)))
    # lever 4: self-consistency of lever 3, N runs
    N = 5
    def sc_run(i):
        ex = exemplars_for(i)
        return [rag_pick(rows[i], ex)[0] for _ in range(N)]
    sc = list(pool.map(sc_run, range(n)))

    d1 = d2 = r1 = r2 = re_ = 0
    sc_rows = []
    for i in range(n):
        ranked, _ = dec[i]
        d1 += (ranked[0] == gold[i]); d2 += (gold[i] in ranked[:2])
        pri, sec = rag[i]
        r1 += (pri == gold[i]); r2 += (gold[i] in {pri, sec})
        re_ += (pri in goldset[i])  # either-match vs baseline 0.86
        votes = collections.Counter(sc[i]); (win, wc), = votes.most_common(1)
        sc_rows.append((win == gold[i], wc / N))

    # self-consistency accuracy-at-coverage
    sc_sorted = sorted(sc_rows, key=lambda x: -x[1])
    cov = []
    for c in (1.0, 0.8, 0.6, 0.4):
        k = max(1, int(round(c*n))); sub = sc_sorted[:k]
        cov.append({"coverage": round(k/n, 2), "n": k,
                    "accuracy": round(sum(a for a, _ in sub)/k, 3)})

    out = {"backend": backend, "n": n, "model": MODEL,
           "baseline_knn": {"top1": wilson(kb1, n), "top2": wilson(kb2, n)},
           "lever2_decompose_derive": {"top1": wilson(d1, n), "top2": wilson(d2, n)},
           "lever3_contrastive_rag": {"top1": wilson(r1, n), "top2": wilson(r2, n),
                                      "either_match": wilson(re_, n)},
           "lever4_self_consistency": {"top1_majority": wilson(sum(a for a, _ in sc_rows), n),
                                       "accuracy_at_coverage": cov}}
    json.dump(out, open(os.path.join(HERE, "pathway_accuracy_results.json"), "w"), indent=2)
    b = out
    print(f"backend {backend}  n={n}  N_selfconsistency={N}")
    print(f"  baseline kNN         top1 {b['baseline_knn']['top1'][0]}  top2 {b['baseline_knn']['top2'][0]}")
    print(f"  L2 decompose->derive top1 {b['lever2_decompose_derive']['top1'][0]}  top2 {b['lever2_decompose_derive']['top2'][0]}")
    print(f"  L3 contrastive RAG   top1 {b['lever3_contrastive_rag']['top1'][0]}  top2 {b['lever3_contrastive_rag']['top2'][0]}  either {b['lever3_contrastive_rag']['either_match'][0]}")
    print(f"  L4 self-consistency  top1 {b['lever4_self_consistency']['top1_majority'][0]}")
    for c in cov: print(f"       coverage {c['coverage']} (n={c['n']})  acc {c['accuracy']}")
    print("Saved -> pathway_accuracy_results.json")


if __name__ == "__main__":
    main()

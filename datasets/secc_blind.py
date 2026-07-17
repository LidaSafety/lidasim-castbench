#!/usr/bin/env python3
"""secc_blind.py -- FULLY BLIND, CROSS-MODEL re-certification (the follow-up the
paper names as needed). Differences from secc.py, both aimed at breaking the
self-reference the reviewer flags:

  1. BLIND: the judge is given NO codebook warrant and NO author-preferred
     alternative. For the two interpretive edges it must assign the pathway and
     the bottleneck ITSELF from the neutral label space, then we check whether its
     independent choice matches the coded label.
  2. CROSS-MODEL: the chains were coded with claude-sonnet-4-6; the judge here is
     a DIFFERENT model (claude-opus-4-8 by default). Same provider, different
     model/generation -- honest about that scope.

Edges: E1-E3 are entailment checks (does the source/summary support the step,
default-refute). E4/E5 survive iff the judge's OWN blind assignment equals the
coded pathway / bottleneck. Strict all-5 metric is unchanged.
"""
import json, os, re, math, urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
JUDGE = os.environ.get("SECC_JUDGE_MODEL", "claude-opus-4-8")   # != sonnet-4-6 coder
TAG = os.environ.get("RUN_TAG", "")
EDGES = ["gap->movement", "movement->control", "control->endpoint",
         "endpoint->pathway", "pathway->bottleneck"]

# neutral label space (names + plain definitions only -- no author discriminators)
PATHWAYS = {
 "foreign_free_riding": "the decisive actor operates outside the rule's jurisdiction",
 "enforcement_gap": "a violation is observable but no actor can sanction, pause, or revoke",
 "capability_leakage": "capability moves from a covered actor to an uncovered one via transfer/resale/routing",
 "open_proliferation": "capability is released/copied publicly so it cannot be monitored or recalled",
 "governance_lag": "capability changes faster than the evaluation/update cycle can respond",
 "rivalry_acceleration": "cooperation fails because actors cannot verify each other's restraint",
 "systemic_dependency": "many actors depend on one shared provider with no fallback",
}
LINKS = {
 "coverage": "the decisive actor is outside the rule's scope",
 "verification": "compliance cannot be independently checked",
 "enforcement": "violations carry no consequence / no authority to compel",
 "timeliness": "the response is too slow for how fast the hazard moves",
 "containment": "the capability cannot be recalled once released",
 "resilience": "no fallback, so one fault cascades",
}


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (round(p, 3), round((c - m) / d, 3), round((c + m) / d, 3))


def anthropic(prompt, max_tokens=400):
    body = {"model": JUDGE, "max_tokens": max_tokens, "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request("https://api.anthropic.com/v1/messages",
        data=json.dumps(body).encode(),
        headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01",
                 "content-type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=180) as r:
        return "".join(b.get("text", "") for b in json.loads(r.read().decode("utf-8", "replace")).get("content", []))


def parse(s):
    m = re.search(r"\{.*\}", s, re.S)
    try:
        return json.loads(m.group(0)) if m else {}
    except Exception:
        return {}


def judge_row(r):
    c = r["chain_label"]
    ex = r["source"]["excerpt"]
    summ = r["task_input"]["summary"]
    paths = "\n".join(f"- {k}: {v}" for k, v in PATHWAYS.items())
    links = "\n".join(f"- {k}: {v}" for k, v in LINKS.items())
    p = (
        "You are a skeptical, independent AI-governance reviewer. You are NOT given any preferred answer.\n"
        f"Source excerpt: \"{ex}\"\nSummary: {summ}\n\n"
        f"Chain steps as coded:\n  gap: {c['governance_gap']}\n  movement: {c['capability_movement']}\n"
        f"  failed control: {c['control_failed']}\n  endpoint: {c['endpoint_or_harm']}\n\n"
        "Answer four things, judging ONLY from the excerpt/summary and the neutral definitions below:\n"
        "1. e1 (gap->movement): does an unclosed gap plausibly permit that movement? ok/refuted.\n"
        "2. e2 (movement->control): does that movement make the named control fail? ok/refuted.\n"
        "3. e3 (control->endpoint): does the failed control plausibly yield that endpoint? ok/refuted.\n"
        "Default to 'refuted' if the excerpt does not support the step.\n\n"
        f"4. Independently choose the SINGLE best-fitting pathway:\n{paths}\n"
        f"5. Independently choose the SINGLE binding bottleneck link:\n{links}\n\n"
        'Return ONLY JSON: {"e1":"ok/refuted","e2":"...","e3":"...","pathway":"<one>","bottleneck":"<one>"}')
    o = parse(anthropic(p))
    return {
        "e1": str(o.get("e1", "refuted")).lower().startswith("ok"),
        "e2": str(o.get("e2", "refuted")).lower().startswith("ok"),
        "e3": str(o.get("e3", "refuted")).lower().startswith("ok"),
        "e4": str(o.get("pathway", "")).strip().lower() == c["pathway"].lower(),
        "e5": str(o.get("bottleneck", "")).strip().lower() == r["repair_label"]["bottleneck"].lower(),
        "judge_pathway": o.get("pathway", ""), "judge_bottleneck": o.get("bottleneck", ""),
        "coded_pathway": c["pathway"], "coded_bottleneck": r["repair_label"]["bottleneck"],
    }


def main():
    rows = [json.loads(l) for l in open(os.path.join(HERE, "chains.jsonl"))]
    pool = ThreadPoolExecutor(max_workers=6)
    verds = list(pool.map(judge_row, rows))
    per_edge = {e: [0, 0] for e in EDGES}
    certified = []
    for r, v in zip(rows, verds):
        vs = [v["e1"], v["e2"], v["e3"], v["e4"], v["e5"]]
        for e, ok in zip(EDGES, vs):
            per_edge[e][0] += int(ok); per_edge[e][1] += 1
        if all(vs):
            certified.append(r["id"])
    n = len(rows)
    out = {"coder_model": "claude-sonnet-4-6", "judge_model": JUDGE, "blind": True, "n": n,
           "edge_survival_blind_xmodel": {e: wilson(s, t) for e, (s, t) in per_edge.items()},
           "strict_certified_blind_xmodel": wilson(len(certified), n),
           "n_certified": len(certified),
           "rows": [{"id": r["id"], **{k: v[k] for k in ("e4", "e5", "judge_pathway",
                     "judge_bottleneck", "coded_pathway", "coded_bottleneck")}} for r, v in zip(rows, verds)]}
    json.dump(out, open(os.path.join(HERE, f"secc_blind_results{TAG}.json"), "w"), indent=2)
    print(f"--- BLIND CROSS-MODEL SECC (coder=sonnet-4-6, judge={JUDGE}) ---")
    for e in EDGES:
        p, lo, hi = out["edge_survival_blind_xmodel"][e]
        print(f"  {e:20} survives {p} [{lo},{hi}]")
    p, lo, hi = out["strict_certified_blind_xmodel"]
    print(f"  STRICT-CERTIFIED (all 5, blind+xmodel): {len(certified)}/{n} = {p} [{lo},{hi}]")
    print(f"Saved -> secc_blind_results{TAG}.json")


if __name__ == "__main__":
    main()

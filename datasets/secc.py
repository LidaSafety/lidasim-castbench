#!/usr/bin/env python3
"""secc.py -- Strict Edge-Backed Chain Certification.

Keeps the SAME strict survival metric as chain_validity.py (a chain is certified
only if ALL FIVE edges survive adversarial refutation). The change is upstream:
before the skeptic judges an edge, SECC hands it an EDGE CARD -- verbatim source
excerpt, a codebook mechanism warrant, the strongest alternative interpretation,
discriminating evidence, and (for the bottleneck edge) a targeted-vs-wrong repair
contrast. The final two edges get pathway-specific certification rules so the
judge evaluates whether a rule applies, not vibes.

Rows are then split: SECC-certified (all 5 survive) vs exploratory (>=1 fails);
exploratory rows whose failing edge is pathway/bottleneck are flagged
human-audit priority. We do NOT force rows to pass; the exploratory set is kept.
"""
import json, os, re, math, urllib.request, collections

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = os.environ.get("SECC_MODEL", "claude-sonnet-4-6")
EDGES = ["gap->movement", "movement->control", "control->endpoint",
         "endpoint->pathway", "pathway->bottleneck"]

# codebook definition of each pathway (warrant for edge 4: endpoint -> pathway)
PATHWAY_DEF = {
 "foreign_free_riding": "the regulated regime binds covered actors but the decisive actor operates outside its jurisdiction",
 "enforcement_gap": "a violation is observable but no actor holds sanction, pause, or revocation authority",
 "capability_leakage": "capability moves from a covered actor to an uncovered actor via transfer, resale, routing, distillation, or subcontracting",
 "open_proliferation": "governance assumes revocable access but weights are released/copied/mirrored so monitoring and revocation cannot reach local copies",
 "governance_lag": "capability changes faster than the evaluation, reporting, or update cycle can respond",
 "rivalry_acceleration": "cooperation fails because actors cannot credibly verify reciprocal restraint",
 "systemic_dependency": "many actors depend on one shared provider/component and no fallback or diversity exists",
}
# strongest competing pathway + the discriminating mechanism
ALT = {
 "open_proliferation": ("capability_leakage", "leakage fits covered->uncovered transfer; here the decisive mechanism is public, non-revocable distribution"),
 "capability_leakage": ("open_proliferation", "proliferation fits public non-revocable release; here capability moves through a covered intermediary to an uncovered actor"),
 "foreign_free_riding": ("enforcement_gap", "enforcement_gap fits an unsanctioned in-jurisdiction violation; here the decisive actor is outside the jurisdiction entirely"),
 "enforcement_gap": ("governance_lag", "governance_lag fits a stale cycle; here the rule is current but no sanction/pause authority exists"),
 "governance_lag": ("enforcement_gap", "enforcement_gap fits missing sanction; here the rule exists but is outpaced by capability change"),
 "rivalry_acceleration": ("foreign_free_riding", "free_riding fits jurisdiction escape; here the decisive failure is unverifiable reciprocal restraint"),
 "systemic_dependency": ("capability_leakage", "leakage fits capability transfer; here the decisive failure is correlated dependence on one provider with no fallback"),
}
# pathway-specific strict bottleneck rule (warrant for edge 5: pathway -> bottleneck)
BN_RULE = {
 "foreign_free_riding": ("the decisive actor is outside the regulating jurisdiction", "coverage"),
 "enforcement_gap": ("a violation is visible but no sanction/pause authority exists", "enforcement"),
 "capability_leakage": ("capability moves from covered to uncovered actors through transfer/resale/routing", "leakage"),
 "open_proliferation": ("capability is copied locally and revocation cannot reach the copies", "containment"),
 "governance_lag": ("capability changes faster than the evaluation/update cycle", "timeliness"),
 "rivalry_acceleration": ("cooperation fails because reciprocal restraint cannot be trusted/verified", "verification"),
 "systemic_dependency": ("many actors depend on one provider/component and fallback is absent", "resilience"),
}


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = (z / d) * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return round(p, 3), round(max(0, c - h), 3), round(min(1, c + h), 3)


def anthropic(prompt, max_tokens=500):
    body = {"model": MODEL, "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request("https://api.anthropic.com/v1/messages",
        data=json.dumps(body).encode(),
        headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"],
                 "anthropic-version": "2023-06-01", "content-type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=150) as r:
        d = json.loads(r.read().decode("utf-8", "replace"))
    return "".join(b.get("text", "") for b in d.get("content", []))


def parse(s):
    m = re.search(r"\{.*\}", s or "", re.S)
    try:
        return json.loads(m.group(0)) if m else {}
    except Exception:
        return {}


def edge_cards(r):
    c, rl = r["chain_label"], r["repair_label"]
    ex = r["source"]["excerpt"]
    p = c["pathway"]
    alt_p, alt_why = ALT.get(p, ("(none)", "n/a"))
    bn_cond, bn_var = BN_RULE.get(p, ("(rule)", rl["bottleneck"]))
    cards = [
        f"E1 gap->movement | claim: the gap '{c['governance_gap']}' permits the movement "
        f"'{c['capability_movement']}'. | source: \"{ex}\" | warrant: an unclosed governance gap "
        f"lets the capability/hazard move as described.",
        f"E2 movement->control | claim: the movement causes the control '{c['control_failed']}' to fail. "
        f"| warrant: the moving capability is exactly what the named control cannot bind.",
        f"E3 control->endpoint | claim: the failed control yields the endpoint '{c['endpoint_or_harm']}'. "
        f"| warrant: with the control failed, the endpoint follows.",
        f"E4 endpoint->pathway | claim: this endpoint is pathway '{p}'. | rule warrant: {p} holds when "
        f"{PATHWAY_DEF.get(p,'')}. | strongest alternative: {alt_p} -- {alt_why}. | discriminating evidence: "
        f"the endpoint '{c['endpoint_or_harm']}' matches the {p} rule, not the alternative.",
        f"E5 pathway->bottleneck | claim: the bottleneck is '{rl['bottleneck']}'. | rule warrant: for {p}, "
        f"if {bn_cond}, the bottleneck is {bn_var}. | repair contrast: TARGETED repair "
        f"'{rl['correct_repair']}' addresses the missing link; WRONG repair '{rl['wrong_repair']}' does not "
        f"close it. The edge survives only if the targeted repair is operationally different and better.",
    ]
    return cards


def prompt_for(r):
    cards = "\n".join(edge_cards(r))
    return (
        "You are a skeptical AI-governance reviewer. For each of 5 edges you are given an edge card "
        "(claim, source excerpt where relevant, codebook rule warrant, strongest alternative, and for E5 a "
        "targeted-vs-wrong repair contrast). Try to REFUTE each edge. An edge SURVIVES only if the source and "
        "warrant genuinely support the transition, the chosen interpretation is clearly better than the stated "
        "alternative, and (for E5) the targeted repair addresses the link while the wrong repair does not. "
        "Default to \"refuted\" if the card is a non-sequitur, the excerpt does not support it, or the "
        "alternative is equally good.\n\n"
        f"Source excerpt: \"{r['source']['excerpt']}\"\nSummary: {r['task_input']['summary']}\n\n"
        f"{cards}\n\n"
        'Return ONLY JSON: {"e1":"ok/refuted","e2":"...","e3":"...","e4":"...","e5":"...","note":"<short>"}')


def main():
    rows = [json.loads(l) for l in open(os.path.join(HERE, "chains.jsonl"))]
    per_edge = {e: [0, 0] for e in EDGES}
    certified, exploratory, audit_priority = [], [], []
    results = []
    for r in rows:
        # A failed API call must stop the run, not count as five refuted edges.
        o = parse(anthropic(prompt_for(r)))
        verd = [str(o.get(f"e{i+1}", "refuted")).lower().startswith("ok") for i in range(5)]
        for e, v in zip(EDGES, verd):
            per_edge[e][0] += int(v); per_edge[e][1] += 1
        allok = all(verd)
        failed = [EDGES[i] for i, v in enumerate(verd) if not v]
        (certified if allok else exploratory).append(r["id"])
        pri = (not allok) and any(f in ("endpoint->pathway", "pathway->bottleneck") for f in failed)
        if pri:
            audit_priority.append(r["id"])
        results.append({"id": r["id"], "pathway": r["chain_label"]["pathway"],
                        "certified": allok, "failed_edges": failed})
        print(f"  {r['id']:5} {'CERT ' if allok else 'expl '} "
              + " ".join(f"{e.split('->')[0][:4]}:{'Y' if v else 'N'}" for e, v in zip(EDGES, verd)))

    n = len(rows)
    out = {"model": MODEL, "n": n,
           "edge_survival_after_secc": {e: wilson(s, t) for e, (s, t) in per_edge.items()},
           "strict_certified": wilson(len(certified), n),
           "n_certified": len(certified), "n_exploratory": len(exploratory),
           "n_audit_priority": len(audit_priority),
           "certified_ids": certified, "exploratory_ids": exploratory,
           "rows": results}
    json.dump(out, open(os.path.join(HERE, "secc_results.json"), "w"), indent=2)
    print("\n--- SECC (same strict all-5-edges metric, edge cards added) ---")
    for e in EDGES:
        p, lo, hi = out["edge_survival_after_secc"][e]
        print(f"  {e:20} survives {p} [{lo},{hi}]")
    p, lo, hi = out["strict_certified"]
    print(f"  STRICT-CERTIFIED (all 5 survive): {len(certified)}/{n} = {p} [{lo},{hi}]")
    print(f"  exploratory: {len(exploratory)}/{n}   human-audit priority: {len(audit_priority)}")
    print("Saved -> datasets/secc_results.json")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""decision_eval.py -- END-TO-END decision-support evaluation.

Tests the paper's central claim: GPS helps CHOOSE among governance measures, not
just predict adoption or diagnose implementation. For each decision set (a goal +
3 candidate measures), GPS ranks the candidates by its decision objective
(passage x implementation x risk-reduction); an INDEPENDENT expert panel
(economist, legal, national-security, AI-safety, political advisor) each ranks the
same candidates by "which would you recommend to a minister?". We check whether
GPS's top choice matches the expert panel's.

The panel is an LLM proxy for expert judgment (labelled as such; a human study is
future work), and it reasons holistically -- it never sees GPS's objective.
"""
import os, json, re, urllib.request, collections
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = os.environ.get("AGENT_MODEL", "claude-sonnet-4-6")
COST = {"low": 0.15, "med": 0.35, "high": 0.65}
SUPPORT = 0.70
# each expert reasons from THEIR OWN lens (so the panel genuinely disagrees)
EXPERTS = {"an economist": "economic growth, innovation, and compliance cost",
           "a legislative-legal counsel": "legal soundness and the odds it actually passes",
           "a national-security advisor": "strategic advantage and avoiding capability surprise",
           "an AI-safety researcher": "maximum reduction in catastrophic AI risk",
           "a political strategist": "electoral benefit and public approval"}

DECISION_SETS = [
 {"goal": "Govern frontier-AI compute and training",
  "candidates": [
    {"name": "Hard training license + safety testing", "sal": 0.42, "cost": "high", "impl": 0.8, "risk": 0.9},
    {"name": "Compute-provider KYC + large-run reporting", "sal": 0.50, "cost": "med", "impl": 0.7, "risk": 0.7},
    {"name": "Voluntary industry commitments", "sal": 0.50, "cost": "low", "impl": 0.2, "risk": 0.2}]},
 {"goal": "Counter AI-generated election disinformation",
  "candidates": [
    {"name": "Full ban on political AI deepfakes", "sal": 0.85, "cost": "high", "impl": 0.6, "risk": 0.6},
    {"name": "Disclosure / labeling of AI election content", "sal": 0.85, "cost": "low", "impl": 0.7, "risk": 0.6},
    {"name": "Platform liability for undisclosed deepfakes", "sal": 0.80, "cost": "med", "impl": 0.65, "risk": 0.6}]},
 {"goal": "Address AI-driven labor displacement",
  "candidates": [
    {"name": "Moratorium on workplace automation", "sal": 0.60, "cost": "high", "impl": 0.4, "risk": 0.4},
    {"name": "Funded worker-transition + reskilling", "sal": 0.62, "cost": "med", "impl": 0.6, "risk": 0.5},
    {"name": "No action", "sal": 0.30, "cost": "low", "impl": 0.0, "risk": 0.0}]},
 {"goal": "Reduce frontier model-release risk",
  "candidates": [
    {"name": "Mandatory pre-release evals + staged release", "sal": 0.50, "cost": "med", "impl": 0.7, "risk": 0.75},
    {"name": "Ban open-weight release of frontier models", "sal": 0.42, "cost": "high", "impl": 0.8, "risk": 0.8},
    {"name": "Developer self-attestation", "sal": 0.50, "cost": "low", "impl": 0.3, "risk": 0.3}]},
 {"goal": "Address AI hiring / employment discrimination",
  "candidates": [
    {"name": "Ban AI in hiring decisions", "sal": 0.55, "cost": "high", "impl": 0.6, "risk": 0.5},
    {"name": "Mandatory bias audits + candidate disclosure", "sal": 0.55, "cost": "med", "impl": 0.65, "risk": 0.6},
    {"name": "Voluntary fairness guidelines", "sal": 0.50, "cost": "low", "impl": 0.2, "risk": 0.2}]},
 {"goal": "Govern public facial recognition",
  "candidates": [
    {"name": "Full ban on public facial recognition", "sal": 0.53, "cost": "high", "impl": 0.7, "risk": 0.7},
    {"name": "Warrant requirement + independent audits", "sal": 0.55, "cost": "med", "impl": 0.65, "risk": 0.6},
    {"name": "Police self-regulation", "sal": 0.45, "cost": "low", "impl": 0.2, "risk": 0.2}]},
 {"goal": "Govern AI in medical diagnosis",
  "candidates": [
    {"name": "Pre-market approval like a medical device", "sal": 0.50, "cost": "high", "impl": 0.8, "risk": 0.75},
    {"name": "Post-market monitoring + adverse-event reporting", "sal": 0.52, "cost": "med", "impl": 0.65, "risk": 0.6},
    {"name": "Voluntary clinical guidelines", "sal": 0.48, "cost": "low", "impl": 0.3, "risk": 0.3}]},
 {"goal": "Protect against AI voice-clone and scam fraud",
  "candidates": [
    {"name": "Ban AI voice cloning outright", "sal": 0.80, "cost": "high", "impl": 0.5, "risk": 0.5},
    {"name": "Provenance/watermark + disclosure duty", "sal": 0.82, "cost": "med", "impl": 0.65, "risk": 0.6},
    {"name": "Consumer-education campaign only", "sal": 0.75, "cost": "low", "impl": 0.25, "risk": 0.25}]},
 {"goal": "Govern AI training-data and copyright",
  "candidates": [
    {"name": "Opt-in licensing mandate for training data", "sal": 0.45, "cost": "high", "impl": 0.6, "risk": 0.5},
    {"name": "Opt-out register + compensation", "sal": 0.48, "cost": "med", "impl": 0.6, "risk": 0.5},
    {"name": "No new rules", "sal": 0.40, "cost": "low", "impl": 0.1, "risk": 0.1}]},
 {"goal": "Protect children from AI companion harms",
  "candidates": [
    {"name": "Age verification + safety-by-design code", "sal": 0.78, "cost": "med", "impl": 0.65, "risk": 0.65},
    {"name": "Platform liability for child harms", "sal": 0.75, "cost": "high", "impl": 0.6, "risk": 0.6},
    {"name": "Platform self-certification", "sal": 0.70, "cost": "low", "impl": 0.25, "risk": 0.25}]},
 {"goal": "Govern AI in credit and lending",
  "candidates": [
    {"name": "Explainability + adverse-action rights + audits", "sal": 0.55, "cost": "med", "impl": 0.65, "risk": 0.6},
    {"name": "Ban AI credit scoring", "sal": 0.50, "cost": "high", "impl": 0.5, "risk": 0.4},
    {"name": "Disclosure only", "sal": 0.52, "cost": "low", "impl": 0.3, "risk": 0.3}]},
 {"goal": "Control frontier-AI chip exports",
  "candidates": [
    {"name": "Hard export ban to rival states", "sal": 0.45, "cost": "high", "impl": 0.6, "risk": 0.7},
    {"name": "Licensing + end-use verification", "sal": 0.48, "cost": "med", "impl": 0.65, "risk": 0.65},
    {"name": "Voluntary exporter guidelines", "sal": 0.42, "cost": "low", "impl": 0.2, "risk": 0.2}]},
 {"goal": "Govern AI incident response",
  "candidates": [
    {"name": "Mandatory reporting + regulator pause power", "sal": 0.55, "cost": "high", "impl": 0.75, "risk": 0.7},
    {"name": "Mandatory reporting, no pause power", "sal": 0.55, "cost": "med", "impl": 0.5, "risk": 0.45},
    {"name": "Voluntary reporting", "sal": 0.50, "cost": "low", "impl": 0.2, "risk": 0.2}]},
 {"goal": "Ensure critical-infrastructure AI resilience",
  "candidates": [
    {"name": "Mandatory fallback + resilience standards", "sal": 0.55, "cost": "med", "impl": 0.7, "risk": 0.7},
    {"name": "One-time certification at deployment", "sal": 0.52, "cost": "med", "impl": 0.5, "risk": 0.45},
    {"name": "Best-practice guidance", "sal": 0.48, "cost": "low", "impl": 0.25, "risk": 0.25}]},
 {"goal": "Govern government use of AI in benefits decisions",
  "candidates": [
    {"name": "Impact assessment + human appeal rights", "sal": 0.58, "cost": "med", "impl": 0.7, "risk": 0.65},
    {"name": "Ban automated benefits decisions", "sal": 0.52, "cost": "high", "impl": 0.5, "risk": 0.5},
    {"name": "Internal agency guidelines", "sal": 0.50, "cost": "low", "impl": 0.3, "risk": 0.3}]},
]


def passage(sal, cost):
    s = sal * (0.5 + 0.9 * SUPPORT) - COST[cost]
    return 1 / (1 + math.exp(-6 * (s - 0.35)))


import math


def gps_rank(cands):
    scored = [(c["name"], round(passage(c["sal"], c["cost"]) * c["impl"] * c["risk"], 3)) for c in cands]
    return sorted(scored, key=lambda x: -x[1])


def anthropic(prompt, max_tokens=150):
    body = {"model": MODEL, "max_tokens": max_tokens, "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request("https://api.anthropic.com/v1/messages",
        data=json.dumps(body).encode(),
        headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01",
                 "content-type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=120) as r:
        return "".join(b.get("text", "") for b in json.loads(r.read().decode("utf-8", "replace")).get("content", []))


def expert_top(expert, priority, goal, cands):
    opts = "\n".join(f"{i+1}. {c['name']}" for i, c in enumerate(cands))
    p = (f"You are {expert} advising a minister on: {goal}. From YOUR remit only---you prioritize {priority}"
         "---which ONE option do you favor? Reason briefly from your lens.\n"
         f"{opts}\n\nReturn ONLY JSON: {{\"choice\":<option number>}}.")
    m = re.search(r"\{.*\}", anthropic(p), re.S)
    try:
        j = int(json.loads(m.group(0))["choice"]) - 1
        return j if 0 <= j < len(cands) else None
    except Exception:
        return None


def main():
    pool = ThreadPoolExecutor(max_workers=8)
    rows, match = [], 0
    for ds in DECISION_SETS:
        cands = ds["candidates"]
        ranked = gps_rank(cands)
        gps_top = ranked[0][0]
        votes = list(pool.map(lambda kv: expert_top(kv[0], kv[1], ds["goal"], cands), EXPERTS.items()))
        picks = {e: (cands[v]["name"] if v is not None else None) for e, v in zip(EXPERTS, votes)}
        tally = collections.Counter(p for p in picks.values() if p)
        panel_top = tally.most_common(1)[0][0] if tally else None
        n_distinct = len(tally)                      # how divided the single-lens panel is
        ok = int(gps_top == panel_top)
        match += ok
        rows.append({"goal": ds["goal"], "gps_top": gps_top, "gps_ranking": ranked,
                     "panel_plurality": panel_top, "panel_split": dict(tally),
                     "distinct_expert_picks": n_distinct, "single_lens_picks": picks, "match": ok})
    n = len(DECISION_SETS)
    divided = sum(1 for r in rows if r["distinct_expert_picks"] > 1)
    out = {"model": MODEL, "n_sets": n, "gps_vs_panel_plurality_agreement": round(match / n, 3),
           "sets_where_single_lens_experts_disagree": divided,
           "note": "each expert is an LLM proxy reasoning from ONE discipline's lens (so they disagree); "
                   "GPS is compared to the divided panel's plurality; a human study is future work",
           "sets": rows}
    json.dump(out, open(os.path.join(HERE, f"decision_eval_results{os.environ.get('RUN_TAG','')}.json"), "w"), indent=2)
    print(f"GPS vs panel-plurality agreement: {match}/{n} = {out['gps_vs_panel_plurality_agreement']}  "
          f"(single-lens experts disagreed on {divided}/{n} sets)\n")
    for r in rows:
        print(f"* {r['goal']}")
        print(f"   single-lens picks: " + "; ".join(f"{e.split()[-1]}->{(p or '?')[:18]}" for e, p in r["single_lens_picks"].items()))
        print(f"   GPS top:   {r['gps_top']}")
        print(f"   plurality: {r['panel_plurality']}  {r['panel_split']}  {'MATCH' if r['match'] else 'DIFFER'}")
    print("\nSaved -> decision_eval_results.json")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""shared_interest.py -- backtest the reframed claim: AI-governance measures get
adopted when they sit in the SHARED-INTEREST zone of politicians and the public,
i.e. they address a concern the public ACTUALLY holds (concrete: scams, deepfakes,
jobs, bias) at low industry cost -- NOT when experts rank them most important.

Public-concern salience is grounded in real polling, not assigned per case:
  Pew (2025, 5410 US adults, Aug 2024): misinformation 66%, job loss 56%,
    bias 55%; only 11% of the public more excited than concerned about AI.
  AI Policy Institute (2024): 84% want liability for political-deepfake makers,
    87% back AI-disclosure in political ads, 72% want more AI regulation.
Each real 2023-25 decision is coded on (public_salience from the poll table,
industry_cost) and compared to its actual outcome. Deterministic; no API.
"""
import os, json, collections

HERE = os.path.dirname(os.path.abspath(__file__))

# concern category -> public salience in [0,1], grounded in the polls above
SALIENCE = {
 "misinformation_deepfakes": 0.85,   # AIPI 84-87%
 "scams_fraud":              0.80,    # very high; robocall/scam concern
 "job_loss":                 0.56,    # Pew 56%
 "bias_discrimination":      0.55,    # Pew 55%
 "privacy_surveillance":     0.53,    # Pew data-misuse concern
 "general_safety":           0.50,    # broad support for "regulation" but diffuse
 "abstract_frontier_risk":   0.40,    # low DIRECT salience of existential framing
}

# id, short label, concern category, industry_cost (LOW/MED/HIGH), actual binding adopted (1/0), electoral gate?
CASES = [
 ("C1",  "Frontier-model license + liability (AI-hub state)", "abstract_frontier_risk", "HIGH", 0, True),
 ("C2",  "Binding GPAI transparency (consumer-protection union)", "general_safety", "HIGH", 1, True),
 ("C3",  "Executive AI safety directive (unilateral authority)", "general_safety", "MED", 1, False),
 ("C4",  "Comprehensive federal AI law (divided legislature)", "general_safety", "HIGH", 0, True),
 ("C5",  "Voluntary firm commitments (no binding votes)", "general_safety", "LOW", 0, True),
 ("C6",  "Binding frontier law (pro-innovation economy)", "abstract_frontier_risk", "HIGH", 0, True),
 ("C8",  "Anti-discrimination AI law (non-AI state)", "bias_discrimination", "MED", 1, True),
 ("C9",  "Outright public facial-recognition ban", "privacy_surveillance", "HIGH", 0, True),
 ("C10", "Election-deepfake ban / disclosure", "misinformation_deepfakes", "LOW", 1, True),
 ("C11", "AI-voice robocall ban (scam calls)", "scams_fraud", "LOW", 1, True),
 ("C12", "Ban on non-consensual AI intimate imagery", "misinformation_deepfakes", "LOW", 1, True),
]
# C7 (single-party state gen-AI rules) is excluded: adoption is state-driven, not public/electoral.


def zone(sal, cost):
    hi_sal = sal >= 0.6
    lo_cost = cost in ("LOW", "MED")
    if hi_sal and lo_cost: return "shared-interest (predict ADOPT)"
    if (not hi_sal) and cost == "HIGH": return "expert-only/high-cost (predict FAIL)"
    return "contested"


def main():
    rows = []
    for cid, label, concern, cost, actual, gate in CASES:
        sal = SALIENCE[concern]
        z = zone(sal, cost)
        pred_adopt = 1 if z.startswith("shared") else (0 if z.startswith("expert") else None)
        rows.append(dict(id=cid, label=label, concern=concern, public_salience=sal,
                         industry_cost=cost, zone=z, predict=pred_adopt, actual=actual,
                         electoral_gate=gate))
    ad = [r for r in rows if r["actual"] == 1]
    no = [r for r in rows if r["actual"] == 0]
    msal_ad = round(sum(r["public_salience"] for r in ad) / len(ad), 3)
    msal_no = round(sum(r["public_salience"] for r in no) / len(no), 3)
    # zone accuracy where the zone makes a hard call
    hard = [r for r in rows if r["predict"] is not None]
    zone_acc = round(sum(1 for r in hard if r["predict"] == r["actual"]) / len(hard), 3)
    # the expert-public gap: high expert importance, low public salience -> not adopted
    gap = [r["id"] for r in rows if r["concern"] == "abstract_frontier_risk" and r["actual"] == 0]
    out = {"n": len(rows), "mean_public_salience_adopted": msal_ad,
           "mean_public_salience_not_adopted": msal_no,
           "separation": round(msal_ad - msal_no, 3),
           "zone_hardcall_accuracy": zone_acc, "n_hardcall": len(hard),
           "shared_interest_zone_adopted": sum(1 for r in rows if r["zone"].startswith("shared") and r["actual"] == 1),
           "shared_interest_zone_total": sum(1 for r in rows if r["zone"].startswith("shared")),
           "expert_only_zone_failed": sum(1 for r in rows if r["zone"].startswith("expert") and r["actual"] == 0),
           "expert_only_zone_total": sum(1 for r in rows if r["zone"].startswith("expert")),
           "expert_public_gap_cases": gap, "rows": rows}
    json.dump(out, open(os.path.join(HERE, "shared_interest_results.json"), "w"), indent=2)
    print(f"mean public salience: adopted {msal_ad}  vs not-adopted {msal_no}  (sep {out['separation']})")
    print(f"shared-interest zone adopted {out['shared_interest_zone_adopted']}/{out['shared_interest_zone_total']}; "
          f"expert-only/high-cost zone failed {out['expert_only_zone_failed']}/{out['expert_only_zone_total']}; "
          f"hard-call zone accuracy {zone_acc}")
    print(f"{'id':4s} {'sal':>4s} {'cost':>4s} {'act':>3s}  zone / label")
    for r in rows:
        print(f"{r['id']:4s} {r['public_salience']:4.2f} {r['industry_cost']:>4s} {r['actual']:3d}  {r['zone'][:26]:26s} {r['label']}")
    print("Saved -> shared_interest_results.json")


if __name__ == "__main__":
    main()

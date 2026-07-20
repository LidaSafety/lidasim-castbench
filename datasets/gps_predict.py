#!/usr/bin/env python3
"""gps_predict.py -- the GPS trajectory-prediction half. For a proposal, GPS emits a
pre-cutoff, pre-specified prediction of world-state trajectories from a GENERAL
policy-archetype -> mechanism map grounded in Cast's failure pathways -- NOT tuned to
any single episode's outcome. The same archetype makes the same prediction for any
matching proposal, so scoring it against the observed DiD label is a real test, not a
restatement of the answer.

Mechanism logic (Cast-derived, general):
  export_restriction on a covered flow F->T:
     - the covered flow F->T falls sharply (binding restriction)                [large, down]
     - trade reroutes to third countries (Cast: capability_leakage / free-riding) [moderate, up]
  domestic_subsidy (e.g., CHIPS): domestic innovation & capacity rise (long lag) [moderate, up]
  mandate_with_enforcement_gap: covered behavior falls only slightly (leaks)     [small, down]

Attaches predictions to stage3_episodes.json with source='gps_mechanism' (so they are
scored, unlike the earlier placeholder). No outcome is consulted.
"""
import os, json

HERE = os.path.dirname(os.path.abspath(__file__))
EP = os.path.join(HERE, "stage3_episodes.json")

ARCHETYPES = {
 "export_restriction": {
   "trade": {"direction": "down", "magnitude_bin": "large", "horizon_months": 24,
             "rationale": "binding restriction on the covered flow; Cast pathway = "
                          "capability_leakage (direct flow falls, reroutes to third countries)",
             "secondary": {"reroute": {"direction": "up", "magnitude_bin": "moderate",
                                       "horizon_months": 18}}},
 },
 "domestic_subsidy": {
   "innovation": {"direction": "up", "magnitude_bin": "moderate", "horizon_months": 48,
                  "rationale": "capacity/R&D subsidy raises domestic innovation with a long lag"},
   "employment": {"direction": "up", "magnitude_bin": "small", "horizon_months": 36,
                  "rationale": "construction/operations hiring in covered industries"},
 },
 "mandate_with_enforcement_gap": {
   "safety": {"direction": "down", "magnitude_bin": "small", "horizon_months": 24,
              "rationale": "covered behavior improves only slightly; Cast pathway = enforcement_gap"},
 },
}


def predict(episode):
    arch = episode.get("policy_archetype")
    spec = ARCHETYPES.get(arch)
    if not spec:
        return {}
    preds = {}
    for traj, p in spec.items():
        preds[traj] = {"direction": p["direction"], "magnitude_bin": p["magnitude_bin"],
                       "horizon_months": p["horizon_months"], "source": "gps_mechanism",
                       "archetype": arch, "rationale": p["rationale"]}
        if "secondary" in p:
            preds[traj]["secondary"] = p["secondary"]
    return preds


def main():
    eps = json.load(open(EP))
    for ep in eps:
        if not ep.get("policy_archetype"):
            # classify the Oct-2022 controls as an export restriction (pre-cutoff fact)
            if "export_control" in ep.get("episode_id", "") or "export" in (ep.get("provenance") or ""):
                ep["policy_archetype"] = "export_restriction"
        gp = predict(ep)
        if gp:
            ep["predictions"] = gp
            print(f"{ep['episode_id']}: archetype={ep['policy_archetype']}")
            for t, p in gp.items():
                print(f"   GPS predicts {t}: {p['direction']}/{p['magnitude_bin']} "
                      f"@{p['horizon_months']}mo -- {p['rationale'][:60]}")
    json.dump(eps, open(EP, "w"), indent=2)
    print("Saved GPS predictions -> stage3_episodes.json")


if __name__ == "__main__":
    main()

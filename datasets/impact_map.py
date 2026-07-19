#!/usr/bin/env python3
"""impact_map.py -- for a proposed policy, GPS maps the consequences: WHO/WHAT could
cause it to fail (the actor + the failure pathway from Cast), WHO is affected and
HOW POSITIVELY OR NEGATIVELY (the citizen groups' net impact + the outcome
dimensions). This turns the abstract 'failure pathway' into a concrete map of
cause, affected parties, and signed impact. Deterministic; reuses gps_agents.

For each policy we record:
  cause   : who/what triggers the failure, and via which pathway
  helped  : groups the measure helps (+) and on which dimension
  harmed  : groups it burdens (-) and on which dimension
  outcomes: signed effect on the Stage-3 dimensions (jobs/cost/safety/innovation)
"""
import os, json
from gps_agents import CITIZENS, MEASURES, public_opinion

HERE = os.path.dirname(os.path.abspath(__file__))

# who/what causes the failure (Cast actor + pathway) + who is harmed if it fails / helped if it works
CAUSE = {
 "frontier_license": {
   "pathway": "capability leakage",
   "who_causes": "an insider or subcontractor at a covered lab moves model weights to an uncovered actor abroad",
   "harmed_if_fails": "national security, allied states, the labs' own IP",
   "helped_if_works": "consumers and parents (fewer unsafe deployments), public oversight"},
 "deepfake_ban": {
   "pathway": "enforcement gap",
   "who_causes": "platforms hosting synthetic media face no binding penalty or takedown duty",
   "harmed_if_fails": "scam and fraud victims, especially older and less-technical people",
   "helped_if_works": "the general public, election integrity, fraud targets"},
}


def signed(effect):
    pos = {d: v for d, v in effect.items() if v > 0.05}
    neg = {d: v for d, v in effect.items() if v < -0.05}
    return pos, neg


def main():
    out = {}
    for m in MEASURES:
        _, detail = public_opinion(m)
        helped = {g: v for g, v in detail.items() if v > 0.05}
        harmed = {g: v for g, v in detail.items() if v < -0.05}
        pos, neg = signed(MEASURES[m]["effect"])
        out[m] = {"cause": CAUSE.get(m, {}),
                  "helped_groups": helped, "harmed_groups": harmed,
                  "positive_outcomes": pos, "negative_outcomes": neg}
        c = CAUSE.get(m, {})
        print(f"\n=== {m}: consequence map ===")
        print(f"  CAUSES failure: {c.get('who_causes','')}  ->  {c.get('pathway','')}")
        print(f"  HARMED if it fails: {c.get('harmed_if_fails','')}")
        print(f"  HELPED if it works: {c.get('helped_if_works','')}")
        print(f"  affected groups (+): {helped}")
        print(f"  affected groups (-): {harmed}")
        print(f"  positive outcomes: {pos}   negative outcomes: {neg}")
    json.dump(out, open(os.path.join(HERE, "impact_map_results.json"), "w"), indent=2)
    print("\nSaved -> impact_map_results.json")


if __name__ == "__main__":
    main()

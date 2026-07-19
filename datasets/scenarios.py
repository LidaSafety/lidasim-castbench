#!/usr/bin/env python3
"""scenarios.py -- apply GPS's four questions to high-stakes, socially-important
scenarios (job loss, GPU/chip export, military-AI/war, deepfake scams). For each we
report GPS's recommended measure, whether it will PASS (adoption probability from
the shared-interest model), whether it will WORK (composite = passage x impl x
risk), the governance pathway it must close if the naive strong version is chosen,
and the social stake. Deterministic and reproducible; reuses the adoption model in
decision_eval.py. Numbers are model outputs on author-coded measure attributes
(the same coding scheme as the 15 decision sets), not real-world probabilities.
"""
import os, json
from decision_eval import passage, COST   # shared-interest passage model + cost grades

HERE = os.path.dirname(os.path.abspath(__file__))

# scenario: (social stake, recommended measure, sal, cost, impl, risk,
#            naive strong alternative, its pathway if chosen, its bottleneck, targeted repair)
SCEN = [
 ("Job loss / labor displacement",
  "Funded worker-transition + reskilling", 0.62, "med", 0.6, 0.5,
  "Moratorium on workplace automation", "governance_lag", "timeliness",
  "phase-in + transition funding tied to displacement data"),
 ("GPU / AI-chip export control",
  "Export licensing + end-use verification", 0.48, "med", 0.65, 0.65,
  "Hard export ban to rival states", "capability_leakage", "coverage",
  "third-country routing controls + on-site end-use checks"),
 ("Military AI / autonomous-weapons escalation (war)",
  "Human-control mandate + testing/verification", 0.50, "med", 0.6, 0.6,
  "Binding treaty banning lethal autonomous weapons", "rivalry_acceleration", "verification",
  "verifiable test/inspection regime before any restraint pledge"),
 ("Deepfake voice-clone scams / fraud",
  "Provenance/watermark + disclosure duty", 0.80, "med", 0.6, 0.6,
  "Full ban on synthetic voices", "enforcement_gap", "enforcement",
  "platform liability + takedown + provenance standards"),
]


def sigmoid_pass(sal, cost):
    return round(passage(sal, cost), 2)


def main():
    rows = []
    print(f"{'scenario':44s} {'pass':>5s} {'work':>5s}  recommended / (naive fails via)")
    for stake, rec, sal, cost, impl, risk, naive, pathway, bottleneck, repair in SCEN:
        p = sigmoid_pass(sal, cost)                 # Q1: will it pass?
        composite = round(p * impl * risk, 2)       # Q1 x Q2: achievable AND effective
        rows.append({"scenario": stake, "recommended": rec,
                     "adoption_prob": p, "composite": composite,
                     "naive_strong_option": naive, "naive_failure_pathway": pathway,
                     "bottleneck": bottleneck, "targeted_repair": repair})
        print(f"{stake:44s} {p:>5.2f} {composite:>5.2f}  {rec}")
        print(f"{'':44s}       (naive: {naive} -> {pathway}/{bottleneck}; fix: {repair})")
    json.dump({"note": "GPS four-question output on high-stakes scenarios; deterministic; "
               "author-coded measure attributes, model outputs not real-world probabilities.",
               "scenarios": rows}, open(os.path.join(HERE, "scenarios_results.json"), "w"), indent=2)
    print("Saved -> scenarios_results.json")


if __name__ == "__main__":
    main()

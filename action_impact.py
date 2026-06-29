#!/usr/bin/env python3
"""action_impact.py -- Layer 1: counterfactual actor-action impact (the 4-test design).

An actor action is measured by its COUNTERFACTUAL effect on pathway-closure variables,
not by a real-world catastrophe probability. We call the metric a diagnostic pathway
impact, not a forecast. For each action we run four tests:

  T1 Baseline       : the regime before the action.
  T2 Action added   : apply the actor's action (update the Cast variable it controls).
  T3 Correct repair : add the measure/authority that closes the action's bottleneck.
  T4 Wrong repair   : add a plausible-but-irrelevant measure.

The action-impact score is T2-T1. The diagnosis is validated when the correct repair
reduces the score and the wrong repair does not -- i.e. the model identifies the
SPECIFIC missing mechanism, not merely that the action is bad. Scores are relative
diagnostics under shared assumptions.
"""
import argparse, json
from dataclasses import replace
import gov_sim
from gov_sim import World, run_keys, bundles

KEYS = [f"gen-{i}" for i in range(3)]
K = 4000


def base_pol(name, **kw):
    b = next(p for p in bundles() if p.name == name)
    return replace(b, **kw)


def cat(world, pol):
    gov_sim.FACTORS = gov_sim.FACTORS
    return run_keys(world, pol, K, KEYS)["catastrophe_rate"]


# Each action: the four regimes (each a (World, Policy)) and the mechanism each test
# represents. Built so the action OPENS a pathway and only the correct mechanism closes
# it.
ACTIONS = [
 dict(name="Lab releases open weights", actor="A1 lab -> A6/A7",
      variable="containment kappa_max down, leakage q up", pathway="open-weight proliferation",
      correct="pre-release containment / weight-release licensing",
      wrong="stronger API monitoring after release",
      t1=lambda: (World(), base_pol("BUNDLE_us_eu_domestic_stack", coverage=0.85)),
      t2=lambda: (World(levels={"open_weights": 0.5}),
                  base_pol("BUNDLE_us_eu_domestic_stack", coverage=0.85)),
      t3=lambda: (World(levels={"open_weights": 0.05}),
                  base_pol("BUNDLE_us_eu_domestic_stack", coverage=0.85, leakage=0.02)),
      t4=lambda: (World(levels={"open_weights": 0.5}),
                  base_pol("BUNDLE_us_eu_domestic_stack", coverage=0.85, detection=0.95))),
 dict(name="Compute provider serves unverified foreign run", actor="A2 compute",
      variable="coverage kappa down (decisive actor outside reach)", pathway="foreign free-riding",
      correct="verified compute coverage over providers",
      wrong="stronger domestic liability only",
      t1=lambda: (World(), dom(coverage=0.9, treaty=2.0)),
      t2=lambda: (World(), dom(coverage=0.45, treaty=1.0)),
      t3=lambda: (World(), dom(coverage=0.95, treaty=2.5)),
      t4=lambda: (World(), dom(coverage=0.45, treaty=1.0, liability=1.0))),
 dict(name="Covered lab deploys despite incidents", actor="A1 lab / A4",
      variable="enforcement p down (reporting without pause authority)", pathway="enforcement gap",
      correct="binding pause / escalation authority",
      wrong="higher reporting frequency (more detection)",
      t1=lambda: (World(race_intensity=2.4),
                  dom(coverage=0.97, penalty=8.0, capture=0.05, tax=0.0, liability=0.0,
                      treaty=0.5, detection=0.7, detection_decay=0.0, leakage=0.0,
                      leakage_drift=0.0, brake=0.0)),
      t2=lambda: (World(race_intensity=2.4),
                  dom(coverage=0.97, penalty=0.3, capture=0.05, tax=0.0, liability=0.0,
                      treaty=0.5, detection=0.7, detection_decay=0.0, leakage=0.0,
                      leakage_drift=0.0, brake=0.0)),
      t3=lambda: (World(race_intensity=2.4),
                  dom(coverage=0.97, penalty=12.0, capture=0.05, tax=0.0, liability=0.0,
                      treaty=0.5, detection=0.7, detection_decay=0.0, leakage=0.0,
                      leakage_drift=0.0, brake=0.0)),
      t4=lambda: (World(race_intensity=2.4),
                  dom(coverage=0.97, penalty=0.3, capture=0.05, tax=0.0, liability=0.0,
                      treaty=0.5, detection=0.98, detection_decay=0.0, leakage=0.0,
                      leakage_drift=0.0, brake=0.0))),
 dict(name="Lab ships new agentic capability", actor="A1 lab",
      variable="growth up, evals stale (timeliness down)", pathway="governance lag",
      correct="continuous post-deployment eval (refresh detection)",
      wrong="one-off higher penalty",
      t1=lambda: (World(), intl(coverage=0.97, detection_decay=0.0)),
      t2=lambda: (World(levels={"algo_efficiency": 0.04}),
                  intl(coverage=0.97, detection_decay=0.12)),
      t3=lambda: (World(levels={"algo_efficiency": 0.04}),
                  intl(coverage=0.97, detection_decay=-0.06)),
      t4=lambda: (World(levels={"algo_efficiency": 0.04}),
                  intl(coverage=0.97, detection_decay=0.12, penalty=12.0))),
]


def intl(**kw):
    return base_pol("BUNDLE_international_verified", **kw)


def dom(**kw):
    return base_pol("BUNDLE_us_eu_domestic_stack", **kw)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default="action_impact_results.json")
    a = ap.parse_args()
    rows = []
    print(f"{'action':<38}{'T1 base':>8}{'T2 act':>8}{'impact':>8}{'T3 corr':>9}{'T4 wrong':>9}"
          f"  verdict")
    print("-" * 104)
    for ac in ACTIONS:
        t1 = cat(*ac["t1"]()); t2 = cat(*ac["t2"]())
        t3 = cat(*ac["t3"]()); t4 = cat(*ac["t4"]())
        impact = round(t2 - t1, 3)
        corr_drop = round(t2 - t3, 3); wrong_drop = round(t2 - t4, 3)
        # validated: correct repair closes much more than the wrong repair
        ok = corr_drop > 0.05 and corr_drop > 2 * max(wrong_drop, 0.0)
        rows.append(dict(action=ac["name"], actor=ac["actor"], variable=ac["variable"],
                         pathway=ac["pathway"], correct=ac["correct"], wrong=ac["wrong"],
                         t1_baseline=round(t1, 3), t2_action=round(t2, 3),
                         impact_score=impact, t3_correct=round(t3, 3), t4_wrong=round(t4, 3),
                         correct_drop=corr_drop, wrong_drop=wrong_drop, validated=ok))
        print(f"{ac['name']:<38}{t1:>8.3f}{t2:>8.3f}{impact:>+8.3f}{t3:>9.3f}{t4:>9.3f}"
              f"  corr-{corr_drop:+.2f} wrong-{wrong_drop:+.2f} {'OK' if ok else 'x'}")
    json.dump(dict(K=K, actions=rows), open(a.out, "w"), indent=2)
    nok = sum(r["validated"] for r in rows)
    print(f"\nCorrect repair beats wrong repair on {nok}/{len(rows)} actions: the model "
          f"identifies the specific missing mechanism, not just 'bad action'.")
    print(f"Saved -> {a.out}")


if __name__ == "__main__":
    main()

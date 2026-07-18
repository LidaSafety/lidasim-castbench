#!/usr/bin/env python3
"""objective_sensitivity.py -- does the decision objective's ranking survive
perturbation of the hand-set codings and of the aggregation FORM? Answers the
reviewer's 'arbitrary / untested for sensitivity' concern with evidence, no API.

For each decision set we perturb every coded quantity (sal, impl, risk) by uniform
noise of magnitude delta, re-rank by the objective, and record whether GPS's top-1
choice is unchanged. We repeat over many trials and sweep delta. We also compare
the multiplicative objective to an additive and a min-link form (does the winner
depend on the form?). Deterministic: fixed seed.
"""
import os, json, math, random
from decision_eval import DECISION_SETS, passage, COST

HERE = os.path.dirname(os.path.abspath(__file__))
random.seed(20260717)


def obj_mult(c, sal, impl, risk):
    return passage(sal, c["cost"]) * impl * risk


def obj_add(c, sal, impl, risk):
    return (passage(sal, c["cost"]) + impl + risk) / 3.0


def obj_min(c, sal, impl, risk):
    return min(passage(sal, c["cost"]), impl, risk)


def top1(cands, form, jitter=0.0):
    scored = []
    for c in cands:
        sal = min(1.0, max(0.0, c["sal"] + random.uniform(-jitter, jitter)))
        impl = min(1.0, max(0.0, c["impl"] + random.uniform(-jitter, jitter)))
        risk = min(1.0, max(0.0, c["risk"] + random.uniform(-jitter, jitter)))
        scored.append((c["name"], form(c, sal, impl, risk)))
    return max(scored, key=lambda x: x[1])[0]


def main():
    base = {i: top1(d["candidates"], obj_mult, 0.0) for i, d in enumerate(DECISION_SETS)}
    out = {"n_sets": len(DECISION_SETS), "coding_perturbation": {}, "aggregation_form": {}}

    # 1. coding perturbation: fraction of sets whose top-1 is unchanged under noise
    TRIALS = 400
    for delta in (0.05, 0.10, 0.15, 0.20):
        stable = 0
        total = 0
        for i, d in enumerate(DECISION_SETS):
            same = sum(top1(d["candidates"], obj_mult, delta) == base[i] for _ in range(TRIALS))
            stable += same
            total += TRIALS
        out["coding_perturbation"][f"delta_{delta}"] = round(stable / total, 3)

    # 2. aggregation form: does the winner change if we swap multiplicative -> additive / min?
    agree_add = sum(top1(d["candidates"], obj_add, 0.0) == base[i] for i, d in enumerate(DECISION_SETS))
    agree_min = sum(top1(d["candidates"], obj_min, 0.0) == base[i] for i, d in enumerate(DECISION_SETS))
    out["aggregation_form"] = {"additive_agrees_with_mult": f"{agree_add}/{len(DECISION_SETS)}",
                               "minlink_agrees_with_mult": f"{agree_min}/{len(DECISION_SETS)}"}

    # 3. which sets are FRAGILE (top-1 flips under >=10% of delta=0.10 trials) -- honest disclosure
    fragile = []
    for i, d in enumerate(DECISION_SETS):
        flips = sum(top1(d["candidates"], obj_mult, 0.10) != base[i] for _ in range(TRIALS))
        if flips / TRIALS >= 0.10:
            fragile.append({"goal": d["goal"], "flip_rate_delta0.10": round(flips / TRIALS, 3)})
    out["fragile_sets"] = fragile

    json.dump(out, open(os.path.join(HERE, "objective_sensitivity_results.json"), "w"), indent=2)
    print("=== decision-objective sensitivity (no API) ===")
    print("top-1 stability under coding noise (fraction of trials unchanged):")
    for k, v in out["coding_perturbation"].items():
        print(f"  {k}: {v}")
    print(f"aggregation-form agreement with multiplicative: additive {out['aggregation_form']['additive_agrees_with_mult']}, "
          f"min-link {out['aggregation_form']['minlink_agrees_with_mult']}")
    print(f"fragile sets (top-1 flips >=10% at delta=0.10): {len(fragile)}/{len(DECISION_SETS)}")
    for f in fragile:
        print(f"    - {f['goal']}  (flip {f['flip_rate_delta0.10']})")
    print("Saved -> objective_sensitivity_results.json")


if __name__ == "__main__":
    main()

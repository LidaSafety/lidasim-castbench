#!/usr/bin/env python3
"""factor_shuffle.py -- reviewer must-do #2: run the factor->mechanism routing
shuffle and report the NULL distribution, so "coverage-eroding factors dominate the
tornado" can be told apart from "we routed the damaging factors to coverage."

Method. Each factor f has a net magnitude m_f = sum of its effect coefficients. We
precompute D[f][t] = catastrophe(best regime with f's magnitude routed to mechanism
t) - base, for every factor f and every mechanism t (one table, then shuffles are
free). Then:
  - ORIGINAL: route each factor to its real dominant mechanism; rank; what share of
    the top-10 movers are coverage-routed?
  - NULL: many random factor->mechanism remaps; the same coverage-share-of-top-10.
If the original share is no higher than the null, the tornado is definitional. If
the null itself is far above the 1/|T| chance line, coverage is a high-leverage
mechanism (routing any strong factor there makes it a top mover) -- which is a
structural fact, not a factor-map artifact.
"""
import argparse, json, hashlib
import numpy as np
import gov_sim
from gov_sim import World, run_keys, bundles, Factor, FACTORS

KEYS = [f"gen-{i}" for i in range(3)]
K = 2500
TARGETS = ["race", "coverage", "detection", "leakage", "growth", "brake", "hazard"]


def cat_one(synth_key, tgt, mag, intl):
    """Catastrophe of the best regime under a single synthetic factor routed to tgt."""
    gov_sim.FACTORS = [Factor(synth_key, "x", "", {tgt: mag})]
    try:
        return run_keys(World(levels={synth_key: 0.5}), intl, K, KEYS)["catastrophe_rate"]
    finally:
        gov_sim.FACTORS = ORIG_FACTORS


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shuffles", type=int, default=2000)
    ap.add_argument("--out", default="factor_shuffle_results.json")
    a = ap.parse_args()
    global ORIG_FACTORS
    ORIG_FACTORS = list(FACTORS)
    intl = next(p for p in bundles() if p.name == "BUNDLE_international_verified")
    gov_sim.FACTORS = []
    base = run_keys(World(), intl, K, KEYS)["catastrophe_rate"]
    gov_sim.FACTORS = ORIG_FACTORS
    print(f"base (best regime, no factors) = {base:.3f};  factors={len(ORIG_FACTORS)}; "
          f"mechanisms={len(TARGETS)} (chance share 1/|T|={1/len(TARGETS):.2f})")

    # magnitude and real dominant mechanism per factor
    mag = {f.key: float(sum(f.effects.values())) for f in ORIG_FACTORS}
    dominant = {f.key: max(f.effects.items(), key=lambda kv: abs(kv[1]))[0]
                for f in ORIG_FACTORS}

    # precompute D[f][t] (one table)
    print("precomputing factor x mechanism delta table ...")
    D = {}
    for i, f in enumerate(ORIG_FACTORS):
        D[f.key] = {t: cat_one(f.key, t, mag[f.key], intl) - base for t in TARGETS}
    print("  table done.")

    def cov_share_top10(route):
        deltas = sorted(((D[k][route[k]], route[k]) for k in D), key=lambda x: -x[0])
        top = deltas[:10]
        return sum(1 for _, t in top if t == "coverage") / 10.0

    orig_share = cov_share_top10(dominant)

    # null: random remaps
    null = []
    for s in range(a.shuffles):
        h = int.from_bytes(hashlib.sha256(f"sh-{s}".encode()).digest()[:8], "big")
        rng = np.random.default_rng(h)
        route = {k: TARGETS[rng.integers(len(TARGETS))] for k in D}
        null.append(cov_share_top10(route))
    null = np.array(null)
    pctile = float((null <= orig_share).mean())
    out = {"base": round(base, 3), "n_factors": len(ORIG_FACTORS),
           "chance_share": round(1/len(TARGETS), 3),
           "original_coverage_share_top10": round(orig_share, 3),
           "null_mean": round(float(null.mean()), 3),
           "null_std": round(float(null.std()), 3),
           "null_p90": round(float(np.percentile(null, 90)), 3),
           "original_percentile_in_null": round(pctile, 3)}
    json.dump(out, open(a.out, "w"), indent=2)
    print(f"\nORIGINAL routing: coverage share of top-10 = {orig_share:.0%}")
    print(f"NULL (random routing, {a.shuffles} shuffles): "
          f"{null.mean():.0%} +- {null.std():.0%}  (90th pct {np.percentile(null,90):.0%})")
    print(f"chance line (1/|mechanisms|) = {1/len(TARGETS):.0%}")
    print(f"original sits at the {pctile:.0%} percentile of the null.\n")
    print("READING:")
    if null.mean() > 1.5/len(TARGETS):
        print(f"- The NULL itself ({null.mean():.0%}) is well above chance "
              f"({1/len(TARGETS):.0%}): coverage is a HIGH-LEVERAGE mechanism -- "
              f"routing any strong factor to it tends to make it a top mover. That is "
              f"a structural fact about the mechanism, not the factor map.")
    excess = orig_share - null.mean()
    print(f"- The factor-map EXCESS (original - null) = {excess:+.0%}: this part IS "
          f"definitional (we did route the damaging factors to coverage).")
    print(f"- Honest split: coverage's tornado dominance is {null.mean():.0%} "
          f"structural (mechanism leverage) + {excess:.0%} factor-map choice.")
    print(f"Saved -> {a.out}")


if __name__ == "__main__":
    main()

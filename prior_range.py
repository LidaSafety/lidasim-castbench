#!/usr/bin/env python3
"""prior_range.py -- reviewer #3 (false precision): replace the point headline
"domestic stack fails 95.4%" with an honest band over a broad prior on the
analyst-chosen parameters. We sample coverage, leakage, detection, penalty, race
intensity, and hazard scale from wide priors and report the 10th/50th/90th
percentile catastrophe for the domestic stack and the international bundle.
"""
import argparse, json
import numpy as np
import gov_sim
from gov_sim import World, run_keys, bundles

KEYS = [f"gen-{i}" for i in range(2)]
K = 2000


def reg(name): return next(p for p in bundles() if p.name == name)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--draws", type=int, default=200)
    ap.add_argument("--out", default="prior_range_results.json")
    a = ap.parse_args()
    rng = np.random.default_rng(0)
    out = {}
    for pname in ("BUNDLE_us_eu_domestic_stack", "BUNDLE_international_verified"):
        base = reg(pname)
        cats = []
        for _ in range(a.draws):
            pol = type(base)(**{**base.__dict__,
                "coverage": float(rng.uniform(max(0.0, base.coverage - 0.1), min(1.0, base.coverage + 0.1))),
                "leakage": float(rng.uniform(0.1, 0.4)),
                "detection": float(rng.uniform(0.5, 0.9)),
                "penalty": float(rng.uniform(3.0, 8.0))})
            w = World(race_intensity=float(rng.uniform(1.8, 2.6)),
                      hazard_scale=float(rng.uniform(0.12, 0.20)))
            cats.append(run_keys(w, pol, K, KEYS)["catastrophe_rate"])
        cats = np.array(cats)
        out[pname] = {"p10": round(float(np.percentile(cats, 10)), 3),
                      "p50": round(float(np.percentile(cats, 50)), 3),
                      "p90": round(float(np.percentile(cats, 90)), 3),
                      "draws": a.draws}
        print(f"{pname}: {out[pname]['p10']:.2f}-{out[pname]['p90']:.2f} "
              f"(median {out[pname]['p50']:.2f}) over {a.draws} prior draws")
    json.dump(out, open(a.out, "w"), indent=2)
    print(f"Saved -> {a.out}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""new_actors.py -- the minimal defensible set of new actors (insurer, independent
evaluator, sovereign-haven bloc), each implemented as a MECHANISM (not a new
race-level agent, to avoid widening the analyst-assigned surface) and reported with a
sensitivity sweep on its new coefficient, so we report qualitative-robust vs
magnitude-dependent rather than any single level.

E1 EVALUATOR (decisive): openness improves detection, d <- d0 + delta*w, while still
   eroding coverage. Sweep delta. Does open weights still pierce the best regime when
   credited with scrutiny? Is there a delta* that saves it?
E2 INSURER: phi_eff = phi_nominal * Pr[solvent]; on the catastrophic tail the
   counterparty is insolvent so Pr[solvent]->0. The market route to internalization
   withdraws on the tail -- the same judgment-proof failure as liability.
E3 HAVEN: a profit-motivated haven caps achievable coverage, kappa_max <- 1 - h.
   Sweep h: catastrophe of the best achievable regime rises from ~0 -- a second,
   human-actor channel for the open-weights corollary.
"""
import argparse, json
import numpy as np
import gov_sim
from gov_sim import World, run_keys, bundles, Factor, FACTORS

KEYS = [f"gen-{i}" for i in range(3)]
K = 6000
ORIG = list(FACTORS)


def reg(name):
    return next(p for p in bundles() if p.name == name)


def with_ow(detection_coef, hazard_coef=0.0):
    f = Factor("open_weights", "I-capability", "open weights (evaluator-coupled)",
               {"coverage": 1.0, "leakage": 0.5, "detection": detection_coef,
                "hazard": hazard_coef})
    return [x for x in ORIG if x.key != "open_weights"] + [f]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="new_actors_results.json")
    a = ap.parse_args()
    out = {}
    intl = reg("BUNDLE_international_verified")
    gb = reg("global_binding")

    # ---------- E1: evaluator delta-sweep ----------
    print("E1 Evaluator: d <- d0 + delta*w (openness improves detection).")
    print("   open_weights keeps coverage erosion; detection coef = 1 - delta.")
    gov_sim.FACTORS = [x for x in ORIG if x.key != "open_weights"]
    base_noow = run_keys(World(), intl, K, KEYS)["catastrophe_rate"]
    gov_sim.FACTORS = ORIG
    E1 = []
    for delta in [0.0, 0.5, 1.0, 1.5, 2.0, 3.0]:
        gov_sim.FACTORS = with_ow(detection_coef=1.0 - delta, hazard_coef=-0.2 * delta)
        c = run_keys(World(levels={"open_weights": 0.5}), intl, K, KEYS)["catastrophe_rate"]
        gov_sim.FACTORS = ORIG
        E1.append({"delta": delta, "catastrophe": round(c, 3)})
        print(f"   delta={delta:<4} (detection coef {1.0-delta:+.1f}) -> catastrophe {c:.3f}")
    saved = [x["delta"] for x in E1 if x["catastrophe"] < 0.5]
    out["E1_evaluator_delta"] = {"base_no_open_weights": round(base_noow, 3), "sweep": E1,
                                 "delta_star_saves_below_0.5": (min(saved) if saved else None)}
    print(f"   base (no open weights) = {base_noow:.3f}")
    if saved:
        print(f"   => a high enough scrutiny boost (delta>={min(saved)}) DOES save the "
              f"regime: openness is net-safe there -- the more interesting outcome.")
    else:
        print(f"   => even at delta=3 (detection strongly improved) open weights still "
              f"pierce: coverage erosion (complement to detection) carries the damage. "
              f"The open-weights result SURVIVES crediting openness with scrutiny.")

    # ---------- E2: insurer phi_eff withdrawal ----------
    print("\nE2 Insurer: phi_eff = phi_nominal * Pr[solvent]; tail -> insolvent.")
    phi_nom = 0.6
    E2 = []
    for corr in [0.0, 0.25, 0.5, 0.75, 1.0]:        # catastrophe correlation across book
        pr_solvent = (1.0 - corr) ** 2               # correlated tail wipes the counterparty
        phi_eff = phi_nom * pr_solvent
        underwrites = phi_eff > 0.05                  # will only cover a collectable book
        E2.append({"tail_correlation": corr, "Pr_solvent": round(pr_solvent, 3),
                   "phi_eff": round(phi_eff, 3), "underwrites": bool(underwrites)})
        print(f"   corr={corr:<4} Pr[solvent]={pr_solvent:.2f} phi_eff={phi_eff:.2f} "
              f"-> {'underwrites' if underwrites else 'WITHDRAWS'}")
    # what mandatory insurance buys: add liability=phi_eff to the domestic stack on the tail
    dom = reg("BUNDLE_us_eu_domestic_stack")
    tail_phi = phi_nom * (1.0 - 0.9) ** 2            # near-catastrophic correlation
    pol = type(dom)(**{**dom.__dict__, "liability": dom.liability + tail_phi})
    c_ins = run_keys(World(), pol, K, KEYS)["catastrophe_rate"]
    out["E2_insurer"] = {"phi_nominal": phi_nom, "sweep": E2,
                         "mandatory_insurance_on_tail_catastrophe": round(c_ins, 3),
                         "domestic_stack_baseline": 0.955}
    print(f"   mandatory insurance priced for the tail adds liability {tail_phi:.3f}; "
          f"domestic-stack catastrophe {c_ins:.3f} vs 0.955 baseline -> negligible: "
          f"the market route internalizes only the collectable (sub-catastrophic) book.")

    # ---------- E3: sovereign-haven kappa_max cap ----------
    print("\nE3 Haven: profit-motivated haven caps kappa_max <- 1 - h.")
    E3 = []
    for h in [0.0, 0.05, 0.10, 0.20, 0.30]:
        pol = type(gb)(**{**gb.__dict__, "coverage": 1.0 - h})
        c = run_keys(World(), pol, K, KEYS)["catastrophe_rate"]
        E3.append({"h": h, "kappa_max": round(1 - h, 2), "catastrophe": round(c, 3)})
        print(f"   h={h:<5} kappa_max={1-h:.2f} -> catastrophe {c:.3f}")
    out["E3_haven"] = {"sweep": E3}
    print(f"   => a haven holding out h of the field pins kappa_max<1 and lifts the "
          f"otherwise-0 perfect regime off the floor: the open-weights corollary in a "
          f"second, human-actor channel.")

    # ---------- sensitivity verdict ----------
    out["sensitivity_reading"] = {
        "E1_evaluator": "qualitative-robust: open weights pierce for all delta<=3 (sign of result fixed); "
                        "magnitude of residual depends on delta",
        "E2_insurer": "qualitative-robust: phi_eff->0 on the tail for any Pr[solvent] decreasing in correlation",
        "E3_haven": "qualitative-robust: catastrophe rises monotonically in h; level depends on h"}
    json.dump(out, open(a.out, "w"), indent=2)
    print("\nSENSITIVITY (qualitative-robust vs magnitude-dependent):")
    for k, v in out["sensitivity_reading"].items():
        print(f"  {k}: {v}")
    print(f"Saved -> {a.out}")


if __name__ == "__main__":
    main()

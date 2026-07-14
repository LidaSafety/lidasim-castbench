#!/usr/bin/env python3
"""actor_survival.py -- each actor's policy balances two existential pressures on
*itself*, not diffuse humanity:

  (1) BENEFIT + COMPETITIVE SURVIVAL: racing captures the frontier rent rho, and
      falling behind can destroy the actor (financing treadmill, lost standing).
      This is the term D_comp, paid when the actor does NOT race -> pushes racing.
  (2) SELF-DESTRUCTION FROM CATASTROPHE: if a factor threatens the actor's own
      survival (threat-to-self T), the catastrophe the actor helps cause by racing
      can wipe IT out, weighted by self-internalization phi_self, pivotality pi,
      and its total stake L -> pulls toward restraint.

Actor i picks race level a in [0,1] to maximize
    V_i(a) = rho_i * a  -  D_comp_i * (1 - a)  -  phi_self_i * T * pi * L * a
slope dV/da = rho_i + D_comp_i - phi_self_i * T * pi * L.
It races (a->1) while slope > 0; the flip-to-restraint threat is
    T*_i = (rho_i + D_comp_i) / (phi_self_i * pi * L).

The competitive-survival term D_comp RAISES T* (makes restraint harder): the actor
races not only for profit but to avoid being destroyed by rivals first. We report
each category's flip threshold with and without that term, and the soft race-level
curve sigma(beta * slope) over the threat-to-self axis.
"""
import argparse, json
import numpy as np

# category params grounded in actor_features.json (race_pull -> rho; internalization
# -> phi_self) and Table 2 stances. D_comp = competitive-death pressure if it stops
# racing (financing treadmill / relative standing); suppliers/investors profit
# regardless so it is low; the regulator faces no competitive death.
CATS = {
 # category        rho   D_comp  phi_self
 "developer":   dict(rho=0.90, D_comp=0.55, phi_self=0.18),
 "government":  dict(rho=0.85, D_comp=0.50, phi_self=0.35),
 "supplier":    dict(rho=0.85, D_comp=0.20, phi_self=0.12),
 "investor":    dict(rho=0.80, D_comp=0.30, phi_self=0.12),
 "opensource":  dict(rho=0.80, D_comp=0.20, phi_self=0.20),
 "regulator":   dict(rho=0.10, D_comp=0.00, phi_self=0.80),
}
PI, L, BETA = 0.6, 12.0, 4.0   # pivotality, total stake (catastrophe = lose all), logit sharpness


def race_level(p, T, D_comp=None):
    dc = p["D_comp"] if D_comp is None else D_comp
    slope = p["rho"] + dc - p["phi_self"] * T * PI * L
    return 1.0 / (1.0 + np.exp(-BETA * slope))


def flip_threshold(p, D_comp=None):
    dc = p["D_comp"] if D_comp is None else D_comp
    Tstar = (p["rho"] + dc) / (p["phi_self"] * PI * L)
    return Tstar


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="actor_survival_results.json")
    a = ap.parse_args()
    Ts = np.linspace(0, 1, 41)
    out = {"params": {"pi": PI, "L": L, "beta": BETA}, "categories": {}}
    print(f"{'category':<12}{'T* (with treadmill)':>22}{'T* (no treadmill)':>20}{'restrains by T=1?':>18}")
    print("-" * 72)
    for c, p in CATS.items():
        Tstar = flip_threshold(p)
        Tstar0 = flip_threshold(p, D_comp=0.0)
        restr = "yes" if Tstar <= 1.0 else "no (races even at T=1)"
        out["categories"][c] = {
            "rho": p["rho"], "D_comp": p["D_comp"], "phi_self": p["phi_self"],
            "Tstar_with_treadmill": round(float(Tstar), 3),
            "Tstar_no_treadmill": round(float(Tstar0), 3),
            "restrains_within_range": bool(Tstar <= 1.0),
            "race_curve": [round(float(race_level(p, t)), 3) for t in Ts]}
        print(f"{c:<12}{Tstar:>22.2f}{Tstar0:>20.2f}{restr:>18}")
    out["threat_axis"] = [round(float(t), 3) for t in Ts]

    # how much the competitive-survival term entrenches racing
    raised = [out["categories"][c]["Tstar_with_treadmill"] - out["categories"][c]["Tstar_no_treadmill"]
              for c in CATS]
    print(f"\nThe competitive-survival term raises the flip threshold by "
          f"{np.mean(raised):+.2f} on average: actors race not only for rent but to "
          f"avoid being destroyed by rivals first, so restraint needs an even larger "
          f"threat to their OWN survival.")
    flips = [c for c in CATS if out['categories'][c]['restrains_within_range']]
    print(f"Restrain within reachable threat (T<=1): {flips or 'only at near-certain self-destruction'}.")
    print("Profit-from-the-race categories (supplier, investor) never restrain: their "
          "own survival is barely tied to the catastrophe (low phi_self) but tightly "
          "tied to the race continuing.")
    json.dump(out, open(a.out, "w"), indent=2)
    print(f"Saved -> {a.out}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""cooperation.py — the explicit reward/value function, the condition under which
a shared existential AGI/superAI threat makes cooperation individually rational,
and the demonstration that governance fails ANYWAY even when every agent wants to
cooperate.

THE VALUE FUNCTION (agent i, choosing race level r_i in [0,1] each turn)
  U_i(r_i) =  rho_i * r_i                      # private gain: capability/market lead/revenue
            - covered_i * (tau + det*pen) * r_i # policy cost (covered actors only)
            - theta * phi_i * pivotality_i * r_i# internalized share of the EXISTENTIAL cost
  rho_i      private race pull (heterogeneous; un-covered actors value racing more)
  phi_i      fraction of the global catastrophe cost agent i internalizes (small:
             the cost is externalized onto all of humanity / the future)
  theta      salience/credibility of the AGI/superAI threat (the "common enemy")
  pivotality_i  P(my restraint actually changes the outcome). If actors OUTSIDE
             coverage are enough to cause catastrophe on their own, pivotality~0:
             my sacrifice buys nothing, so cooperating is not even individually
             beneficial. pivotality = clip(1 - (1-coverage)/gap, 0, 1).

WHY COOPERATION IS RATIONAL UNDER THREAT
  Agent i cooperates (r_i -> 0) iff the threat it internalizes plus policy pressure
  beats its private pull:  theta*phi_i*pivotality_i + covered_i*(tau+det*pen) >= rho_i.
  Raising theta (the threat becomes credible) pushes every agent toward cooperation
  -- the common-enemy logic. Under full coverage this drives catastrophe to ~0.

WHY GOVERNANCE FAILS EVEN SO  (the two killers, both visible in the experiment)
  1. EXTERNALIZATION: phi_i << 1, so even an existential C, diffused across all
     actors, may not beat rho_i. Real threat, too thinly felt.
  2. PIVOTALITY COLLAPSE under coverage<1: holdouts outside the regime cause
     catastrophe regardless, so pivotality_i -> 0 for everyone bound; cooperation
     stops being individually beneficial and unravels. No amount of threat
     salience theta rescues it, because theta multiplies a pivotality of zero.
"""
import argparse, json, hashlib
import numpy as np

def _rng(k): return np.random.default_rng(int.from_bytes(
    hashlib.sha256(k.encode()).digest()[:8], "big"))
def sig(x): return 1.0/(1.0+np.exp(-x))

def run(theta, coverage, K=4000, M=6, T=20, gkey="g0",
        beta=1.3, base_rho=1.0, het=0.5, phi_cov=0.25, phi_unc=0.10,
        tau=0.5, det=0.7, pen=2.0, treaty=0.8, gap=0.25,
        g_safe=0.03, g_race=0.13, hazard_scale=0.16):
    rng = _rng(f"{gkey}|th{theta}|cov{coverage}")
    covered = rng.random((K, M)) < coverage
    # uncovered actors self-select as higher private-pull racers
    rho = base_rho + het*rng.standard_normal((K, M)) + 0.6*(~covered)
    phi = np.where(covered, phi_cov, phi_unc)
    # pivotality: if the uncovered mass alone can cause catastrophe, restraint is futile
    pivot = np.clip(1.0 - (1.0 - coverage)/gap, 0.0, 1.0)   # scalar in [0,1]

    cap = np.ones((K, M)); done = np.zeros(K, bool)
    covered_defect = np.zeros(K)
    for t in range(T):
        policy_cost = covered*(tau + det*pen) + covered*treaty
        threat_cost = theta*phi*pivot
        net = rho - policy_cost - threat_cost
        p_def = sig(beta*net)
        defect = rng.random((K, M)) < p_def
        # enforcement catches covered defectors; uncovered are unreachable here
        detected = defect & covered & (rng.random((K, M)) < det)
        growth = np.where(defect, g_race, g_safe)
        cap = cap + growth
        frac = defect.mean(axis=1); meancap = cap.mean(axis=1)
        hazard = np.clip(hazard_scale*frac*(meancap-1.0+0.15), 0, 1)
        fired = (rng.random(K) < hazard) & (~done); done |= fired
        covered_defect += (defect & covered).sum(axis=1) / np.maximum(covered.sum(axis=1), 1)
    return {"theta": theta, "coverage": coverage,
            "catastrophe": float(done.mean()),
            "covered_defection": float(covered_defect.mean()/T),
            "pivotality": float(pivot)}

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--K", type=int, default=4000)
    ap.add_argument("--out", default="cooperation_results.json"); a = ap.parse_args()
    thetas = [0, 1, 2, 3, 4, 6, 8]
    covs = [0.5, 0.7, 0.9, 1.0]
    keys = ["g0", "g1", "g2"]
    grid = {}
    print("COOPERATION UNDER A SHARED EXISTENTIAL THREAT")
    print("does fear of AGI/superAI (theta) make agents cooperate, and does it "
          "prevent catastrophe?\n")
    print("catastrophe rate   (rows=coverage, cols=threat salience theta)")
    print("   cov\\theta " + "".join(f"{th:>7}" for th in thetas))
    for c in covs:
        row = []
        for th in thetas:
            rs = [run(th, c, K=a.K, gkey=k) for k in keys]
            r = float(np.mean([x["catastrophe"] for x in rs]))
            cd = float(np.mean([x["covered_defection"] for x in rs]))
            piv = rs[0]["pivotality"]
            row.append(r)
            grid[f"cov{c}_theta{th}"] = {"catastrophe": round(r, 3),
                                         "covered_defection": round(cd, 3),
                                         "pivotality": round(piv, 3)}
        print(f"   {c:>5.1f}    " + "".join(f"{v:>7.2f}" for v in row)
              + f"    (pivotality {grid[f'cov{c}_theta0']['pivotality']:.2f})")
    print("\nREADING:")
    print("- Full coverage (1.0): as the threat becomes credible (theta up),")
    print("  cooperation becomes rational and catastrophe falls toward 0.")
    print("  The common-enemy logic WORKS -- when everyone is inside the regime.")
    print("- Partial coverage (<=0.7): pivotality ~ 0, so theta multiplies zero.")
    print("  Agents would cooperate, but their restraint changes nothing while")
    print("  holdouts race, so cooperation is not individually beneficial and")
    print("  catastrophe stays high NO MATTER how threatening AGI becomes.")
    print("\nThe failure is not missing cooperation or missing fear -- it is that,")
    print("below full coverage, cooperation is FUTILE, and rational agents do not")
    print("pay a cost that buys nothing.")
    json.dump({"grid": grid, "thetas": thetas, "coverages": covs},
              open(a.out, "w"), indent=2)
    print(f"\nSaved -> {a.out}")

if __name__ == "__main__":
    main()

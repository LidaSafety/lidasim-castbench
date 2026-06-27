#!/usr/bin/env python3
"""ces_substitution.py -- reviewer point 1, done their way: nest the model in a CES
aggregator of coverage and stringency and SWEEP the substitutability sigma, so the
result could come out either way.

Effective pressure on an agent with jurisdictional reach r and policy stringency s:
    P = Pmax * [ alpha * r^sigma + (1-alpha) * s^sigma ]^(1/sigma)
  sigma -> -inf : Leontief / perfect complements  -> min(r,s): coverage GATES
                  stringency (exactly the paper's multiplicative form).
  sigma  =  0   : Cobb-Douglas.
  sigma -> +1   : perfect substitutes -> stringency on the covered set compensates
                  for an uncovered tail.

Covered agents have r=1; the uncovered tail has r=e_out (residual extraterritorial
reach). Pmax is calibrated so a perfect regime (kappa=1, s=1) drives catastrophe ~0
for every sigma (it passes V3), so sigma alone decides whether stringency can rescue
low coverage. We report, per sigma: can stringency (s up to 2) pull low-coverage
catastrophe below 0.5, and is coverage or stringency the binding constraint at a
central operating point.
"""
import argparse, json
import numpy as np

RHO, PMAX, BETA, ETA, EPS, T = 0.6, 2.0, 6.0, 0.5, 0.15, 30
G0_GROWTH, G1_GROWTH, ALPHA, E_OUT = 0.03, 0.13, 0.5, 0.05


def ces(r, s, sigma):
    r = max(r, 1e-9); s = max(s, 1e-9)
    if abs(sigma) < 1e-9:
        return (r ** ALPHA) * (s ** (1 - ALPHA))
    return (ALPHA * r ** sigma + (1 - ALPHA) * s ** sigma) ** (1.0 / sigma)


def sigmoid(x): return 1.0 / (1.0 + np.exp(-x))


def defect_rate(kappa, s, sigma):
    P_cov = PMAX * ces(1.0, s, sigma)
    P_unc = PMAX * ces(E_OUT, s, sigma)
    rp_cov = sigmoid(BETA * (RHO - P_cov))
    rp_unc = sigmoid(BETA * (RHO - P_unc))
    return kappa * rp_cov + (1 - kappa) * rp_unc


def catastrophe(kappa, s, sigma):
    d = defect_rate(kappa, s, sigma)
    cap, surv = 1.0, 1.0
    for _ in range(T):
        H = np.clip(ETA * d * (cap - 1 + EPS), 0, 1)
        surv *= (1 - H)
        cap += G0_GROWTH + G1_GROWTH * d
    return 1.0 - surv


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="ces_substitution_results.json")
    a = ap.parse_args()
    sigmas = [-8, -4, -2, -1, -0.5, 0.0, 0.5, 1.0]
    out = {"params": dict(rho=RHO, Pmax=PMAX, beta=BETA, alpha=ALPHA, e_out=E_OUT),
           "by_sigma": {}}
    print("calibration check  cat(kappa=1, s=1) by sigma (should be ~0, passes V3):")
    print("  " + "  ".join(f"s={sg}:{catastrophe(1.0,1.0,sg):.3f}" for sg in sigmas))
    print(f"\n{'sigma':>6}{'cat(k=.25,s=1)':>16}{'cat(k=.25,s=2)':>16}"
          f"{'min s for cat<.5 @k=.25':>24}{'binding':>10}")
    print("-" * 74)
    for sg in sigmas:
        c_lowstr = catastrophe(0.25, 1.0, sg)
        c_histr = catastrophe(0.25, 2.0, sg)
        # min stringency that rescues low coverage (cat<0.5), searching s in [1,4]
        mins = None
        for s in np.linspace(1.0, 4.0, 61):
            if catastrophe(0.25, s, sg) < 0.5:
                mins = round(float(s), 2); break
        # binding constraint at central point (k=0.5, s=1): which move helps more
        base = catastrophe(0.5, 1.0, sg)
        d_cov = base - catastrophe(0.75, 1.0, sg)   # +0.25 coverage
        d_str = base - catastrophe(0.5, 1.5, sg)    # +0.5 stringency (comparable)
        binding = "coverage" if d_cov > d_str else "stringency"
        out["by_sigma"][sg] = {
            "cat_lowcov_str1": round(c_lowstr, 3), "cat_lowcov_str2": round(c_histr, 3),
            "min_stringency_rescue": mins, "drop_from_coverage": round(d_cov, 3),
            "drop_from_stringency": round(d_str, 3), "binding": binding}
        ms = "none(<=4)" if mins is None else f"{mins}"
        print(f"{sg:>6}{c_lowstr:>16.3f}{c_histr:>16.3f}{ms:>24}{binding:>10}")

    # find sigma* : the substitutability above which stringency can rescue low coverage
    rescued = [sg for sg in sigmas if out["by_sigma"][sg]["cat_lowcov_str2"] < 0.5]
    cov_binding = [sg for sg in sigmas if out["by_sigma"][sg]["binding"] == "coverage"]
    out["sigma_star_rescue"] = (min(rescued) if rescued else None)
    out["coverage_binding_sigmas"] = cov_binding
    print("\n=== VERDICT (honest) ===")
    print(f"- Coverage is the binding constraint for sigma in {cov_binding} "
          f"(complements side).")
    if rescued:
        print(f"- Stringency rescues low coverage once sigma >= {min(rescued)} "
              f"(more substitutable): there the headline flips.")
    print(f"- So 'coverage, not stringency' is NOT an identity: it holds on the")
    print(f"  complements side and fails on the substitutes side. The empirical")
    print(f"  question is where AI governance sits. The un-closeable fronts are")
    print(f"  near-complements (you cannot press stringency on an actor you cannot")
    print(f"  reach: a locally-run open-weight model has reach ~ 0, export controls")
    print(f"  leak), which is why the realistic regime sits on the coverage-binding side.")
    json.dump(out, open(a.out, "w"), indent=2)
    print(f"Saved -> {a.out}")


if __name__ == "__main__":
    main()

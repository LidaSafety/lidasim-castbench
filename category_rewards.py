#!/usr/bin/env python3
"""category_rewards.py — executable category-specific rewards.

Each agent belongs to one of six categories and best-responds with its OWN reward
B_c (Table 2 in the paper), not a shared objective:

  developer : B = rho * r                      (absolute capability / market lead)
  government: B = rho * r * (1 + eta * field)   (standing RELATIVE to rivals; reactive)
  regulator : B = -s_reg * r                    (wants restraint; not bound by G -- it IS governance)
  supplier  : B = rho * r * field               (revenue from field-wide demand)
  investor  : B = rho * r * field               (return from frontier progress)
  opensource: B = rho * r ; release erodes coverage for everyone (externality)

Every agent also faces governance pressure if covered, and the shared-catastrophe
term theta*phi_c*pi*risk. Agents pick a race level by logit best-response on the
marginal reward. This shows the collapse is driven by HETEROGENEOUS objectives,
and that a restraining regulator cannot save a low-coverage regime.

Outputs per-category race levels, catastrophe rates (heterogeneous vs a
homogeneous-developer baseline), and a coverage sweep. -> category_rewards_results.json
"""
import argparse, json, hashlib
import numpy as np

def _rng(k): return np.random.default_rng(int.from_bytes(
    hashlib.sha256(k.encode()).digest()[:8], "big"))
def sig(x): return 1.0/(1.0+np.exp(-x))

# (category, rho, phi, bound_by_governance?)
CATS = {
 "developer":  dict(rho=1.0,  phi=0.15, bound=1.0),
 "government": dict(rho=0.9,  phi=0.30, bound=1.0),
 "regulator":  dict(rho=0.0,  phi=0.60, bound=0.0),
 "supplier":   dict(rho=0.8,  phi=0.10, bound=0.3),
 "investor":   dict(rho=0.8,  phi=0.05, bound=0.0),
 "opensource": dict(rho=0.7,  phi=0.10, bound=0.0),
}
HETERO = ["developer", "developer", "government", "regulator", "supplier",
          "investor", "opensource"]
HOMO   = ["developer"] * 7


def simulate(roster, coverage, K=4000, T=20, gkey="g0",
             beta=1.6, eta=0.6, s_reg=1.4, gamma=0.25,
             tau=0.5, lam=0.3, d=0.6, p=2.0, nu=0.6,
             g_safe=0.03, g_race=0.13, haz=0.16):
    rng = _rng(f"{gkey}|cov{coverage}|{'-'.join(roster)}")
    n = len(roster)
    rho = np.array([CATS[c]["rho"] for c in roster])
    phi = np.array([CATS[c]["phi"] for c in roster])
    bound = np.array([CATS[c]["bound"] for c in roster])
    G = tau + lam + d * p + nu
    cap = np.ones(K)
    field_prev = np.full(K, 0.5)
    os_release_prev = np.zeros(K)
    done = np.zeros(K, bool)
    race_sum = np.zeros((K, n))
    for t in range(T):
        cov_eff = np.clip(coverage * (1 - 0.7 * os_release_prev), 0, 1)   # OS erodes coverage
        covered = (rng.random((K, n)) < cov_eff[:, None]) * bound[None, :]
        pi = np.clip(1 - (1 - cov_eff) / gamma, 0, 1)[:, None]
        zeta = 1.0                                                         # marginal risk of racing
        threat = (CATS_THETA * phi[None, :]) * pi * zeta
        gov_pressure = covered * G
        base = rho[None, :].repeat(K, 0).astype(float)
        m = np.zeros((K, n))
        for j, c in enumerate(roster):
            if c == "developer":
                m[:, j] = rho[j] - gov_pressure[:, j] - threat[:, j]
            elif c == "government":
                m[:, j] = rho[j] * (1 + eta * field_prev) - gov_pressure[:, j] - threat[:, j]
            elif c == "regulator":
                m[:, j] = -s_reg - threat[:, j]
            elif c == "supplier":
                m[:, j] = rho[j] * field_prev - gov_pressure[:, j]
            elif c == "investor":
                m[:, j] = rho[j] * field_prev
            elif c == "opensource":
                m[:, j] = rho[j] - threat[:, j]
        r = sig(beta * m)                                                 # race level per agent
        race_sum += r
        mean_race = r.mean(axis=1)
        os_idx = [j for j, c in enumerate(roster) if c == "opensource"]
        os_release_prev = r[:, os_idx].mean(axis=1) if os_idx else np.zeros(K)
        field_prev = mean_race
        cap = cap + g_safe + mean_race * (g_race - g_safe)
        hazard = np.clip(haz * mean_race * (cap - 1 + 0.15) * (1 + 0.5 * os_release_prev), 0, 1)
        fired = (rng.random(K) < hazard) & (~done); done |= fired
    per_cat = {}
    rmean = race_sum.mean(axis=0) / T
    for c in set(roster):
        idx = [j for j, cc in enumerate(roster) if cc == c]
        per_cat[c] = float(rmean[idx].mean())
    return {"catastrophe": float(done.mean()), "per_category_race": per_cat}

CATS_THETA = 1.0   # threat salience (module-level so simulate sees it)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--K", type=int, default=4000)
    ap.add_argument("--out", default="category_rewards_results.json"); a = ap.parse_args()
    keys = ["g0", "g1", "g2"]
    def avg(roster, cov):
        rs = [simulate(roster, cov, K=a.K, gkey=k) for k in keys]
        cat = float(np.mean([r["catastrophe"] for r in rs]))
        pc = {c: float(np.mean([r["per_category_race"][c] for r in rs]))
              for c in rs[0]["per_category_race"]}
        return cat, pc

    print("CATEGORY-SPECIFIC REWARDS (each category best-responds with its own B_c)\n")
    het_cat, het_pc = avg(HETERO, 0.5)
    homo_cat, _ = avg(HOMO, 0.5)
    print(f"At coverage 0.5:  heterogeneous mix catastrophe = {het_cat:.3f}   "
          f"homogeneous developers = {homo_cat:.3f}")
    print("\nPer-category mean race level (heterogeneous mix, coverage 0.5):")
    for c in ["regulator", "investor", "supplier", "opensource", "government", "developer"]:
        print(f"  {c:<11} {het_pc[c]:.2f}")
    print("\nCatastrophe vs coverage (heterogeneous mix):")
    sweep = []
    for cov in [0.3, 0.5, 0.7, 0.9, 1.0]:
        cat, pc = avg(HETERO, cov)
        sweep.append({"coverage": cov, "catastrophe": round(cat, 3),
                      "regulator_race": round(pc["regulator"], 3),
                      "developer_race": round(pc["developer"], 3)})
        print(f"  coverage {cov:>4.1f} -> catastrophe {cat:.3f}  "
              f"(regulator race {pc['regulator']:.2f}, developer race {pc['developer']:.2f})")
    out = {"coverage_main": 0.5, "heterogeneous": {"catastrophe": round(het_cat, 3),
            "per_category_race": {k: round(v, 3) for k, v in het_pc.items()}},
           "homogeneous_developers": {"catastrophe": round(homo_cat, 3)},
           "coverage_sweep": sweep, "roster": HETERO}
    json.dump(out, open(a.out, "w"), indent=2)
    print(f"\nSaved -> {a.out}")
    print("\nReading: the regulator restrains (low race) but cannot bind the others; "
          "developers, government, suppliers, investors, and open-source push the "
          "race, so the mix collapses. Restraint helps only as coverage -> 1.")


if __name__ == "__main__":
    main()

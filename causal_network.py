#!/usr/bin/env python3
"""causal_network.py — the missing layer: a COUPLED causal network where
   (1) factors causally drive other factors (with feedback loops),
   (2) actors react to each other's actions (rivalry / regulation / open-release),
   (3) actors move factors and factors pressure actors.

Unlike gov_sim.py (independent mean-field defection + static factor knobs), here
the dynamics PROPAGATE along edges, so catastrophe emerges from chains and loops
rather than from a single exogenous push. The hazard/growth mapping reuses
gov_sim's validated 100-factor mechanism (factor_coeffs) so the two models agree
at the mechanism level.

Outputs catastrophe rates per regime, the most-active causal edges, and a
reconstructed dominant causal chain (for draw_causal_network.py).
"""
from __future__ import annotations
import argparse, json, hashlib
import numpy as np
from gov_sim import FACTORS, FACTOR_KEYS, factor_coeffs

def _rng(k): return np.random.default_rng(
    int.from_bytes(hashlib.sha256(k.encode()).digest()[:8], "big"))
def sig(x): return 1.0/(1.0+np.exp(-x))

# ===========================================================================
# FACTOR -> FACTOR causal edges (src, dst, weight). Several feedback loops:
#   revenue -> capital -> capex -> compute -> capability -> revenue
#   capability -> RSI -> capability
#   rivalry -> ... -> treaty_withdrawal -> rivalry
# ===========================================================================
FACTOR_EDGES = [
    # geopolitics -> supply/capability
    ("us_cn_rivalry", "ai_arms_race_doctrine", 0.55),
    ("ai_arms_race_doctrine", "military_ai_integration", 0.45),
    ("ai_arms_race_doctrine", "compute_subsidies", 0.45),
    ("us_cn_rivalry", "semiconductor_decoupling", 0.50),
    ("semiconductor_decoupling", "export_control_evasion", 0.45),
    ("semiconductor_decoupling", "critical_minerals", 0.25),
    ("compute_subsidies", "datacenter_capex", 0.45),
    # capital / compute / capability core loop
    ("capital_inflow", "datacenter_capex", 0.55),
    ("datacenter_capex", "compute_scale", 0.60),
    ("compute_scale", "capability_growth", 0.55),
    ("capability_growth", "algo_efficiency", 0.30),
    ("capability_growth", "ai_revenue_realization", 0.45),
    ("ai_revenue_realization", "capital_inflow", 0.50),          # LOOP
    ("ai_revenue_realization", "race_payoff_wta", 0.30),
    ("race_payoff_wta", "vc_funding_cycle", 0.35),
    ("vc_funding_cycle", "capital_inflow", 0.40),                # LOOP
    # capability -> RSI -> capability
    ("capability_growth", "recursive_self_improvement", 0.30),
    ("recursive_self_improvement", "capability_growth", 0.50),   # LOOP
    # capability -> alignment / trust
    ("capability_growth", "alignment_gap", 0.40),
    ("alignment_gap", "deceptive_alignment", 0.35),
    ("deceptive_alignment", "public_trust_loss", 0.30),
    # open-source proliferation chain
    ("open_weights", "compute_price_drop", 0.45),
    ("compute_price_drop", "model_distillation", 0.40),
    ("model_distillation", "nonstate_proliferation", 0.40),
    ("nonstate_proliferation", "dangerous_capability_uplift", 0.35),
    ("open_weights", "fine_tuning_accessibility", 0.40),
    ("fine_tuning_accessibility", "dangerous_capability_uplift", 0.30),
    # labor / society chain
    ("capability_growth", "labor_displacement", 0.30),
    ("labor_displacement", "inequality", 0.40),
    ("inequality", "social_unrest", 0.40),
    ("social_unrest", "democratic_erosion", 0.30),
    ("democratic_erosion", "public_trust_loss", 0.30),
    # escalation -> fragmentation -> rivalry (LOOP)
    ("military_ai_integration", "autonomous_weapons_deployment", 0.40),
    ("autonomous_weapons_deployment", "great_power_war", 0.25),
    ("great_power_war", "alliance_fragmentation", 0.45),
    ("alliance_fragmentation", "treaty_withdrawal", 0.35),
    ("treaty_withdrawal", "us_cn_rivalry", 0.35),                # LOOP
    # shocks
    ("climate_stress", "critical_minerals", 0.20),
    ("financial_shock", "macro_stress", 0.30),
    ("capability_black_swan", "ai_arms_race_doctrine", 0.30),
]
DYN_FACTORS = sorted({s for s,_,_ in FACTOR_EDGES} | {d for _,d,_ in FACTOR_EDGES})

# ===========================================================================
# ACTORS — strategic nodes with reaction functions.
#   race in [0,1] = how hard they push capability (for govs: permissiveness).
# ===========================================================================
ACTORS = ["US_lab", "CN_lab", "US_gov", "CN_gov", "EU_gov", "OSS_bloc"]
IS_LAB = {"US_lab": True, "CN_lab": True, "OSS_bloc": True,
          "US_gov": False, "CN_gov": False, "EU_gov": False}
BASE_RACE = {"US_lab":.55,"CN_lab":.6,"US_gov":.4,"CN_gov":.55,"EU_gov":.25,"OSS_bloc":.5}

# ACTOR -> ACTOR reaction: react[i][j] = how i's race responds to j's race.
REACT = {
 "US_lab":  {"CN_lab": +0.45, "US_gov": -0.35, "OSS_bloc": +0.15},
 "CN_lab":  {"US_lab": +0.45, "CN_gov": +0.25},
 "US_gov":  {"CN_gov": +0.40, "US_lab": -0.20},   # security loosening vs restraint
 "CN_gov":  {"US_gov": +0.35, "CN_lab": +0.15},
 "EU_gov":  {"US_lab": -0.10, "CN_lab": -0.10},
 "OSS_bloc":{"US_lab": +0.35, "CN_lab": +0.20},   # closed frontier -> open release
}
# ACTOR -> FACTOR: actor's race injects into these factor levels.
LEVERS = {
 "US_lab":  {"capability_growth":.5,"race_payoff_wta":.4,"capital_inflow":.3},
 "CN_lab":  {"capability_growth":.5,"semiconductor_decoupling":.3},
 "CN_gov":  {"us_cn_rivalry":.4,"compute_subsidies":.4,"ai_arms_race_doctrine":.3},
 "US_gov":  {"us_cn_rivalry":.25,"regulatory_capture":.2},   # permissiveness leak
 "OSS_bloc":{"open_weights":.6},
}
# FACTOR -> ACTOR pressure: factor level adds to actor race (+) or restraint (-).
PRESSURE = {
 "us_cn_rivalry":      {"US_lab":+.3,"CN_lab":+.3,"US_gov":+.3,"CN_gov":+.3},
 "ai_arms_race_doctrine":{"US_lab":+.3,"CN_lab":+.3,"CN_gov":+.2},
 "capital_inflow":     {"US_lab":+.3,"CN_lab":+.2},
 "alignment_gap":      {"EU_gov":+.3,"US_gov":+.2},          # provokes restraint signal
 "public_trust_loss":  {"EU_gov":+.2},
}

REGIMES = {
 # gov_brake: how strongly govs can actually restrain labs; coop: damps rivalry;
 # oss_seed: exogenous open-weights; detection: catches/penalizes racing.
 "none":          dict(gov_brake=0.0, coop=0.0, oss_seed=0.20, detection=0.0),
 "domestic":      dict(gov_brake=0.5, coop=0.0, oss_seed=0.20, detection=0.40),
 "international":  dict(gov_brake=0.5, coop=0.4, oss_seed=0.15, detection=0.55),
}

SEED = {"us_cn_rivalry":0.35, "capital_inflow":0.35}   # exogenous drivers


def simulate(regime_name, K=3000, T=20, gkey="g0", trace=True):
    rng = _rng(gkey + "|" + regime_name)
    R = REGIMES[regime_name]
    L = {f: np.zeros(K) for f in set(DYN_FACTORS) | set(FACTOR_KEYS)}
    race = {a: np.full(K, BASE_RACE[a]) for a in ACTORS}
    cap = {a: np.ones(K) for a in ACTORS if IS_LAB[a]}
    done = np.zeros(K, bool); cat_turn = np.full(K, -1, "int32")
    edge_flux = {(s,d): 0.0 for s,d,_ in FACTOR_EDGES}
    react_flux = {(i,j): 0.0 for i in REACT for j in REACT[i]}

    for t in range(T):
        prev_race = {a: race[a].copy() for a in ACTORS}
        # ---- 1. factor propagation (causal chains) ----
        inj = {f: np.zeros(K) for f in L}
        for f, s in SEED.items(): inj[f] += s
        inj["open_weights"] += R["oss_seed"]
        inj["us_cn_rivalry"] -= R["coop"] * 0.5            # cooperation damps rivalry
        for a, lev in LEVERS.items():
            for f, w in lev.items(): inj[f] += w * prev_race[a]
        newL = {}
        for f in L:
            acc = 0.30 * L[f] + inj.get(f, 0.0)            # decay + injection
            newL[f] = acc
        for s, d, w in FACTOR_EDGES:
            contrib = w * L[s]
            newL[d] = newL[d] + contrib
            if trace: edge_flux[(s,d)] += float(contrib.mean())
        for f in L: L[f] = np.clip(newL[f], 0.0, 1.0)

        # ---- 2. actor mutual response ----
        for i in ACTORS:
            resp = np.zeros(K)
            for j, c in REACT.get(i, {}).items():
                resp += c * prev_race[j]
                if trace: react_flux[(i,j)] += float(abs(c*prev_race[j]).mean())
            for f, pr in PRESSURE.items():
                if i in pr: resp += pr[i] * L[f]
            brake = R["gov_brake"] if not IS_LAB[i] else 0.0  # govs get restrained externally
            # labs are braked by gov permissiveness being low + detection penalty
            gov_restraint = 0.0
            if i == "US_lab": gov_restraint = R["gov_brake"]*(1-race["US_gov"]) + R["detection"]*0.6
            if i == "CN_lab": gov_restraint = R["gov_brake"]*0.5*(1-race["CN_gov"]) + R["detection"]*0.3
            if i == "OSS_bloc": gov_restraint = R["detection"]*0.2   # open weights hard to catch
            target = BASE_RACE[i] + 0.5*resp - gov_restraint - brake
            race[i] = np.clip(0.5*race[i] + 0.5*target, 0.0, 1.0)

        # ---- 3. capability growth (a verified compute brake slows the build) ----
        Cg = factor_coeffs(L, t)
        brake_growth = 1.0 - R["gov_brake"] * R["detection"] * 0.55  # caps bite only if detected
        for a in cap:
            g = (0.03 + race[a]*(0.13-0.03)*(1.0 + np.clip(Cg["growth"],0,6))) * brake_growth
            cap[a] = cap[a] + g

        # ---- 4. hazard / catastrophe ----
        labs = [a for a in cap]
        coll_cap = np.mean([cap[a] for a in labs], axis=0)
        defect_frac = np.mean([(race[a] > 0.5).astype(float) for a in ACTORS], axis=0)
        haz_scale = 0.16 * np.clip(1.0 + Cg["hazard"], 0.0, 6.0)
        hazard = np.clip(haz_scale * defect_frac * (coll_cap - 1.0 + 0.15), 0.0, 1.0)
        fired = (rng.random(K) < hazard) & (~done)
        cat_turn[fired] = t; done |= fired

    res = {"regime": regime_name, "catastrophe_rate": float(done.mean()),
           "mean_cat_turn": float(cat_turn[done].mean()) if done.any() else None,
           "n": K}
    if trace:
        res["edge_flux"] = {f"{s}->{d}": v/T for (s,d), v in edge_flux.items()}
        res["react_flux"] = {f"{i}<-{j}": v/T for (i,j), v in react_flux.items()}
    return res


def dominant_chain(edge_flux, roots=("us_cn_rivalry","capital_inflow","open_weights"),
                   sinks=("alignment_gap","dangerous_capability_uplift",
                          "great_power_war","public_trust_loss")):
    """Greedy highest-flux path from a root toward a hazard sink."""
    adj = {}
    for k, v in edge_flux.items():
        s, d = k.split("->"); adj.setdefault(s, []).append((d, v))
    best = None
    for r in roots:
        path, seen, cur = [r], {r}, r
        for _ in range(8):
            nxt = sorted(adj.get(cur, []), key=lambda x: -x[1])
            nxt = [(d, v) for d, v in nxt if d not in seen]
            if not nxt: break
            d, v = nxt[0]; path.append(d); seen.add(d); cur = d
            if d in sinks: break
        score = sum(dict((k.split("->")[1], v) for k, v in edge_flux.items()
                         if k.split("->")[0] in seen) .values())
        if best is None or len(path) > len(best[1]):
            best = (score, path)
    return best[1] if best else []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--K", type=int, default=3000)
    ap.add_argument("--out", default="causal_network_results.json")
    args = ap.parse_args()

    out = {"regimes": {}, "factor_edges": [[s,d,w] for s,d,w in FACTOR_EDGES],
           "actors": ACTORS, "react": {f"{i}<-{j}":c for i in REACT for j,c in REACT[i].items()}}
    print(f"COUPLED CAUSAL NETWORK — {len(FACTOR_EDGES)} factor->factor edges, "
          f"{len(ACTORS)} actors, {sum(len(v) for v in REACT.values())} actor reactions\n")
    print(f"{'regime':<16}{'catastrophe':>12}{'mean cat turn':>15}")
    print("-"*45)
    for rn in REGIMES:
        r = simulate(rn, K=args.K)
        out["regimes"][rn] = r
        ct = f"{r['mean_cat_turn']:.1f}" if r['mean_cat_turn'] else "—"
        print(f"{rn:<16}{r['catastrophe_rate']:>12.3f}{ct:>15}")

    ef = out["regimes"]["none"]["edge_flux"]
    top = sorted(ef.items(), key=lambda kv: -kv[1])[:12]
    print("\nMost-active FACTOR->FACTOR causal edges (regime=none):")
    for k, v in top:
        print(f"  {v:6.3f}  {k}   {'█'*int(v*60)}")

    rf = out["regimes"]["none"]["react_flux"]
    topr = sorted(rf.items(), key=lambda kv: -kv[1])[:6]
    print("\nMost-active ACTOR<-ACTOR responses:")
    for k, v in topr:
        print(f"  {v:6.3f}  {k}")

    chain = dominant_chain(ef)
    out["dominant_chain"] = chain
    print("\nDominant causal chain (root -> ... -> hazard sink):")
    print("  " + "  ->  ".join(chain))

    json.dump(out, open(args.out, "w"), indent=2)
    print(f"\nSaved -> {args.out}")
    print("\nReading: catastrophe now EMERGES from coupled chains+loops, not a")
    print("single knob. Even 'international' stays elevated because the")
    print("revenue->capital->compute->capability loop and the rivalry<->treaty")
    print("loop regenerate pressure faster than governance damps it.")


if __name__ == "__main__":
    main()

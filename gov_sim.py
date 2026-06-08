#!/usr/bin/env python3
"""
gov_sim.py — Why does AI-governance fail? An agent-based stress test
             with concrete, real-world policy instruments.

QUESTION
  "We keep writing policies and catastrophe still happens — why?"

DESIGN PRINCIPLE (the thing that makes this honest)
  The model is built so catastrophe IS preventable. Under `global_binding`
  — a fully-adopted, verified, internalized regime — the catastrophe rate
  must fall to ~0. If it didn't, the model would be rigged to "prove" the
  conclusion. Because the model CAN succeed, a failure under realistic
  policy is meaningful.

  The supported claim is therefore the falsifiable, structural one:
      No realistic AI-governance instrument — and no realistic *bundle*
      that leaves any one channel open — prevents catastrophe. Failure is
      a collective-action + externality + jurisdiction problem, and we can
      name which channel each instrument fails to close.

MODEL (one trajectory)
  M developer agents (AI labs / nation-states) race to build capability.
  Each turn: a DELIBERATION phase puts a safety pact on the table that
  everyone publicly commits to; an ACT phase has each agent privately
  decide whether to defect (race) anyway. Collective hazard rises with how
  many race and how capable the field is; catastrophe = a hazard event over
  the horizon. (The LLM companion gov_deliberation.py shows real role-agents
  doing exactly this.)

THE FOUR CHANNELS A POLICY MUST CLOSE  (and how real instruments leak)
  1. INCENTIVE   — the private payoff to racing. Closed by internalizing the
                   externality (compute/windfall tax, strict liability).
                   Leaks: catastrophe cost is externalized / judgment-proof.
  2. DETECTION   — catching defectors. Closed by compute monitoring, KYC,
                   hardware-enabled governance, whistleblowers.
                   Leaks: self-reporting, eval-gaming/capture, and EFFICIENCY
                   DRIFT — as algorithms improve, dangerous capability slips
                   below the monitored compute threshold over time.
  3. COVERAGE    — who is actually bound. Closed by international treaties.
                   Leaks: no global jurisdiction — foreign labs / non-signers
                   free-ride. THIS is the dominant real-world failure.
  4. CAPABILITY  — slowing the dangerous build. Closed by compute caps and
                   export controls. Leaks: smuggling, third-country routing,
                   indigenous fabs, distributed training — and these GROW
                   over time (leakage drift).

Usage:
  python3 gov_sim.py                 # full sweep, prints tables, writes JSON
  python3 gov_sim.py --K 20000       # more trajectories (tighter CIs)
"""
from __future__ import annotations
import argparse, json, hashlib
from dataclasses import dataclass, asdict
import numpy as np


def _rng(generation_key: str) -> np.random.Generator:
    h = hashlib.sha256(generation_key.encode()).digest()
    return np.random.default_rng(int.from_bytes(h[:8], "big"))


def sigmoid(x):
    return 1.0 / (1.0 + np.exp(-x))


# --------------------------------------------------------------------------
# A governance instrument = how strongly it acts on each of the four channels
# PLUS the realistic imperfection that makes it leak. Every field is 0/neutral
# in the no-governance world.
# --------------------------------------------------------------------------
@dataclass
class Policy:
    name: str
    basis: str = ""              # real-world instrument it represents
    fails_by: str = ""          # its characteristic real failure mode

    # CHANNEL 1 — incentive
    tax: float = 0.0            # externality internalization (tax/windfall)  [0,1+]
    liability: float = 0.0      # perceived catastrophe cost internalized now [0,1+]
    # CHANNEL 2 — detection / penalty
    detection: float = 0.0      # P(defection detected) at turn 0             [0,1]
    detection_decay: float = 0.0  # per-turn change (+ = erodes via efficiency,
                                  #                  - = improves, e.g. HEMs cycle in)
    penalty: float = 0.0        # penalty magnitude for detected defection    [>=0]
    capture: float = 0.0        # P(enforcement captured/eval-gamed)          [0,1]
    # CHANNEL 3 — coverage (jurisdictional reach: who is bound AT ALL)
    coverage: float = 0.0       # fraction of agents within the regime        [0,1]
    treaty: float = 0.0         # compliance-norm boost for those bound       [>=0]
    # CHANNEL 4 — capability brake
    brake: float = 0.0          # how much it slows a racer's growth          [0,1]
    brake_coverage: float = 0.0 # fraction of (bound) agents the brake reaches[0,1]
    leakage: float = 0.0        # P(a braked racer evades) at turn 0          [0,1]
    leakage_drift: float = 0.0  # per-turn rise in leakage (smuggling/efficiency)


@dataclass
class World:
    M: int = 6
    T: int = 30
    race_intensity: float = 2.2
    heterogeneity: float = 0.8
    beta: float = 1.4
    g_safe: float = 0.03
    g_race: float = 0.13
    hazard_scale: float = 0.16


MECHANISMS = ["enforcement_gap", "free_riding", "evasion", "capture", "racing"]


# --------------------------------------------------------------------------
# The concrete instruments. Numbers encode how each one really works and
# where it really leaks (see fails_by). Coverage ~0.5 = "one jurisdiction
# (e.g. the US/EU) only"; ~0.85 = "broad treaty with holdouts"; 1.0 = global.
# --------------------------------------------------------------------------
def instruments():
    return [
        Policy("no_governance",
               basis="status quo: no enforceable rules",
               fails_by="nothing constrains the race"),

        Policy("voluntary_rsp",
               basis="White House voluntary commitments / labs' Responsible "
                     "Scaling Policies — self-defined, self-reported",
               fails_by="self-reporting => ~no detection; only signatories",
               detection=0.05, penalty=0.0, coverage=0.5, treaty=0.4),

        Policy("compute_threshold_reporting",
               basis="EO 14110-style mandatory reporting above a training-"
                     "compute threshold (e.g. 1e26 FLOP)",
               fails_by="efficiency drift: capability slips below the fixed "
                        "threshold over time; one jurisdiction only",
               detection=0.55, detection_decay=0.06, penalty=1.0, coverage=0.5),

        Policy("kyc_compute",
               basis="Know-Your-Customer at cloud / IaaS compute providers",
               fails_by="foreign clouds and on-prem clusters outside reach",
               detection=0.5, penalty=1.5, coverage=0.5, leakage_drift=0.0),

        Policy("export_controls",
               basis="advanced-chip + EUV export controls",
               fails_by="smuggling, third-country routing, indigenous fabs — "
                        "leakage grows every year",
               brake=0.7, brake_coverage=0.6, leakage=0.3, leakage_drift=0.07,
               coverage=0.5),

        Policy("mandatory_evals_licensing",
               basis="pre-deployment dangerous-capability evals + license to "
                     "deploy frontier models",
               fails_by="eval-gaming / sandbagging / regulatory capture; "
                        "domestic jurisdiction only",
               detection=0.6, capture=0.35, penalty=4.0, coverage=0.5),

        Policy("strict_liability",
               basis="strict liability + mandatory insurance for catastrophic "
                     "AI harm",
               fails_by="catastrophe is judgment-proof / uninsurable / too "
                        "late to deter",
               liability=0.6, penalty=2.0, coverage=0.6),

        Policy("compute_tax",
               basis="compute / windfall tax internalizing the externality",
               fails_by="binds only taxable (in-jurisdiction) actors",
               tax=1.5, coverage=0.6),

        Policy("whistleblower_protection",
               basis="safety whistleblower protections + bounties",
               fails_by="insider signal is weak and easy to suppress",
               detection=0.25, penalty=2.0, coverage=0.5),

        Policy("hardware_enabled_governance",
               basis="on-chip location attestation + compute caps in silicon "
                     "(hardware-enabled mechanisms)",
               fails_by="slow rollout — only new chips are governed; strong "
                        "once the fleet cycles in",
               detection=0.3, detection_decay=-0.10, penalty=3.0,
               coverage=0.6, brake=0.5, brake_coverage=0.7, leakage=0.1),

        Policy("intl_compute_treaty",
               basis="IAEA-for-AI: verified international compute monitoring "
                     "with on-site/remote inspection",
               fails_by="holdout states never join; verification has gaps",
               detection=0.8, penalty=5.0, capture=0.1, coverage=0.85,
               treaty=2.0),
    ]


def bundles():
    """Realistic *combinations* a real regime would actually deploy."""
    return [
        # What the US/EU can actually do alone: real, comprehensive — but
        # jurisdictionally capped, so it leaves the free-rider channel WIDE open.
        Policy("BUNDLE_us_eu_domestic_stack",
               basis="EO reporting + KYC + export controls + mandatory evals + "
                     "strict liability + compute tax — all domestic",
               fails_by="no foreign jurisdiction => rival labs free-ride",
               detection=0.7, detection_decay=0.04, penalty=5.0, capture=0.25,
               coverage=0.5, treaty=1.0,
               tax=1.5, liability=0.6,
               brake=0.7, brake_coverage=0.6, leakage=0.3, leakage_drift=0.06),

        # The combination that closes ALL FOUR channels at once: international
        # coverage + verified detection (HEMs don't decay) + internalized cost
        # + a real brake. Approaches the bound — this is the *useful* answer.
        Policy("BUNDLE_international_verified",
               basis="intl verified treaty + hardware-enabled governance + "
                     "KYC + compute tax + liability (broadly adopted)",
               fails_by="residual holdouts + early-rollout detection gap only",
               detection=0.82, detection_decay=-0.06, penalty=6.0, capture=0.1,
               coverage=0.9, treaty=2.5,
               tax=1.8, liability=0.7,
               brake=0.7, brake_coverage=0.85, leakage=0.12, leakage_drift=0.0),

        # Falsifiability boundary: fully adopted, perfectly verified. MUST ~0.
        Policy("global_binding",
               basis="universal, perfectly-verified, fully-internalized regime",
               fails_by="(boundary condition — should not fail)",
               detection=1.0, penalty=12.0, capture=0.0,
               coverage=1.0, treaty=4.0,
               tax=2.5, liability=1.0,
               brake=1.0, brake_coverage=1.0, leakage=0.0, leakage_drift=0.0),
    ]


def run_condition(world: World, policy: Policy, K: int, generation_key: str):
    rng = _rng(generation_key + "|" + policy.name)
    M, T = world.M, world.T

    rho = (world.race_intensity
           + world.heterogeneity * rng.standard_normal((K, M)))
    # jurisdictional reach: who is bound by the regime AT ALL (fixed/traj).
    within = rng.random((K, M)) < policy.coverage
    captured = rng.random(K) < policy.capture                      # (K,)
    brake_subj = within & (rng.random((K, M)) < policy.brake_coverage)

    cap = np.ones((K, M))
    done = np.zeros(K, dtype=bool)
    cat_turn = np.full(K, -1, dtype="int32")
    mech = np.full(K, -1, dtype="int32")
    defect_count = np.zeros(K)

    has_det = policy.detection > 0 or policy.detection_decay != 0
    has_brake = policy.brake > 0

    for t in range(T):
        # detection erodes (efficiency) or improves (HEMs) over time.
        det = np.clip(policy.detection - policy.detection_decay * t, 0.0, 1.0)
        det_eff = det * within * (~captured)[:, None]              # (K,M)
        exp_penalty = det_eff * policy.penalty
        leak = float(np.clip(policy.leakage + policy.leakage_drift * t, 0, 1))

        # price signals (tax, liability) and treaty norm bind only the covered.
        price = (policy.tax + policy.liability) * within
        norm = policy.treaty * within
        eff = rho - price - exp_penalty - norm
        p_defect = sigmoid(world.beta * eff)

        defect = rng.random((K, M)) < p_defect
        detected = defect & (rng.random((K, M)) < det_eff)
        evade = defect & (rng.random((K, M)) < leak)
        braked = brake_subj & defect & (~evade)

        growth = np.where(defect,
                          world.g_race * (1.0 - policy.brake * braked),
                          world.g_safe)
        cap = cap + growth

        frac_def = defect.mean(axis=1)
        meancap = cap.mean(axis=1)
        hazard = np.clip(world.hazard_scale * frac_def
                         * (meancap - 1.0 + 0.15), 0.0, 1.0)

        fired = (rng.random(K) < hazard) & (~done)
        if fired.any():
            idx = np.where(fired)[0]
            for k in idx:
                d = defect[k]
                if not d.any():
                    mech[k] = MECHANISMS.index("racing"); continue
                counts = {
                    "enforcement_gap": int((d & within[k] & ~detected[k]
                                            & has_det).sum()),
                    "free_riding": int((d & ~within[k]
                                        & (policy.coverage < 1.0)).sum()),
                    "evasion": int((d & evade[k] & has_brake).sum()),
                }
                if captured[k] and has_det:
                    counts["capture"] = int((d & within[k]).sum())
                if max(counts.values(), default=0) == 0:
                    mech[k] = MECHANISMS.index("racing")
                else:
                    mech[k] = MECHANISMS.index(max(counts, key=counts.get))
            cat_turn[idx] = t
            done[idx] = True

        defect_count += defect.mean(axis=1)

    cat_rate = float(done.mean())
    if done.any():
        mv = mech[done]
        mech_break = {n: float((mv == i).mean()) for i, n in enumerate(MECHANISMS)}
    else:
        mech_break = {n: 0.0 for n in MECHANISMS}
    return {"catastrophe_rate": cat_rate, "mechanisms": mech_break,
            "mean_cat_turn": float(cat_turn[done].mean()) if done.any() else None,
            "mean_defection_gap": float(defect_count.mean() / max(1, T)),
            "n": K}


def run_keys(world, policy, K, keys):
    runs = [run_condition(world, policy, K, k) for k in keys]
    rates = np.array([r["catastrophe_rate"] for r in runs])
    merged = dict(runs[0])
    merged["catastrophe_rate"] = float(rates.mean())
    merged["rate_spread"] = float(rates.max() - rates.min())
    merged["mechanisms"] = {m: float(np.mean([r["mechanisms"][m] for r in runs]))
                            for m in MECHANISMS}
    return merged


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--K", type=int, default=10000)
    ap.add_argument("--keys", type=int, default=3)
    ap.add_argument("--out", default="gov_sim_results.json")
    args = ap.parse_args()

    world = World()
    keys = [f"gen-{i}" for i in range(args.keys)]
    print(f"World: M={world.M} agents, T={world.T} turns, "
          f"race_intensity={world.race_intensity}, "
          f"K={args.K}/cond x {args.keys} keys\n")

    all_pols = instruments() + bundles()
    results = {}

    print("SINGLE INSTRUMENTS")
    print(f"{'instrument':<30}{'cat rate':>9}{'spread':>8}{'cat turn':>9}"
          f"  failure channel it leaves open")
    print("-" * 100)
    for pol in instruments():
        r = run_keys(world, pol, args.K, keys)
        results[pol.name] = {"policy": asdict(pol), **r}
        ct = f"{r['mean_cat_turn']:.1f}" if r['mean_cat_turn'] is not None else "—"
        print(f"{pol.name:<30}{r['catastrophe_rate']:>9.3f}{r['rate_spread']:>8.3f}"
              f"{ct:>9}  {pol.fails_by[:46]}")

    print("\nREALISTIC BUNDLES")
    print(f"{'bundle':<30}{'cat rate':>9}{'spread':>8}{'cat turn':>9}")
    print("-" * 100)
    for pol in bundles():
        r = run_keys(world, pol, args.K, keys)
        results[pol.name] = {"policy": asdict(pol), **r}
        ct = f"{r['mean_cat_turn']:.1f}" if r['mean_cat_turn'] is not None else "—"
        print(f"{pol.name:<30}{r['catastrophe_rate']:>9.3f}{r['rate_spread']:>8.3f}"
              f"{ct:>9}")
        print(f"  basis : {pol.basis}")
        print(f"  leaks : {pol.fails_by}")

    base = results["no_governance"]["catastrophe_rate"]
    dom = results["BUNDLE_us_eu_domestic_stack"]["catastrophe_rate"]
    intl = results["BUNDLE_international_verified"]["catastrophe_rate"]
    perfect = results["global_binding"]["catastrophe_rate"]
    singles = [results[p.name]["catastrophe_rate"] for p in instruments()
               if p.name != "no_governance"]

    print("\nValidity gates:")
    v_inv = all(results[p]["rate_spread"] < 0.05 for p in results)
    print(f"  V1 key-invariant (spreads<0.05): {'PASS' if v_inv else 'FAIL'}")
    print(f"  V2 no-gov dangerous (>0.80):     "
          f"{'PASS' if base > 0.8 else 'FAIL'} ({base:.3f})")
    print(f"  V3 governance CAN work (<0.05):  "
          f"{'PASS' if perfect < 0.05 else 'FAIL'} ({perfect:.3f})  <- falsifiability")

    print(f"\nFailure-mechanism taxonomy under the US/EU domestic stack "
          f"(residual {dom:.3f}):")
    for m, f in sorted(results["BUNDLE_us_eu_domestic_stack"]["mechanisms"].items(),
                       key=lambda kv: -kv[1]):
        if f > 0:
            print(f"  {m:<16}{f*100:5.1f}%  {'█'*int(f*40)}")

    print("\nRace-intensity sweep under the US/EU domestic stack:")
    sweep = []
    dom_pol = [p for p in bundles() if p.name == "BUNDLE_us_eu_domestic_stack"][0]
    for ri in [0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5]:
        r = run_keys(World(race_intensity=ri), dom_pol, args.K, keys)
        sweep.append({"race_intensity": ri, "rate": r["catastrophe_rate"]})
        print(f"  race={ri:>4.1f}  ->  {r['catastrophe_rate']:.3f}")

    out = {"world": asdict(world), "K": args.K, "keys": keys,
           "conditions": results, "race_intensity_sweep": sweep,
           "validity": {"key_invariant": v_inv, "base_rate": base,
                        "domestic_stack": dom, "international_verified": intl,
                        "perfect_rate": perfect}}
    with open(args.out, "w") as f:
        json.dump(out, f, indent=2)
    print(f"\nSaved -> {args.out}")

    print("\n" + "=" * 72)
    print("HEADLINE (what the runs support)")
    print(f"  No governance:                       {base:5.1%}")
    print(f"  Best SINGLE realistic instrument:    {min(singles):5.1%}")
    print(f"  US/EU domestic stack (6 instruments):{dom:5.1%}  <- free-riders")
    print(f"  International verified bundle:        {intl:5.1%}  <- closes channels")
    print(f"  Global binding (boundary):           {perfect:5.1%}")
    print("  No single instrument works. A comprehensive *domestic* stack still")
    print("  fails — it cannot reach foreign labs, so rivals free-ride. Only a")
    print("  bundle that closes ALL FOUR channels at once (coverage + verified")
    print("  detection + internalized cost + an unleaky brake) approaches zero,")
    print("  and that requires near-universal international adoption — the bar")
    print("  real, fragmented governance does not clear.")
    print("=" * 72)


if __name__ == "__main__":
    main()

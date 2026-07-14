#!/usr/bin/env python3
"""pathway_extension.py -- Layer 2: when is a NEW pathway / measure / regulator needed?

A new pathway is required when an actor action creates risk through a mechanism that no
existing closure variable can represent or repair. We make the trigger testable with a
wrong-repair battery: a new pathway is flagged only if, after applying EVERY existing
single-link repair -- and even the global-binding boundary (a universal, perfectly
verified existing regime) -- the residual failure stays high, and a NEW variable closes
it.

Worked case: firms deploy autonomous AI agents that negotiate and coordinate across
organizations. The harm arises among covered, compliant, detected, non-leaking
deployers, so it does not flow through defection/coverage/detection/penalty/leakage.
We model it as a defection-independent coordination-hazard floor (gov_sim World.
coordination_hazard, neutral by default). The new lever is coordination_oversight
(mandatory agent-interaction logging + a cross-sector autonomous-agent oversight body).

The result is an AUTHORITY-GAP diagnosis: the actor who can observe the joint behaviour
is not the actor who can pause it, and no existing measure connects them -- so Cast
flags a new pathway, a new measure, and a new regulator. Scores are relative diagnostics.
"""
import argparse, json
from dataclasses import replace
import gov_sim
from gov_sim import World, run_keys, bundles
from scenarios import apply_link, LINKS

KEYS = [f"gen-{i}" for i in range(3)]
K = 4000
COORD = 0.04   # autonomous inter-agent coordination hazard introduced by the action


def intl(**kw):
    b = next(p for p in bundles() if p.name == "BUNDLE_international_verified")
    return replace(b, **kw)


def gbind(**kw):
    b = next(p for p in bundles() if p.name == "global_binding")
    return replace(b, **kw)


def cat(world, pol):
    gov_sim.FACTORS = gov_sim.FACTORS
    return run_keys(world, pol, K, KEYS)["catastrophe_rate"]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default="pathway_extension_results.json")
    a = ap.parse_args()
    pol = intl(coverage=0.9)
    w0 = World()                              # pre-action
    wA = World(coordination_hazard=COORD)     # autonomous inter-agent coordination deployed

    baseline = cat(w0, pol)
    action = cat(wA, pol)
    print(f"T1 baseline (intl verified)                 {baseline:.3f}")
    print(f"T2 + autonomous inter-agent coordination    {action:.3f}   (impact {action-baseline:+.3f})\n")

    # Wrong-repair battery: every EXISTING single-link repair, plus the perfect boundary.
    print("Wrong-repair battery (existing pathways) -- residual after each repair:")
    existing = {}
    for L in LINKS:
        rw, rp = apply_link(L, wA, pol)
        existing[L] = round(cat(rw, rp), 3)
        print(f"  repair {L:<12} -> {existing[L]:.3f}")
    boundary = round(cat(World(coordination_hazard=COORD), gbind()), 3)
    existing["global_binding_boundary"] = boundary
    print(f"  global-binding boundary (perfect existing regime) -> {boundary:.3f}")

    # Correct repair: the NEW lever (coordination oversight authority + logging).
    newlever = round(cat(World(coordination_hazard=COORD, coordination_oversight=0.95), pol), 3)
    print(f"\nNEW lever (agent-interaction logging + oversight authority) -> {newlever:.3f}")

    best_existing = min(existing.values())
    trigger = (action - baseline > 0.1 and best_existing > 0.5
               and (action - newlever) > 2 * (action - best_existing))
    print(f"\nNew-pathway trigger checks:")
    print(f"  (1) action raises failure                 : {action-baseline:+.3f}  -> {action-baseline>0.1}")
    print(f"  (2) best existing repair leaves residual  : {best_existing:.3f}    -> {best_existing>0.5}")
    print(f"  (3) even the perfect boundary fails       : {boundary:.3f}    -> {boundary>0.5}")
    print(f"  (4) only the NEW lever closes it          : {newlever:.3f} vs best-existing {best_existing:.3f}")
    print(f"  => NEW PATHWAY / MEASURE / REGULATOR required: {trigger}")

    out = dict(K=K, coordination_hazard=COORD, baseline=round(baseline, 3),
               action=round(action, 3), action_impact=round(action - baseline, 3),
               existing_repairs=existing, new_lever=newlever,
               best_existing_residual=round(best_existing, 3),
               new_pathway_triggered=bool(trigger),
               diagnosis="authority gap: observer (deployer) != enforcer; no existing "
                         "measure connects them. New pathway = autonomous inter-agent "
                         "coordination; new measure = mandatory agent-interaction logging; "
                         "new regulator = cross-sector autonomous-agent oversight body.")
    json.dump(out, open(a.out, "w"), indent=2)
    print(f"\nDiagnosis: {out['diagnosis']}")
    print(f"Saved -> {a.out}")


if __name__ == "__main__":
    main()

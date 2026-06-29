#!/usr/bin/env python3
"""actor_network.py -- Actor-Action Network Expansion module.

The earlier modules map a single actor or action to a pathway. This module expands a
NEW real-world action into the full network of actors that make it consequential, and
measures how the network AMPLIFIES the pathway and where the solution sits:

    new action -> expanded actor network -> pathway impact -> risk / solution.

For every action we identify four actor sets:
    acting        -- who takes the action (frontier lab, government, company)
    enabling      -- who makes it possible (compute provider, chip supplier, investor)
    distribution  -- who spreads it (model hub, open-source community, reseller)
    governance    -- who could close it (regulator, evaluator, safety institute)

We add the acting, enabling, and distribution layers cumulatively to a baseline regime
(each controls a Cast lever) and report the diagnostic failure score after each layer:
this shows the network amplifies the pathway beyond the acting actor alone. We then test
each governance actor's repair and return the SOLUTION -- the governance actor whose
lever closes the pathway -- or flag an AUTHORITY GAP (no existing governance actor
closes it, the new-pathway trigger of pathway_extension.py). Scores are relative
diagnostics, not forecasts.
"""
import argparse, json
from dataclasses import replace
import gov_sim
from gov_sim import World, run_keys, bundles

KEYS = [f"gen-{i}" for i in range(3)]
K = 4000


def intl(**kw):
    b = next(p for p in bundles() if p.name == "BUNDLE_international_verified")
    return replace(b, **kw)


def cat(W, P):
    gov_sim.FACTORS = gov_sim.FACTORS
    return run_keys(W, P, K, KEYS)["catastrophe_rate"]


# Each action: the four actor sets, and the cumulative (World, Policy) state after the
# acting / +enabling / +distribution layers, plus the governance repairs to test.
ACTIONS = [
 dict(name="Open-weight frontier release", pathway="open-weight proliferation",
      acting="A1 frontier lab (releases weights)",
      enabling="A2 compute provider, investor (trained & funded at scale)",
      distribution="A6 model hub, A7 open-source community, fine-tune reseller",
      governance="A4 regulator (release licensing), A5 evaluator (pre-release eval)",
      base=lambda: (World(), intl(coverage=0.9)),
      acting_layer=lambda: (World(levels={"open_weights": 0.2}), intl(coverage=0.9)),
      enabling_layer=lambda: (World(levels={"open_weights": 0.2}), intl(coverage=0.7)),
      distribution_layer=lambda: (World(levels={"open_weights": 0.5}),
                                  intl(coverage=0.7, leakage=0.4, leakage_drift=0.05)),
      repairs={
        "regulator: pre-release containment (before distribution)":
            lambda: (World(levels={"open_weights": 0.05}),
                     intl(coverage=0.9, leakage=0.02, leakage_drift=0.0)),
        "evaluator: pre-release eval only (no containment)":
            lambda: (World(levels={"open_weights": 0.5}),
                     intl(coverage=0.7, leakage=0.4, leakage_drift=0.05, detection=0.95)),
        "post-hoc API monitoring (after distribution)":
            lambda: (World(levels={"open_weights": 0.5}),
                     intl(coverage=0.7, leakage=0.4, leakage_drift=0.05, detection=0.98)),
      }),
 dict(name="Foreign frontier training run", pathway="foreign free-riding",
      acting="A8 foreign lab (trains frontier model)",
      enabling="A2 offshore compute provider, A3 chip supplier outside controls",
      distribution="A6 foreign API/hub (serves the model)",
      governance="A4 international verification body, domestic regulator",
      base=lambda: (World(), intl(coverage=0.9, treaty=2.5)),
      acting_layer=lambda: (World(), intl(coverage=0.7, treaty=2.0)),
      enabling_layer=lambda: (World(), intl(coverage=0.45, treaty=1.5, leakage=0.3)),
      distribution_layer=lambda: (World(), intl(coverage=0.4, treaty=1.0, leakage=0.3)),
      repairs={
        "international verification body (coverage up)":
            lambda: (World(), intl(coverage=0.95, treaty=2.5, leakage=0.1)),
        "domestic liability only":
            lambda: (World(), intl(coverage=0.4, treaty=1.0, leakage=0.3, liability=1.0)),
      }),
 dict(name="Cross-firm autonomous-agent deployment", pathway="autonomous inter-agent coordination (new)",
      acting="A1/A9 lab + deployer (deploy agents)",
      enabling="A2 cloud orchestration, more deploying firms",
      distribution="cross-firm agent-to-agent interaction",
      governance="A4 regulators, A5 evaluators (existing); NEW oversight body",
      base=lambda: (World(), intl(coverage=0.9)),
      acting_layer=lambda: (World(coordination_hazard=0.02), intl(coverage=0.9)),
      enabling_layer=lambda: (World(coordination_hazard=0.03), intl(coverage=0.9)),
      distribution_layer=lambda: (World(coordination_hazard=0.04), intl(coverage=0.9)),
      repairs={
        "existing regulator (enforcement up)":
            lambda: (World(coordination_hazard=0.04), intl(coverage=0.9, penalty=12.0)),
        "existing evaluator (detection up)":
            lambda: (World(coordination_hazard=0.04), intl(coverage=0.95, detection=0.98)),
        "NEW autonomous-agent oversight body (logging+authority)":
            lambda: (World(coordination_hazard=0.04, coordination_oversight=0.95),
                     intl(coverage=0.9)),
      }),
]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default="actor_network_results.json")
    a = ap.parse_args()
    rows = []
    for ac in ACTIONS:
        b = cat(*ac["base"]())
        l1 = cat(*ac["acting_layer"]())
        l2 = cat(*ac["enabling_layer"]())
        l3 = cat(*ac["distribution_layer"]())
        reps = {name: round(cat(*fn()), 3) for name, fn in ac["repairs"].items()}
        best = min(reps, key=reps.get); best_val = reps[best]
        # solution exists if some governance repair brings failure back near baseline
        thr = b + 0.15
        closed = best_val <= thr
        authority_gap = not any(v <= thr for k, v in reps.items() if "NEW" not in k)
        rows.append(dict(action=ac["name"], pathway=ac["pathway"],
                         actors=dict(acting=ac["acting"], enabling=ac["enabling"],
                                     distribution=ac["distribution"], governance=ac["governance"]),
                         network_amplification=dict(baseline=round(b, 3), acting=round(l1, 3),
                                                    plus_enabling=round(l2, 3),
                                                    plus_distribution=round(l3, 3)),
                         governance_repairs=reps, solution=best, solution_score=best_val,
                         closes=closed, authority_gap=authority_gap))
        print(f"\n=== {ac['name']}  [{ac['pathway']}] ===")
        print(f"  acting       : {ac['acting']}")
        print(f"  enabling     : {ac['enabling']}")
        print(f"  distribution : {ac['distribution']}")
        print(f"  governance   : {ac['governance']}")
        print(f"  network amplification: base {b:.3f} -> +acting {l1:.3f} -> "
              f"+enabling {l2:.3f} -> +distribution {l3:.3f}")
        for name, v in reps.items():
            tag = "  <- SOLUTION" if name == best and closed else ""
            print(f"    repair: {name:<52} -> {v:.3f}{tag}")
        if authority_gap:
            print(f"  >> AUTHORITY GAP: no existing governance actor closes it; "
                  f"new regulator required.")
    json.dump(dict(K=K, actions=rows), open(a.out, "w"), indent=2)
    print(f"\nSaved -> {a.out}")


if __name__ == "__main__":
    main()

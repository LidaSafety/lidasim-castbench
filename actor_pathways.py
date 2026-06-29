#!/usr/bin/env python3
"""actor_pathways.py -- lever-based actor->pathway matching, made executable.

A new actor (person, company, factory, government, lab, platform) is coded NOT by its
name but by the governance LEVER it controls: which Cast variable a plausible action by
that actor changes (coverage, verification, enforcement, timeliness, containment,
leakage, rivalry, or resilience). The actor is linked to a pathway only when its action
changes one of that pathway's closure conditions.

We make the mapping testable. From a shared, partially-governed baseline regime, each
actor applies its single lever and we measure the signed change in the diagnostic
failure score (an OPENING actor should raise it; a CLOSING actor should lower it). For
actors whose lever is a repairable closure link, we also run the single-link diagnosis
on the post-actor regime to confirm the actor's own link is the operative bottleneck.

Two structural claims fall out and are checked:
  (1) function-not-name: differently-named actors with the SAME lever produce the same
      pathway effect (foreign lab == offshore compute == chip factory -> coverage);
  (2) multi-role actors touch MULTIPLE pathways and move the score more than any single
      role (big tech = lab + hub + deployer).
Scores are relative diagnostics, not forecasts.
"""
import argparse, json
from dataclasses import replace
import gov_sim
from gov_sim import World, run_keys, bundles
from scenarios import apply_link, LINKS, dom

KEYS = [f"gen-{i}" for i in range(3)]
K = 4000

# Shared partially-governed baseline: a coverage gap, moderate detection/penalty, some
# leakage and lag -- so both opening and closing actors can move it.
def base():
    return (World(race_intensity=2.2),
            dom(coverage=0.8, detection=0.6, penalty=3.0, capture=0.2, treaty=1.0,
                detection_decay=0.04, leakage=0.2, leakage_drift=0.03,
                brake=0.7, brake_coverage=0.7))


def lever(world, pol, **kw):
    """Apply an actor's lever. world-level keys (e.g. open_weights, race_intensity,
    hazard_scale) go to World; the rest go to Policy."""
    wkw, pkw = {}, {}
    for k, v in kw.items():
        if k in ("race_intensity", "hazard_scale"):
            pkw  # noop
            wkw[k] = v
        elif k == "open_weights":
            lv = dict(world.levels); lv["open_weights"] = v; wkw["levels"] = lv
        else:
            pkw[k] = v
    return replace(world, **wkw), replace(pol, **pkw)


def cat(world, pol):
    gov_sim.FACTORS = gov_sim.FACTORS
    return run_keys(world, pol, K, KEYS)["catastrophe_rate"]


# Each actor: role subset, the lever (param overrides), predicted pathway + closure
# link, direction (open=raises failure, close=lowers), and the repairable link to check.
ACTORS = [
 dict(name="Foreign frontier lab", subset="A8 foreign lab", lever=dict(coverage=0.45),
      pathway="foreign free-riding", link="coverage", dir="open"),
 dict(name="Offshore compute provider", subset="A2 compute", lever=dict(coverage=0.45),
      pathway="foreign free-riding", link="coverage", dir="open"),
 dict(name="Chip factory outside controls", subset="A3 supply chain",
      lever=dict(coverage=0.45), pathway="foreign free-riding", link="coverage", dir="open"),
 dict(name="Model hub hosting weights", subset="A6 model hub",
      lever=dict(open_weights=0.5), pathway="open-weight proliferation",
      link="containment", dir="open"),
 dict(name="Open-source maintainer", subset="A7 open-weight",
      lever=dict(open_weights=0.5), pathway="open-weight proliferation",
      link="containment", dir="open"),
 dict(name="Subcontractor / reseller", subset="A9 downstream",
      lever=dict(leakage=0.6, leakage_drift=0.07), pathway="capability leakage",
      link="containment", dir="open"),
 dict(name="Investor / funder", subset="amplifier", lever=dict(race_intensity=3.2),
      pathway="rivalry acceleration", link="rivalry", dir="open"),
 dict(name="Military AI program", subset="A8 state", lever=dict(race_intensity=3.2),
      pathway="rivalry acceleration", link="rivalry", dir="open"),
 dict(name="Hospital deployer (no fallback)", subset="A9+A10",
      lever=dict(hazard_scale=0.26), pathway="systemic destabilization",
      link="resilience", dir="open"),
 dict(name="National AI safety regulator", subset="A4 regulator",
      lever=dict(penalty=12.0, detection=0.9), pathway="enforcement gap",
      link="enforcement", dir="close"),
 dict(name="Safety institute / evaluator", subset="A5 evaluator",
      lever=dict(detection=0.9, capture=0.05), pathway="enforcement gap",
      link="verification", dir="close"),
 dict(name="Big tech (lab+hub+deployer)", subset="A1+A6+A9 multi-role",
      lever=dict(open_weights=0.5, leakage=0.6, coverage=0.6),
      pathway="open prolif.\\,+ leakage + free-riding", link="multi", dir="open"),
]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default="actor_pathways_results.json")
    a = ap.parse_args()
    bw, bp = base(); b = cat(bw, bp)
    print(f"shared baseline diagnostic failure score = {b:.3f}\n")
    print(f"{'actor':<32}{'subset':<20}{'pathway':<24}{'dir':>5}{'dScore':>8}{'diag':>13}{'ok':>4}")
    print("-" * 110)
    rows = []
    for ac in ACTORS:
        rw, rp = lever(bw, bp, **ac["lever"])
        r = cat(rw, rp)
        d = round(r - b, 3)
        # repairable-link diagnosis on the post-actor regime (openers only, repairable)
        diag, ok = "-", None
        if ac["dir"] == "open" and ac["link"] in LINKS:
            drops = {L: cat(*apply_link(L, rw, rp)) for L in LINKS}
            diag = min(drops, key=drops.get)  # link whose repair gives the lowest failure
            ok = diag == ac["link"]
        elif ac["dir"] == "open" and ac["link"] == "multi":
            drops = {L: cat(*apply_link(L, rw, rp)) for L in LINKS}
            diag = min(drops, key=drops.get); ok = None
        elif ac["dir"] == "close":
            ok = d < 0  # a closing actor must lower the score
            diag = ac["link"]
        else:
            ok = d > 0  # rivalry/resilience opener: just check sign
        rows.append(dict(actor=ac["name"], subset=ac["subset"], lever=ac["lever"],
                         pathway=ac["pathway"], link=ac["link"], direction=ac["dir"],
                         d_score=d, diagnosed=diag, ok=ok))
        mark = {True: "Y", False: "N", None: "-"}[ok]
        print(f"{ac['name']:<32}{ac['subset']:<20}{ac['pathway'][:23]:<24}{ac['dir']:>5}"
              f"{d:>+8.3f}{str(diag):>13}{mark:>4}")
    # function-not-name: same lever -> same effect
    cov = [r["d_score"] for r in rows if r["actor"] in
           ("Foreign frontier lab", "Offshore compute provider", "Chip factory outside controls")]
    ow = [r["d_score"] for r in rows if r["actor"] in
          ("Model hub hosting weights", "Open-source maintainer")]
    race = [r["d_score"] for r in rows if r["actor"] in ("Investor / funder", "Military AI program")]
    print(f"\nfunction-not-name (same lever -> same dScore):")
    print(f"  coverage actors {cov}  spread {max(cov)-min(cov):.3f}")
    print(f"  open-weight actors {ow}  spread {max(ow)-min(ow):.3f}")
    print(f"  rivalry actors {race}  spread {max(race)-min(race):.3f}")
    bigtech = next(r["d_score"] for r in rows if r["actor"].startswith("Big tech"))
    single_max = max(r["d_score"] for r in rows if r["direction"] == "open" and r["link"] != "multi")
    print(f"multi-role big tech dScore {bigtech:+.3f} vs largest single-role opener {single_max:+.3f}")
    json.dump(dict(K=K, baseline=round(b, 3), actors=rows,
                   function_not_name=dict(coverage=cov, open_weight=ow, rivalry=race,
                                          coverage_spread=round(max(cov)-min(cov), 3)),
                   multirole=dict(big_tech=bigtech, single_max=single_max)),
              open(a.out, "w"), indent=2)
    print(f"\nSaved -> {a.out}")


if __name__ == "__main__":
    main()

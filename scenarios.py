#!/usr/bin/env python3
"""scenarios.py -- Scenario-Based Pathway Evaluation (emergent-diagnosis version).

Each scenario encodes a real governance measure bundle, parameterized FROM the
measure's real properties (e.g. compute reporting is domestic -> low coverage;
voluntary RSP -> low detection), that leaves one failure pathway open. The analyst
codes a HYPOTHESIS: which closure factor is the binding bottleneck (the smallest
factor of P_m = relevance * coverage * verification * enforcement * timeliness).

The simulation does NOT assume that hypothesis. It runs a SINGLE-LINK intervention
sweep: starting from the baseline regime, it flips EXACTLY ONE closure link at a
time toward its closed value, and measures the drop in the stress-test catastrophe
rate. The DIAGNOSED bottleneck is an OUTPUT: the single link whose repair reduces
failure most. The other links are NEGATIVE CONTROLS: plausible single-link repairs
that strengthen the wrong factor and should not close the pathway.

This fixes three soundness problems of the earlier version: (1) the bottleneck is no
longer hand-coded -- it emerges from the sim; (2) the falsifier flips one variable,
not several at once; (3) negative-control numbers are reported, not just asserted.
We then report AGREEMENT between the analyst-coded bottleneck and the simulation-
diagnosed bottleneck as a validation of the load-bearing labels. Cast is a
diagnostic, not a forecaster: rates are relative diagnostics under shared assumptions.
"""
import argparse, json
from dataclasses import replace
import gov_sim
from gov_sim import World, run_keys, bundles

KEYS = [f"gen-{i}" for i in range(3)]
K = 4000

# The five closeable links of the closure condition mapped to ONE sim knob each.
# relevance is excluded: it is whether the measure targets the pathway at all, not a
# repairable regime knob. "containment" is the distribution/leakage link (open-weight
# proliferation and downstream capability leakage).
LINKS = ["coverage", "verification", "enforcement", "timeliness", "containment"]


def apply_link(link, world, pol):
    """Return (world, pol) with EXACTLY ONE closure link flipped to its closed value.
    Every branch changes a single conceptual lever; nothing else moves."""
    w, p = world, pol
    if link == "coverage":
        p = replace(p, coverage=max(p.coverage, 0.95))
    elif link == "verification":
        p = replace(p, detection=0.9)
    elif link == "enforcement":
        p = replace(p, penalty=12.0)
    elif link == "timeliness":
        p = replace(p, detection_decay=-0.06)
    elif link == "containment":
        if "open_weights" in (world.levels or {}):
            lv = dict(world.levels); lv["open_weights"] = lv["open_weights"] * 0.1
            w = replace(w, levels=lv)
        p = replace(p, leakage=0.02, leakage_drift=0.0)
    return w, p


def dom(**kw):
    base = next(p for p in bundles() if p.name == "BUNDLE_us_eu_domestic_stack")
    return replace(base, **kw)


def intl(**kw):
    """international verified bundle (coverage/detection/penalty already closed) --
    used to isolate a single non-coverage pathway so its repair shows cleanly."""
    base = next(p for p in bundles() if p.name == "BUNDLE_international_verified")
    return replace(base, **kw)


# Each scenario: the real measure bundle, the pathway it leaves open, the analyst-
# coded bottleneck HYPOTHESIS, and a baseline regime whose parameters reflect the
# measure's real properties (the single weak link is set by the measure, not chosen
# to be the answer -- the sim must confirm it).
SCENARIOS = [
 dict(name="S1 Evals + licensing", family="loss of control",
      measure="dangerous-capability evals + licensing + safety case",
      pathway="governance lag", coded="timeliness",
      # broad coverage of labs, detection & penalty in place; evals go STALE over time
      base=lambda: (World(), intl(coverage=0.97, detection_decay=0.12))),
 dict(name="S2 Compute reporting + KYC", family="misuse / geopolitical",
      measure="compute-threshold reporting + KYC-for-compute + domestic licensing",
      pathway="foreign free-riding", coded="coverage",
      # comprehensive domestically, but foreign compute providers are uncovered
      base=lambda: (World(), dom(coverage=0.4))),
 dict(name="S3 API monitoring + revocation", family="misuse / governance collapse",
      measure="API monitoring + rate limits + revocation + audits",
      pathway="open-weight proliferation", coded="containment",
      # broad coverage and post-deployment controls, but weights are openly released
      base=lambda: (World(levels={"open_weights": 0.5}), dom(coverage=0.9))),
 dict(name="S4 Incident reporting", family="loss of control / systemic",
      measure="incident reporting + internal monitoring + safety-institute notice",
      pathway="enforcement gap", coded="enforcement",
      # coverage & detection closed; reporting detects, but there are no teeth
      base=lambda: (World(), intl(coverage=0.97, penalty=0.3))),
 dict(name="S5 Frontier licensing", family="misuse / systemic",
      measure="frontier licensing + audited deployment + approved-use restrictions",
      pathway="capability leakage", coded="containment",
      # covered & detected upstream; under race pressure the brake is the live
      # protection, but capability leaks downstream and defeats it
      base=lambda: (World(race_intensity=2.8),
                    intl(coverage=0.97, detection=0.55, penalty=3.0, leakage=0.6,
                         leakage_drift=0.07, brake=0.8, brake_coverage=0.9))),
 dict(name="S6 Treaty + reciprocal pause", family="geopolitical",
      measure="international agreement + reciprocal pause + joint standards",
      pathway="rivalry acceleration", coded="verification",
      # broad coverage and a treaty norm, but verification is not credible
      base=lambda: (World(race_intensity=2.6),
                    dom(coverage=0.97, treaty=2.0, detection=0.2, detection_decay=0.0,
                        penalty=6.0))),
 dict(name="S7 Human fallback", family="systemic destabilization",
      measure="human-fallback requirement + resilience audits + sectoral safety cases",
      pathway="governance lag (systemic)", coded="timeliness",
      # coverage closed; live fallback decays vs growing dependence (decay positive)
      base=lambda: (World(hazard_scale=0.20), intl(coverage=0.97, detection_decay=0.12))),
]


def cat(world, pol):
    gov_sim.FACTORS = gov_sim.FACTORS  # keep default factor catalog
    return run_keys(world, pol, K, KEYS)["catastrophe_rate"]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default="scenarios_results.json")
    a = ap.parse_args()
    rows, agree = [], 0
    hdr = f"{'scenario':<28}{'pathway':<26}{'base':>6}"
    for L in LINKS:
        hdr += f"{L[:5]:>7}"
    hdr += f"  {'diagnosed':>10} {'coded':>11} {'ok':>3}"
    print(hdr); print("-" * len(hdr))
    for s in SCENARIOS:
        bw, bp = s["base"]()
        base = cat(bw, bp)
        drops = {}
        for L in LINKS:
            lw, lp = apply_link(L, bw, bp)
            drops[L] = round(base - cat(lw, lp), 3)
        diagnosed = max(drops, key=drops.get)
        ok = diagnosed == s["coded"]
        agree += int(ok)
        # margin: how much more the diagnosed link helps than the best negative control
        ranked = sorted(drops.values(), reverse=True)
        margin = round(ranked[0] - ranked[1], 3)
        rows.append(dict(name=s["name"], family=s["family"], measure=s["measure"],
                         pathway=s["pathway"], coded_bottleneck=s["coded"],
                         baseline=round(base, 3), link_drops=drops,
                         diagnosed_bottleneck=diagnosed, falsifier_drop=drops[diagnosed],
                         neg_control_max_drop=round(ranked[1], 3),
                         diagnosis_margin=margin, agree=ok))
        line = f"{s['name']:<28}{s['pathway']:<26}{base:>6.2f}"
        for L in LINKS:
            mark = "*" if L == diagnosed else " "
            line += f"{drops[L]:>6.2f}{mark}"
        line += f"  {diagnosed:>10} {s['coded']:>11} {'Y' if ok else 'N':>3}"
        print(line)
    n = len(SCENARIOS)
    summary = dict(K=K, n_scenarios=n, n_agree=agree, agreement=round(agree / n, 3),
                   scenarios=rows)
    json.dump(summary, open(a.out, "w"), indent=2)
    print(f"\nDiagnosed link = single repair with the largest drop (marked *). The other"
          f" four columns are NEGATIVE CONTROLS: single-link repairs of the wrong factor.")
    print(f"Analyst-coded vs simulation-diagnosed bottleneck agree on {agree}/{n} "
          f"scenarios ({agree/n:.0%}).")
    print(f"Saved -> {a.out}")


if __name__ == "__main__":
    main()

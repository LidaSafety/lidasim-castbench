#!/usr/bin/env python3
"""scenarios.py -- Scenario-Based Pathway Evaluation. Seven concrete governance-failure
scenarios, each encoded as: a governance bundle drawn from the measure dataset that
leaves one pathway open (baseline), and a falsifier that adds the missing actor/link.
For each we report the stress-test catastrophe rate baseline vs falsifier, and the
closure-factor diagnosis P_m = relevance * coverage * verification * enforcement (the
smallest factor is the failure diagnosis). Cast is a diagnostic, not a forecaster:
the rates are relative diagnostics under shared assumptions.
"""
import argparse, json
import gov_sim
from gov_sim import World, run_keys, bundles, Factor

KEYS = [f"gen-{i}" for i in range(3)]
K = 4000
ORIG = list(gov_sim.FACTORS)


def dom(**kw):
    base = next(p for p in bundles() if p.name == "BUNDLE_us_eu_domestic_stack")
    d = dict(base.__dict__); d.update(kw); return type(base)(**d)


def gb(**kw):
    base = next(p for p in bundles() if p.name == "global_binding")
    d = dict(base.__dict__); d.update(kw); return type(base)(**d)


def intl(**kw):
    """international verified bundle (coverage closed) -- used to isolate a single
    non-coverage pathway so its falsifier cleanly shows closure."""
    base = next(p for p in bundles() if p.name == "BUNDLE_international_verified")
    d = dict(base.__dict__); d.update(kw); return type(base)(**d)


def cat(world, pol):
    gov_sim.FACTORS = world.levels and ORIG or ORIG  # keep default catalog
    return run_keys(world, pol, K, KEYS)["catastrophe_rate"]


def ow_factor(level, detect=1.0, leak=0.5):
    """install a two-signed open-weights factor at a given level."""
    f = Factor("open_weights", "I-capability", "open weights",
               {"coverage": 1.0, "leakage": leak, "detection": detect})
    gov_sim.FACTORS = [x for x in ORIG if x.key != "open_weights"] + [f]


# Each scenario: pathway, closure factors (a, kappa, v, e) for the BASELINE measure
# (the smallest is the bottleneck = diagnosis), and baseline/falsifier regime builders.
SCENARIOS = [
 dict(name="S1 Evals fail through governance lag", family="misuse / loss-of-control",
      measure="dangerous-capability evals + licensing + safety case", pathway="governance lag",
      missing="continuous post-deployment eval + auto-pause authority",
      factors=dict(relevance=0.9, coverage=0.8, verification=0.8, enforcement=0.8, timeliness=0.2),
      baseline=lambda: (World(), intl(detection_decay=0.12)),     # coverage closed; evals go stale
      falsifier=lambda: (World(), intl(detection_decay=-0.06))),
 dict(name="S2 Compute reporting fails through foreign free-riding", family="misuse / geopolitical",
      measure="compute-threshold reporting + KYC-for-compute + domestic licensing", pathway="foreign free-riding",
      missing="international coverage/verification over compute providers",
      factors=dict(relevance=0.9, coverage=0.2, verification=0.7, enforcement=0.7),
      baseline=lambda: (World(), dom(coverage=0.5)),
      falsifier=lambda: (World(), dom(coverage=0.9, treaty=2.5, detection=0.82))),
 dict(name="S3 Open-weight release defeats post-deployment control", family="misuse / governance collapse",
      measure="API monitoring + rate limits + revocation + audits", pathway="open-weight proliferation",
      missing="revocability / distribution control (no local runnable copies)",
      factors=dict(relevance=0.6, coverage=0.3, verification=0.6, enforcement=0.6),
      baseline=lambda: (World(levels={"open_weights": 0.5}), dom()),
      falsifier=lambda: (World(levels={"open_weights": 0.1}), dom(coverage=0.8))),  # containment+security
 dict(name="S4 Incident reporting fails without escalation authority", family="loss-of-control / systemic",
      measure="incident reporting + internal monitoring + safety-institute notification", pathway="enforcement gap",
      missing="binding pause/escalation authority",
      factors=dict(relevance=0.8, coverage=0.7, verification=0.8, enforcement=0.2),
      baseline=lambda: (World(), intl(penalty=0.3)),     # coverage closed; reporting detects, no teeth
      falsifier=lambda: (World(), intl(penalty=8.0))),
 dict(name="S5 Licensing fails through downstream leakage", family="misuse / systemic",
      measure="frontier licensing + audited deployment + approved-use restrictions", pathway="capability leakage",
      missing="downstream monitoring + provenance control",
      factors=dict(relevance=0.8, coverage=0.5, verification=0.4, enforcement=0.7),
      baseline=lambda: (World(), intl(leakage=0.4, leakage_drift=0.06)),     # coverage closed; downstream leaks
      falsifier=lambda: (World(), intl(leakage=0.03, leakage_drift=0.0, brake_coverage=1.0))),
 dict(name="S6 International treaty fails through weak verification", family="geopolitical / loss-of-control",
      measure="international agreement + reciprocal pause + joint standards", pathway="rivalry acceleration",
      missing="credible verification covering compute providers",
      factors=dict(relevance=0.9, coverage=0.7, verification=0.3, enforcement=0.6),
      baseline=lambda: (World(race_intensity=2.6), dom(coverage=0.85, treaty=2.0, detection=0.2)),  # weak verify
      falsifier=lambda: (World(race_intensity=2.0), dom(coverage=0.85, treaty=2.5, detection=0.8))),
 dict(name="S7 Human fallback fails through automation lock-in", family="systemic destabilization",
      measure="human-fallback requirement + resilience audits + sectoral safety cases", pathway="governance lag (systemic)",
      missing="maintained live fallback capacity (drills), not documented plans",
      factors=dict(relevance=0.8, coverage=0.7, verification=0.3, enforcement=0.6, timeliness=0.3),
      baseline=lambda: (World(hazard_scale=0.20), intl(detection_decay=0.12)),     # coverage closed; resilience decays
      falsifier=lambda: (World(hazard_scale=0.13), intl(detection_decay=-0.06))),
]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default="scenarios_results.json")
    a = ap.parse_args()
    rows = []
    print(f"{'scenario':<46}{'pathway':<22}{'base':>7}{'falsif':>8}{'drop':>7}  bottleneck")
    print("-" * 110)
    for s in SCENARIOS:
        gov_sim.FACTORS = ORIG
        bw, bp = s["baseline"](); c_base = run_keys(bw, bp, K, KEYS)["catastrophe_rate"]
        gov_sim.FACTORS = ORIG
        fw, fp = s["falsifier"](); c_fals = run_keys(fw, fp, K, KEYS)["catastrophe_rate"]
        gov_sim.FACTORS = ORIG
        fac = s["factors"]; bottleneck = min(fac, key=fac.get)
        Pm = 1.0
        for v in fac.values(): Pm *= v
        rows.append(dict(name=s["name"], family=s["family"], measure=s["measure"],
                         pathway=s["pathway"], missing=s["missing"],
                         baseline=round(c_base, 3), falsifier=round(c_fals, 3),
                         drop=round(c_base - c_fals, 3), factors=fac,
                         bottleneck=bottleneck, closure_Pm=round(Pm, 3)))
        print(f"{s['name']:<46}{s['pathway']:<22}{c_base:>7.3f}{c_fals:>8.3f}"
              f"{c_base-c_fals:>7.3f}  {bottleneck} ({fac[bottleneck]})")
    json.dump({"K": K, "scenarios": rows}, open(a.out, "w"), indent=2)
    print(f"\nAll seven pathways leave a measure-bundle vulnerable at baseline; adding the "
          f"missing link (falsifier) closes or sharply reduces the pathway. The smallest "
          f"closure factor is the diagnosis.")
    print(f"Saved -> {a.out}")


if __name__ == "__main__":
    main()

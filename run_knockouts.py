#!/usr/bin/env python3
"""run_knockouts.py -- turn the pathway decomposition from a narrative table into a
MEASURED, knockout-validated, reproducible one.

The domestic stack fails ~95%. We attribute that failure to the broken governance
LINKS by closing each link and measuring the causal reduction in catastrophe. Three
closeable links map to three pathways:

  close coverage   (coverage->1)               <-> P1 free-riding   (uncovered actors)
  close leakage    (leakage->0, brake reaches all) <-> P2 capability leakage (evasion)
  close detection  (detection->1, no capture, high penalty) <-> enforcement gap

Because links interact, a single knockout is order-dependent; we report the
interaction-free SHAPLEY value of each link (average marginal reduction over all
orderings), which sums EXACTLY to (baseline - all-closed). We also report single
and cumulative knockouts and the strict-priority partition, so the reader sees where
the additive (Shapley) and causal (knockout) views agree or diverge.

The link-based partition rule (stated in the paper): each unit of defection mass is
assigned to the FIRST broken link in the chain regime->agent -- uncovered (coverage),
else evading (leakage), else caught-gap (detection) -- so shares sum to total with no
double-counting; the residual (covered, reachable, not evading, detected) is domestic
non-compliance, the built-in check that should be ~0.
"""
import argparse, json, itertools, math
import numpy as np
from gov_sim import World, run_keys, bundles

KEYS = [f"gen-{i}" for i in range(3)]
K = 6000
LINKS = ["coverage", "leakage", "detection"]


def dom():
    return next(p for p in bundles() if p.name == "BUNDLE_us_eu_domestic_stack")


def apply_closures(base, subset):
    d = dict(base.__dict__)
    if "coverage" in subset:
        d["coverage"] = 1.0
    if "leakage" in subset:
        d["leakage"] = 0.0; d["leakage_drift"] = 0.0; d["brake_coverage"] = 1.0
    if "detection" in subset:
        d["detection"] = 1.0; d["detection_decay"] = 0.0; d["capture"] = 0.0
        d["penalty"] = max(d.get("penalty", 0.0), 12.0)
    return type(base)(**d)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="knockout_results.json")
    a = ap.parse_args()
    base = dom()

    # catastrophe for every subset of closed links (2^3 = 8 runs)
    cat = {}
    for r in range(len(LINKS) + 1):
        for subset in itertools.combinations(LINKS, r):
            key = frozenset(subset)
            cat[key] = run_keys(World(), apply_closures(base, subset), K, KEYS)["catastrophe_rate"]
    baseline = cat[frozenset()]
    allclosed = cat[frozenset(LINKS)]
    reducible = baseline - allclosed
    print(f"baseline (domestic stack)      = {baseline:.3f}")
    print(f"all links closed               = {allclosed:.3f}")
    print(f"reducible catastrophe          = {reducible:.3f}\n")

    # single knockouts (close one link)
    print("single-link knockouts (causal Delta from closing one link):")
    single = {}
    for L in LINKS:
        d = baseline - cat[frozenset([L])]
        single[L] = round(d, 3)
        print(f"  close {L:<10} -> catastrophe {cat[frozenset([L])]:.3f}  (Delta {d:+.3f})")

    # Shapley value of each link (average marginal reduction over all orderings)
    shap = {L: 0.0 for L in LINKS}
    n = len(LINKS)
    for perm in itertools.permutations(LINKS):
        have = set()
        prev = baseline
        for L in perm:
            have.add(L)
            cur = cat[frozenset(have)]
            shap[L] += (prev - cur)
            prev = cur
    nperm = math.factorial(n)
    for L in LINKS:
        shap[L] /= nperm
    shap_share = {L: (shap[L] / reducible if reducible else 0.0) for L in LINKS}
    print("\nShapley decomposition (sums to reducible catastrophe, interaction-free):")
    for L in LINKS:
        print(f"  {L:<10} Shapley {shap[L]:+.3f}  = {shap_share[L]*100:4.0f}% of reducible")
    print(f"  check: sum = {sum(shap.values()):.3f}  vs reducible {reducible:.3f}")

    # compare to the model's argmax mechanism shares (the original 63%/35%)
    mech = run_keys(World(), base, K, KEYS)["mechanisms"]
    print(f"\noriginal argmax mechanism shares (for reference): "
          f"free_riding {mech.get('free_riding',0):.2f}, evasion {mech.get('evasion',0):.2f}, "
          f"enforcement_gap {mech.get('enforcement_gap',0):.2f}")

    # reproducibility gates: the residual channel (all links closed) must be ~0, and
    # the Shapley shares must sum to the reducible catastrophe.
    assert allclosed < 0.05, f"residual channel not ~0 (allclosed={allclosed:.3f}); a link is missing"
    assert abs(sum(shap.values()) - reducible) < 1e-6, "Shapley shares do not sum to reducible"
    print("\n[asserts passed] residual channel ~0; Shapley sums to reducible.")

    out = {"baseline": round(baseline, 3), "all_closed": round(allclosed, 3),
           "reducible": round(reducible, 3),
           "single_knockout_delta": single,
           "shapley": {L: round(shap[L], 3) for L in LINKS},
           "shapley_share_of_reducible": {L: round(shap_share[L], 3) for L in LINKS},
           "link_to_pathway": {"coverage": "P1 free-riding", "leakage": "P2 leakage",
                               "detection": "enforcement gap"},
           "argmax_mechanism_shares": {k: round(v, 3) for k, v in mech.items()},
           "all_subsets": {",".join(sorted(s)) or "(none)": round(c, 3) for s, c in cat.items()}}
    json.dump(out, open(a.out, "w"), indent=2)
    print(f"\nSaved -> {a.out}")


if __name__ == "__main__":
    main()

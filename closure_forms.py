#!/usr/bin/env python3
"""closure_forms.py -- is the bottleneck diagnosis robust to the closure aggregator?

The paper scores a measure's closure as a multiplicative bottleneck model
C = product of {coverage, verification, enforcement, timeliness, containment}. A reviewer
may ask whether the multiplicative form drives the result. We compare the diagnosed
bottleneck (and the ranking of cases by closure) under three aggregators:
  multiplicative : C = prod(f)                  (the paper's conservative form)
  min-link       : C = min(f)                   (Leontief / perfect complements)
  additive-thr   : C = mean(f); a factor is binding if it falls below threshold tau
Diagnosis = the binding (smallest / below-threshold) factor. Factor vectors are
author-illustrative per scenario (the coded weak link is low, others high) and clearly
labeled as such; only ordering is interpreted.
"""
import json
from statistics import mean

TAU = 0.5
VEC = {  # scenario -> closure-factor vector (coded weak link is the low one)
 "S1 evals/lag":        dict(coverage=.9, verification=.8, enforcement=.8, timeliness=.2, containment=.9),
 "S2 compute/free-ride":dict(coverage=.2, verification=.7, enforcement=.7, timeliness=.8, containment=.8),
 "S3 open weights":     dict(coverage=.85,verification=.6, enforcement=.6, timeliness=.7, containment=.3),
 "S4 incident/enforce": dict(coverage=.9, verification=.8, enforcement=.2, timeliness=.8, containment=.9),
 "S5 licensing/leak":   dict(coverage=.9, verification=.5, enforcement=.7, timeliness=.8, containment=.3),
 "S6 treaty/verify":    dict(coverage=.85,verification=.3, enforcement=.6, timeliness=.8, containment=.9),
 "S7 fallback/lag":     dict(coverage=.9, verification=.6, enforcement=.6, timeliness=.3, containment=.8),
}
CODED = {"S1 evals/lag":"timeliness","S2 compute/free-ride":"coverage","S3 open weights":"containment",
         "S4 incident/enforce":"enforcement","S5 licensing/leak":"containment","S6 treaty/verify":"verification",
         "S7 fallback/lag":"timeliness"}


def prod(f):
    p = 1.0
    for v in f.values(): p *= v
    return p


def diagnose(f, form):
    if form == "multiplicative":   # smallest factor has the largest marginal on the product
        return min(f, key=f.get)
    if form == "min_link":
        return min(f, key=f.get)
    if form == "additive_thr":     # binding = the smallest factor below tau (else smallest)
        below = {k: v for k, v in f.items() if v < TAU}
        return min(below or f, key=(below or f).get)


def score(f, form):
    return prod(f) if form == "multiplicative" else (min(f.values()) if form == "min_link" else mean(f.values()))


def main():
    forms = ["multiplicative", "min_link", "additive_thr"]
    rows, agree_coded = [], 0
    print(f"{'scenario':<22}{'coded':<13}" + "".join(f"{x:<15}" for x in forms))
    for s, f in VEC.items():
        diags = {form: diagnose(f, form) for form in forms}
        same = len(set(diags.values())) == 1
        ok = diags["multiplicative"] == CODED[s]
        agree_coded += int(ok)
        rows.append(dict(scenario=s, coded=CODED[s], diagnoses=diags,
                         invariant=same, scores={form: round(score(f, form), 3) for form in forms}))
        print(f"{s:<22}{CODED[s]:<13}" + "".join(f"{diags[form]:<15}" for form in forms)
              + ("  invariant" if same else "  DIFFERS"))
    n = len(VEC)
    inv = sum(r["invariant"] for r in rows)
    # ranking agreement: order scenarios by closure score under each form
    order = {form: [s for s, _ in sorted(VEC.items(), key=lambda kv: score(kv[1], form))] for form in forms}
    rank_same_mult_min = order["multiplicative"] == order["min_link"]
    out = dict(tau=TAU, n=n, bottleneck_invariant_across_forms=f"{inv}/{n}",
               diagnosis_matches_coded=f"{agree_coded}/{n}",
               ranking_multiplicative_eq_minlink=rank_same_mult_min, rows=rows)
    json.dump(out, open("closure_forms_results.json", "w"), indent=2)
    print(f"\nbottleneck diagnosis invariant across all three forms: {inv}/{n}")
    print(f"diagnosis matches coded weak link: {agree_coded}/{n}")
    print(f"closure ranking identical (multiplicative vs min-link): {rank_same_mult_min}")
    print("Saved -> closure_forms_results.json")


if __name__ == "__main__":
    main()

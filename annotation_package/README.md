# Cast expert annotation package

## What this is
Blind annotation sheets for the load-bearing labels in the Cast governance-measure
framework. Existing automated agreement is moderate on the interpretive labels
(intended pathway, closure link) and low on catastrophe family; human expert
double-annotation is the next validation step. These sheets let you produce it.

## How to use
1. Recruit at least TWO independent annotators per sheet (more is better).
2. Each annotator fills the empty columns using ONLY the provided text and
   `codebook.md`. Do NOT consult the author labels in `author_reference/`.
3. Annotators must not confer while coding.
4. Return each filled CSV (e.g. `annotate_measures_<annotator>.csv`).

## What we compute from the returns
- Per-field inter-annotator agreement (Cohen's / Fleiss' kappa).
- Disagreements adjudicated by a third annotator or discussion; the resolved labels
  become the gold dataset.
- Priority fields (lowest automated agreement, code these most carefully):
  catastrophe_family and intended_pathway.

## Sheets
- annotate_measures.csv          26 governance measures: code category, family,
                                 pathway, binding, closure link, required actor
                                 subsets, verification, enforcement, timeliness,
                                 expected failure mode, evidence strength.
- annotate_scenarios.csv         7 scenarios: name the bottleneck closure link; rate
                                 plausibility, whether the falsifier targets the right
                                 mechanism, and usefulness (1-5).
- annotate_events.csv            10 real events: code pathway, actor subsets, the Cast
                                 variable update, family, and whether the mapping is
                                 grounded in the source; mark uncertainty.
- annotate_actions_benchmark.csv 12 actions: list relevant actor subsets, pathway(s),
                                 and per-variable direction (+1/-1/0).

`author_reference/` holds the current author labels for adjudication ONLY; keep it
away from annotators until coding is complete.

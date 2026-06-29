# Cast — Human Expert Annotation Kit

This kit contains **everything a human annotator needs** to validate the Cast
governance-failure-pathway dataset, plus the author reference labels for
adjudication. It corresponds to the Layer-4 human expert audit in the paper.

There are **two complementary annotation tasks**. Most audits only need one or
both of `blind_sheets/` and `chain_audit/`.

---

## 1. `blind_sheets/` — code the labels from scratch (blind)

Annotators read only the provided text + `codebook.md` and fill the empty
columns. **Do not look in `author_reference/` while coding.**

| Sheet | Rows | What to code |
|-------|------|--------------|
| `annotate_measures.csv` | 26 governance measures | category, catastrophe family, intended pathway, binding level, closure link, required actor subsets, verification, enforcement, timeliness, expected failure mode, evidence strength |
| `annotate_scenarios.csv` | 7 scenarios | the single bottleneck closure link; plausibility; whether the falsifier targets the right mechanism; usefulness (1–5) |
| `annotate_events.csv` | 10 real events | pathway, actor subsets, Cast-variable update, family, whether the mapping is grounded in the source; uncertainty |
| `annotate_actions_benchmark.csv` | 12 actions | relevant actor subsets, pathway(s), per-variable direction (+1/−1/0) |

Priority fields (lowest automated agreement — code most carefully):
**catastrophe_family** and **intended_pathway**.

## 2. `chain_audit/` — rate the proposed cause-effect chains

`expert_audit_sample.csv` shows, for each item, the source excerpt and our
proposed chain (gap → capability/hazard movement → failed control → endpoint →
pathway → Cast variable → bottleneck). The annotator fills the `expert_*`
columns, rating **each chain step** plus the pathway, bottleneck, and repair
(Yes/No/Unsure) and usefulness (1–5), with free-text notes. This is the sheet
that produces the Table 8 numbers in the paper (chain-step, pathway, bottleneck,
repair agreement and inter-rater κ).

---

## How to run the audit

1. Recruit **at least two independent annotators per sheet** (three for the
   minimal chain audit: 3 experts × 12 stratified rows).
2. Each annotator works **alone**, using only the sheet text + `codebook.md`.
3. Annotators must not confer while coding and must not open `author_reference/`.
4. Return each filled CSV named with the annotator id, e.g.
   `annotate_measures_ann1.csv`, `expert_audit_sample_ann2.csv`.

### What is computed from the returns
- Per-field inter-annotator agreement (Cohen's / Fleiss' κ).
- Disagreements adjudicated by a third annotator or discussion; the resolved
  labels become the gold dataset.

---

## 3. `author_reference/` — reference labels (adjudication only)

Included here at the maintainer's request. **Keep this folder away from
annotators until coding is complete**; it is for adjudication and for measuring
agreement against the author hypotheses.

| File | Reference content |
|------|-------------------|
| `measures_author.csv` | author labels for the 26 measures |
| `scenarios_author.csv` | author-coded bottleneck per scenario |
| `events_author.csv` | author labels for the 10 events |
| `actions_benchmark_author.csv` | author labels for the 12 actions |
| `incidents_silver_reference.csv` | rule-derived **silver** pathway/bottleneck labels from independent AIID incident attributes |
| `full_pathway_chains_reference.csv` | the full source-grounded chain dataset (every row with verbatim source excerpt + URL) |

## `codebook.md`
The label definitions for every field: pathways, closure variables, actor
subsets (A1–A10), catastrophe families, and binding levels. Required reading
before coding any sheet.

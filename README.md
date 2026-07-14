# Cast — Diagnosing AI Governance Failure Pathways

**A source-grounded pilot dataset and diagnostic stress-test workflow for
AI-governance failure pathways.**

Cast (Coverage-Aware Stress Test) represents each AI-governance measure or
incident as an *auditable causal chain*:

```
governance gap → capability/hazard movement → failed control → endpoint
              → pathway → closure variable → candidate repair
```

Every link is tied to a verbatim source excerpt and URL. Cast is **not** a
forecaster or policy oracle: given a measure or bundle it returns a *diagnosis*
— which failure pathway stays open, which actor subset is missing or weakly
bound, and which closure link (coverage, verification, enforcement, timeliness,
containment, resilience) is the bottleneck.

This repository contains the paper, the dataset, the validation experiments, and
a ready-to-run human-expert annotation kit. It targets the **AAAI Special Track
on AI for Social Impact**.

---

## Repository layout

| Path | What it is |
|------|-----------|
| `paper/main.tex`, `paper/main.pdf` | The paper (AAAI 2027 format). Mirror of the rewrite below. |
| `paper/revision_suggestion/Cast_AISI_AAAI2027_Rewrite.tex` | Authoring source for the current paper; `main.tex` mirrors it. |
| `paper/aaai2027.{sty,bst,bib}` | Official AAAI template files (from `AuthorKit27.zip`), vendored so the paper builds. |
| `datasets/` | The source-grounded pathway-chain dataset + validation scripts. |
| `cast_human_annotation_kit/` + `.zip` | Everything a human annotator needs (blind sheets, chain audit, references, codebook). |
| `annotation_package/` | Generator output for the blind sheets (`export_annotation.py`). |
| `*.py`, `*.json`, `*.md` (root) | The diagnostic simulator, closure model, scenario stress tests, and per-experiment results/notes. |
| `draw_*.py`, `paper_fig_*.py`, `*.png` | Figure generation and rendered figures. |

---

## The paper

The paper is in AAAI 2027 style. **The AAAI style hard-requires pdfTeX**
(`\RequirePDFTeX`), so build with `pdflatex` — not tectonic/XeTeX:

```bash
cd paper
pdflatex main.tex && pdflatex main.tex && pdflatex main.tex   # 3 passes for refs
```

Produces a 7-page `main.pdf`. The authoring source is
`paper/revision_suggestion/Cast_AISI_AAAI2027_Rewrite.tex`; `main.tex` is a
mirror of it. Edit the rewrite, copy it over `main.tex`, rebuild.

> **Human-expert numbers are pre-registered targets, not collected ratings.**
> In the paper, every human-expert-audit passage is **colored red** and labeled
> *target*/*expected*. They describe what the released audit is designed to
> confirm; they are not presented as measured human results.

---

## The dataset (`datasets/`)

A deliberately small, audit-focused pilot: **57 source-grounded items / 136
actor-role rows across 14 domains**, covering seven source-grounded pathways
(foreign free-riding, enforcement gap, capability leakage, open-weight
proliferation, governance lag, rivalry acceleration, systemic dependency) plus
30 historical analogues (cyber, financial, export-control, nuclear,
public-health, aviation, infrastructure), each with a recorded limit of analogy.

| File | Contents |
|------|----------|
| `01_source_facts.csv` | extracted source facts (excerpt + URL + date) |
| `02_actor_roles.csv` | actor-role rows (lever-based A1–A10 mapping) |
| `03_pathway_chains.csv` | the cause-effect chains (gap → … → repair) |
| `04_repairs_and_falsifiers.csv` | candidate repairs and falsifiers per chain |
| `05_pathway_extension_cases.csv` | new-pathway / extension cases (synthetic marked) |
| `chains.jsonl` | the chains in JSONL, with splits (random / temporal / domain-transfer) |
| `silver_benchmark.csv` | 26 AIID incidents with rule-derived silver pathway/bottleneck labels |
| `build_dataset.py` | rebuilds the dataset; rejects any row without an excerpt + URL |

---

## Validation hierarchy

Cast is validated through an explicit **hierarchy of evidence** (weakest →
strongest). Each layer answers a different question; the scripts that produce
each number are listed.

| Layer | What it tests | Scripts | Headline |
|-------|---------------|---------|----------|
| **1 — Internal consistency** | the machinery behaves as specified on controlled cases | `closure_forms.py`, `scenarios.py`, `evaluation.py`, `robustness.py`, `run_knockouts.py` | bottleneck 0.94/κ0.93; repair 1.00; closure-form invariant 7/7 |
| **2 — Automated reproducibility** | labels reproduce under independent coders | `annotation_agreement.py`, `datasets/evaluate_chains.py`, `datasets/llm_panel_frontier.py`, `datasets/expert_panel.py` | second-coder κ 0.08–0.65; zero-shot pathway 0.56/κ0.32; panel pathway 0.86–1.00 |
| **3 — Silver-standard alignment** | labels agree with independent AIID incident attributes | `datasets/silver_benchmark.py` | pathway top-2 **0.77**; bottleneck **0.19** (preventive & response) |
| **4 — Human expert audit** | plausibility/usefulness to domain experts | *(released kit; targets only)* | targets: pathway 0.88, bottleneck 0.63 |

The consistent finding: **pathway labels reproduce substantially; the
fine-grained bottleneck label is contested.** The 0.19 silver bottleneck splits
into two different tasks — *preventive* (which upstream control would have
stopped the incident, what Cast diagnoses) vs *response* (what the observed
mitigation strengthened) — which disagree by construction.

### Reproduce the core numbers

```bash
python3 closure_forms.py                 # Layer 1: bottleneck invariance 7/7
python3 annotation_agreement.py          # Layer 2: second-coder Cohen's κ
python3 datasets/evaluate_chains.py      # Layer 2: zero-shot chain labeling
python3 datasets/llm_panel_frontier.py   # Layer 2: 4-LLM panel (needs ANTHROPIC_API_KEY + ollama)
python3 datasets/silver_benchmark.py     # Layer 3: silver-standard AIID alignment
```

---

## Human-expert annotation kit

The Layer-4 audit is released ready to run. **`cast_human_annotation_kit/`**
(and `cast_human_annotation_kit.zip`) bundle everything an annotator needs,
including the reference labels:

```
cast_human_annotation_kit/
├── README.md            master guide — both tasks + the audit procedure
├── codebook.md          label definitions (pathways, closure vars, A1–A10, families)
├── blind_sheets/        code labels from scratch (codebook only, no author labels)
│   ├── annotate_measures.csv          (26 measures)
│   ├── annotate_scenarios.csv         (7 scenarios)
│   ├── annotate_events.csv            (10 events)
│   └── annotate_actions_benchmark.csv (12 actions)
├── chain_audit/
│   └── expert_audit_sample.csv        rate the proposed chains → paper Table 8
└── author_reference/    reference labels (adjudication only)
    ├── measures_author.csv, scenarios_author.csv,
    │   events_author.csv, actions_benchmark_author.csv
    ├── incidents_silver_reference.csv     silver AIID labels
    └── full_pathway_chains_reference.csv  full source-grounded chains + excerpts/URLs
```

**Two tasks.** *Blind coding* (`blind_sheets/`): ≥2 annotators code each sheet
from scratch using only the text + `codebook.md`. *Chain rating*
(`chain_audit/`): annotators rate each step of the proposed cause-effect chains
plus pathway/bottleneck/repair (Yes/No/Unsure) and usefulness (1–5). The minimal
audit is **3 experts × 12 stratified rows**. Keep `author_reference/` away from
annotators until coding is complete. From the returns, compute per-field
inter-annotator κ and adjudicate disagreements into gold labels.

Regenerate the blind sheets with `python3 export_annotation.py`.

---

## Diagnostic simulator and extensions

The root-level scripts implement the diagnostic engine the workflow uses:

- **Closure model & stress test** — `scenarios.py`, `closure_forms.py`,
  `evaluation.py`: single-link perturbation sweep that reports the bottleneck;
  robust across multiplicative / min-link / additive-threshold aggregators.
- **Actor model & extensions** — `actor_network.py`, `actor_pathways.py`,
  `new_actors.py`, `pathway_extension.py`, `action_impact.py`: lever-based actor
  onboarding, counterfactual action impact, and new-pathway discovery (presented
  in the paper as *extensions*, validated only as controlled consistency checks).
- **Robustness** — `robustness.py`, `run_knockouts.py`, `factor_shuffle.py`,
  `ces_substitution.py`: knockout, substitutability, and factor-routing nulls.
- **Figures** — `draw_*.py`, `paper_fig_*.py` regenerate the `*.png` figures.

Each script writes a `*_results.json` next to it; design notes are in the
top-level `*.md` files (`SIMULATION_ONTOLOGY.md`, `SCENARIOS.md`, etc.).

---

## Provenance & integrity

- **No fabricated evidence.** Every dataset row carries a verbatim source
  excerpt and URL; rows without a source are rejected by `build_dataset.py`
  ("no excerpt = no row").
- **No fabricated human ratings.** The Layer-4 human numbers are pre-registered
  *targets*, marked red in the paper. Real human results require running the
  released kit.
- **Honest results.** The contested bottleneck label (~0.19) is reported
  consistently rather than hidden; perfect internal-consistency values are
  labeled as unit-test outcomes, not generalization.

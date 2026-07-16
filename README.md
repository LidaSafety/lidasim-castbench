# GPS — The Governance Pathway Simulator

**A source-grounded framework that models the AI-governance *lifecycle*: from
public concern and political incentives, through policy *adoption*, to
*implementation* failure.**

Most AI-governance measures never become policy, and those that do often fail in
implementation. GPS models both, in two backtested stages plus a pilot stage:

```
Public concern → political incentives → ADOPTION → IMPLEMENTATION → societal outcomes
   (Stage 1: will it pass?)              (Stage 2: Cast — will it work?)   (Stage 3, pilot)
```

The operative question becomes not *"which measure is technically best?"* but
**"which measure is both politically achievable *and* effective once
implemented?"** — the composite of Stages 1 and 2.

GPS is **not** a forecaster or policy oracle. It makes each stage's assumptions
inspectable, every dataset row tied to a verbatim source excerpt and URL. It
targets the **AAAI Special Track on AI for Social Impact**.

---

## The three stages

- **Stage 1 — Adoption.** Stakeholder role-agents (politicians reward
  re-election; the public rewards concrete concerns — jobs, scams, deepfakes;
  AI safety matters only through these) estimate whether a measure can pass.
- **Stage 2 — Implementation (Cast).** Each measure is an *auditable mechanism
  chain* — `governance gap → capability/hazard movement → failed control →
  endpoint → pathway → closure link → repair` — and Cast diagnoses which of
  seven failure pathways stays open and which closure link (coverage,
  verification, enforcement, timeliness, containment, resilience) is the
  bottleneck.
- **Stage 3 — Societal outcomes (pilot).** Measures are translated into the
  everyday outcomes voters weigh, closing the loop back to Stage 1. Dynamic
  cross-stage feedback is the roadmap, **not yet built**.

---

## Repository layout

| Path | What it is |
|------|-----------|
| `paper/main.tex`, `paper/main.pdf` | The paper (AAAI 2027 format). |
| `paper/revision_suggestion/Cast_AISI_AAAI2027_Rewrite.tex` | Authoring source; `main.tex` mirrors it. |
| `paper/aaai2027.{sty,bst,bib}` | Vendored AAAI template files so the paper builds. |
| `datasets/` | The source-grounded pathway-chain dataset + all stage scripts. |
| `*.py`, `*.md` (root) | Cast's closure model, stress-test engine, and design notes. |
| `cast_human_annotation_kit/` | Legacy human-annotation kit (optional; the current validation is fully automatic + a gold anchor, so this is not on the critical path). |

---

## The paper

AAAI 2027 style **hard-requires pdfTeX**, so build with `pdflatex` (not
tectonic/XeTeX):

```bash
cd paper
pdflatex main.tex && pdflatex main.tex && pdflatex main.tex   # 3 passes for refs
```

Body ends at 7 pages; references + appendices follow. Edit the rewrite source,
copy it over `main.tex`, rebuild.

---

## The dataset (`datasets/`)

A deliberately small, audit-focused pilot: **57 source-grounded items / 136
actor-role rows** over seven pathways (foreign free-riding, enforcement gap,
capability leakage, open-weight proliferation, governance lag, rivalry
acceleration, systemic dependency), spanning recent AI cases and historical
analogues (nuclear, cyber, financial, public-health, aviation, infrastructure).
Every row carries a verbatim excerpt + URL; `build_dataset.py` rejects any row
without one, and `verify_integrity.py` checks grounding, duplicate excerpts, and
train/test leakage.

| File | Contents |
|------|----------|
| `chains.jsonl` | the mechanism chains, with splits (random / temporal / domain-transfer) |
| `silver_benchmark.csv` | 26 AI Incident Database incidents with rule-derived *silver* pathway/bottleneck labels |
| `build_dataset.py`, `verify_integrity.py` | rebuild + integrity checks |

---

## Stage 1 — Adoption (feasibility)

Backtested against real 2023–25 AI-governance decisions with **web-verified
outcomes**, described *neutrally* (no outcome-telegraphing) so the agents reason
from incentives, not recall.

| Check | Script | Headline |
|-------|--------|----------|
| Hard neutral backtest | `datasets/feasibility_hardtest.py` | **0.82** (23/28); 1.0 clear, 0.74 hard; Brier 0.10 |
| Leakage-free robustness | `datasets/backtest_robustness.py` | synthetic **8/8**, counterfactual flips **5/5** |
| Shared-interest zone | `datasets/shared_interest.py` | high-salience+low-cost measures **3/3** adopted; expert-favored high-cost **4/5** failed |
| Regime sweep | `datasets/political_feasibility.py`, `datasets/feasibility_backtest.py` | adoption probability by world-state regime |

**Finding:** measures the *public* concretely cares about (deepfake, scam bans)
pass; measures important to *experts* but not the public do not.

---

## Stage 2 — Implementation (Cast)

Validated **without gold labels** through a stack of independent checks, plus a
small **gold anchor** from official government inquiries.

| Check | Script | Headline |
|-------|--------|----------|
| Internal consistency | `closure_forms.py` | bottleneck 0.94 / κ0.93; closure-form invariant 7/7 |
| Automated reproducibility | `annotation_agreement.py`, `datasets/evaluate_chains.py`, `datasets/llm_panel_frontier.py` | second-coder κ 0.08–0.65; zero-shot pathway 0.56; panel 0.86–1.00 |
| Pathway mapping | `datasets/pathway_accuracy.py`, `datasets/pathway_matcher.py` | contrastive few-shot top-1 **0.61** / top-2 0.83 (kNN 0.49) |
| Chain certification (SECC) | `datasets/secc.py`, `datasets/chain_validity.py` | 0/57 bare → **27/57** certified |
| Silver alignment | `datasets/silver_benchmark.py` | pathway top-2 **0.77**; bottleneck 0.19 (McNemar *p*=0.016) |
| Agentic simulation | `datasets/agentic_validation.py` | emergent vs coded bottleneck **4/7** |
| Gold anchor (official inquiries) | `datasets/gold_inquiry.py` | blind LLM **0.75** vs gold; our codebook 0.50 |
| Coverage / external grounding | `datasets/coverage_check.py` | 7/26 incidents map to a pathway (rest are product harms — the taxonomy does not force-fit) |

**Finding:** the pathway label reproduces substantially; the fine-grained
**bottleneck is the contested label** — a paired test separates the two
(*p*=0.016), and the gold anchor confirms it against authoritative inquiries
(which also reveal that our pilot coding *under-weights enforcement*).

---

## Composite and Stage 3

| Artifact | Script | What it produces |
|----------|--------|------------------|
| Composite (Stage 1 × Stage 2) | `datasets/lifecycle_composite.py` | the *achievable × effective* grid (E[value] = P(adopt) × impl. effectiveness) |
| Stage 3 pilot | `datasets/stage3_societal.py` | policy → societal-outcome vectors (jobs, scams, prices, innovation, privacy) |

The achievable-and-effective corner is dominated by low-cost, high-public-salience
measures (deepfake disclosure, scam-robocall bans); voluntary commitments are
*adopted-but-toothless*; a frontier-training license is *effective-but-unadoptable*.
The Stage-3 net-positive measures are exactly the high-adoption ones — the
societal outcomes are the public concerns that drive Stage 1.

### Reproduce the core numbers

```bash
# Deterministic (no API)
python3 closure_forms.py                        # Stage 2: internal consistency
python3 datasets/secc.py                         # Stage 2: SECC edge certification
python3 datasets/verify_integrity.py             # dataset grounding + leakage checks
python3 datasets/lifecycle_composite.py          # composite grid + enforcement tie-break check
# Needs ANTHROPIC_API_KEY
python3 datasets/silver_benchmark.py             # Stage 2: silver alignment
python3 datasets/gold_inquiry.py                 # Stage 2: gold anchor (official inquiries)
python3 datasets/feasibility_hardtest.py         # Stage 1: 28-case neutral backtest
python3 datasets/backtest_robustness.py          # Stage 1: synthetic + counterfactual checks
python3 datasets/stage3_societal.py              # Stage 3: societal-outcome pilot
```

Each script writes a `*_results.json` next to it.

---

## Provenance & integrity

- **No fabricated evidence.** Every dataset row carries a verbatim source
  excerpt and URL; rows without a source are rejected by `build_dataset.py`.
  Sources are upgraded to official channels where possible (e.g. DOJ, CISA, NTI
  for the capability-leakage chain).
- **No fabricated results.** Backtest outcomes are web-verified real decisions;
  the gold anchor comes from named official inquiry reports (House T&I, the Diet's
  Fukushima commission, the US–Canada blackout task force, FCIC, SEC–CFTC, WHO, …).
- **Honest reporting.** The contested bottleneck (~0.19 silver / 0.50 codebook-vs-gold)
  is reported plainly, not hidden; the neutral backtest (0.82) is the applicability
  number, not the higher score a cued version would give; Stage 3 and cross-stage
  feedback are labeled pilots/roadmap, not validated results.

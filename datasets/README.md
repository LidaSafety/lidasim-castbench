# Cast source-grounded chain-learning dataset

A pilot dataset that maps real, source-grounded governance measures, AI events, and
**30-year historical analogues** into causal governance-failure chains, for both human
audit and model evaluation. Regenerate with `python3 build_dataset.py`.

## Integrity rule (enforced in code)
Every row carries a **real source name + URL + verbatim excerpt** fetched from the web
(`WebFetch`, June 2026). `validate()` rejects any row without an excerpt/URL and any
out-of-vocabulary pathway/Cast label. **No excerpt = no row.** Nothing here is invented;
rows whose sources could not be fetched verbatim (e.g. RAND 403, dynamically-loaded
AIID lists) were dropped rather than reconstructed from memory.

## Extracted vs. author-coded
- **Extracted (verifiable against the source):** source_name, source_url, source_date,
  source_excerpt, summary, explicitly-named actors/action/control/outcome.
- **Author-coded (hypotheses for expert audit, NOT facts):** actor subsets (A1-A10),
  the four chain steps, mapped pathway + Cast variable, repairs, limits-of-analogy.
  Use `expert_audit_sample.csv` to validate these with domain experts.

## Files (5 chain-learning levels + JSONL)
| File | Level | Question it tests |
|---|---|---|
| `01_source_facts.csv` | facts | can a model extract what happened from the source? |
| `02_actor_roles.csv` | actors | map real actors to pathway-relevant roles (A1-A10)? |
| `03_pathway_chains.csv` | chain | decompose into gap -> movement -> failed control -> endpoint -> pathway? |
| `04_repairs_and_falsifiers.csv` | repair | distinguish the correct repair from a plausible wrong one? |
| `05_pathway_extension_cases.csv` | extension | know when an event does NOT fit existing pathways? |
| `chains.jsonl` | all | one compositional training example per item |
| `expert_audit_sample.csv` | audit | stratified sample (<=3/pathway) for expert review |

## Compositional chain labels
Each item is labelled at every step, so partial correctness is measurable (a model can
miss the final pathway yet identify the right failed control):
`governance_gap -> capability/hazard_movement -> control_that_failed -> endpoint -> pathway (+secondary) -> cast_variable`.

## Allowed labels
- **Pathways:** foreign_free_riding, enforcement_gap, capability_leakage,
  open_proliferation, governance_lag, rivalry_acceleration, systemic_dependency,
  candidate_new_pathway.
- **Cast variables:** coverage, verification, enforcement, timeliness, containment,
  leakage, rivalry, resilience.
- **Actor subsets:** A1 labs; A2 compute/cloud; A3 chips/supply-chain; A4 regulators;
  A5 evaluators/safety institutes; A6 model hubs; A7 open-source/open-weight;
  A8 foreign states/labs; A9 downstream deployers; A10 critical infra/affected public.

## Splits (do not random-split for generalization claims)
- `split_random` 70/15/15, hashed by item id.
- `split_temporal` train<=2019, dev 2020-2023, test 2024-2026 -- tests whether older
  governance-failure mechanisms predict recent AI pathway mappings.
- `split_domain_transfer` train = non-AI historical analogues, dev = AI policy,
  test = recent AI events/releases/incidents/capability -- tests whether chain reasoning
  learned from non-AI governance failures transfers to AI. (Strongest claim.)

## Evaluation tasks
T1 fact extraction; T2 actor mapping; T3 chain construction; T4 pathway+Cast
classification; T5 repair diagnosis. (See the paper's evaluation section.)

## Contents
57 items / 136 actor rows across 14 domains; all 8 pathway labels present (6-10 each).
- **Governance measures (15):** Anderljung 2023, Shevlane 2023, Sastry 2024, EU AI Act,
  EO 14110 (rescission), NIST RMF, Bletchley Declaration.
- **Recent AI events (12):** Llama 2 open release (Meta) + Llama weight leak, DeepSeek,
  Stable Diffusion, Mistral/Mixtral, BLOOM, GPT-2 staged release, Epoch compute trend,
  AI arms race, AI Agent Index, AIID incidents 1557/1558, Ding AI trade-secret theft.
- **Historical analogues (30):** cyber (Salt Typhoon, SharePoint, UK MoD, Australia,
  Poland grid, Singapore, Stuxnet, WannaCry, Snowden, Operation Aurora, SolarWinds);
  financial (2008 crisis, 2010 flash crash, Knight Capital); export/arbitrage (A.Q.
  Khan, Huawei, flag of convenience); rivalry (INF, nuclear arms race, naval race, Space
  Race, Cuban Missile Crisis, Kyoto); infrastructure/disaster (Fukushima, Chernobyl,
  2003 blackout, Colonial Pipeline, 2021 Texas grid); aviation (Boeing 737 MAX);
  public health (Ebola).

## Honest limits (extensible pilot)
- Per-domain depth is uneven (cyber/AI-policy are deepest; public-health, nuclear,
  aviation have 1-2 rows). The pipeline is built to grow: append fetched items to
  `ITEMS` in `build_dataset.py` and re-run.
- Source quality is mixed and recorded per row in `source_url`. Many rows use primary
  or institutional sources (arXiv governance papers; CSIS; NIST; Epoch AI; the AI
  Incident Database; Meta's Llama 2 announcement; the WHO Ebola Interim Assessment Panel
  report; US/EU policy). Several historical analogues and the EU AI Act still use
  encyclopedic summaries as a fallback; replace with primary text where stronger
  grounding is needed.
- Author-coded labels are unvalidated until the expert audit (`expert_audit_sample.csv`).
- `candidate_new_pathway` is deliberately rare (1 item) to avoid over-inventing pathways.

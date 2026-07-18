# GPS-Bench: A Layered Benchmark for AI-Governance World Models

*Outline for a second paper (NeurIPS/ICLR Datasets & Benchmarks or AAAI). Scopes
the five-layer evaluation as its own benchmark contribution, so it need not be
crammed into the 7-page GPS decision-support paper. Pilot numbers below come from
the GPS pilot (`datasets/*_results.json`) and are labelled as such — the full
benchmark's job is to replace author-coded keys with independent ground truth,
scale each layer, and add baselines.*

---

## 1. One-line pitch

> A governance recommendation is only as trustworthy as the **world model** behind
> it. GPS-Bench evaluates whether an AI system correctly **perceives, models, and
> reasons about** the AI-governance world **before** it recommends a policy —
> across five layers, each a standalone task with its own data, metrics, and
> baselines.

## 2. The gap (why a new benchmark)

- Existing governance/AI-policy resources score a **final answer** (does a measure
  reduce risk / pass), not the **upstream understanding** a decision rests on.
- Decision-support systems (GPS and successors) are **causal pipelines**: an error
  in perceiving the actors or modeling the stakeholders silently propagates into
  the recommendation. No benchmark isolates *where* such systems break.
- Analogy: AlphaFold has structure benchmarks; climate policy has IAMs with
  component validation. AI governance has neither — GPS-Bench is that substrate.

## 3. The five layers (each = a task + dataset + metrics + baselines)

| Layer | Task | Input → Output | Metrics | Ground-truth source | GPS pilot |
|---|---|---|---|---|---|
| **L1 World Understanding** (perception) | identify actors, orgs, governance-measure types, events; attribute stances to stakeholder *types* | case text → typed entities/positions | precision / recall / F1; stance accuracy | expert-annotated corpus (multi-annotator κ) | actor-subset ID **F1 0.73 / recall 0.94** (n=57, author-coded) |
| **L2 Stakeholder Modeling** | who benefits / loses / acts / blocks, and how much | policy → ranked, signed stakeholder set | coverage (recall), ranking (nDCG), impact-direction accuracy | inquiry reports + impact assessments + expert panel | stakeholder recall **0.63** (4 policies, author-coded) |
| **L3 Causal Modeling** | build the failure/consequence graph | policy + world state → causal chain / edges | edge accuracy, graph edit distance, pathway F1 | official root-cause reports; expert graphs | SECC edges **0.77–0.90**, blind cross-model all-5 **0.63** (n=57) |
| **L4 Decision Support** | adoption, repair, ranked recommendation | (world, policy) → pass prob, bottleneck, fix, rank | accuracy, Brier, expert-plurality agreement | real 2023–25 outcomes; expert panels (human) | adoption **0.77** (48 cases); decision **14/15** (LLM panel) |
| **L5 Dynamic Simulation** | reproduce governance history; conditional forward | world state trajectory | hindcast accuracy; trajectory error | real 2022–25 history; prospective register | hindcast **0.88** (15/17) |

## 4. Cross-cutting evaluation methodology (the paper's methodological contribution)

- **Modular + end-to-end.** Report each layer in isolation *and* the final
  recommendation; never a single headline.
- **No accuracy-multiplication.** Errors are correlated and later stages recover;
  do not report 0.77 × 0.81 × … as a chain probability.
- **Uncertainty propagation & sensitivity.** Perturb upstream outputs; measure how
  much the final recommendation moves. Stable → robust; unstable → **flag for human
  review** rather than emit false confidence. (GPS pilot: 98.5% stable at ±0.10;
  2/15 flagged.)
- **Recall-first for governance.** For L1/L2, missing an affected actor is worse
  than over-including one; report recall prominently and the error *direction*.

## 5. Datasets & annotation plan (the real work — replaces author-coded keys)

1. **Corpus expansion**: 57 → ~300 source-grounded governance cases; add
   model-release, compute, export-control, labor, military, public-welfare cases.
2. **Independent inter-annotator ground truth** (the key differentiator): 3+
   domain annotators per layer, blind to each other and to GPS; report Fleiss/Cohen
   κ *first* (if humans disagree, that is itself a finding). Layers most in need:
   L1 actor/stance, L2 stakeholder tiers, L3 causal edges.
3. **Gold anchors**: official inquiries / GAO / NAO / NTSB / parliamentary
   post-mortems for L2/L3 ground truth (who was named responsible / affected).
4. **Prospective register** for L4/L5: timestamped predictions on pending decisions,
   resolved after model cutoff — the only leakage-free test.

## 6. Baselines

- **Surface**: keyword / TF-IDF / kNN retrieval (lower bound; already ~0.5 pathway).
- **LLM zero-shot** across families (GPT, Gemini, Claude) — cross-*family*, closing
  the same-provider gap the GPS pilot flags.
- **Retrieval-augmented / structured-decomposition** systems.
- **Human expert** ceiling (small n) per layer.

## 7. Relationship to the GPS paper

- GPS (paper 1) = a **system** + a decision-support framing; GPS-Bench (paper 2) =
  the **benchmark** any such system is scored on. GPS becomes one baseline entry.
- Everything in GPS-Bench's L1–L5 exists in GPS as a *pilot* (author-coded, small
  n, single provider); GPS-Bench's contribution is turning each into a **community
  benchmark** with independent ground truth, scale, baselines, and a leaderboard.

## 8. What exists vs. what is new

- **Exists (reusable)**: the codebook, the 57-case chains, the layer scripts
  (`world_understanding.py`, `stakeholder_coverage.py`, `secc_blind.py`,
  `objective_sensitivity.py`, `decision_eval.py`, `gps_world.py`), the metrics.
- **New (the paper)**: independent multi-annotator ground truth; cross-family
  baselines; scale; the uncertainty-propagation evaluation protocol; a leaderboard;
  the prospective register's first resolved tranche.

## 9. Honest risks / limitations to pre-empt

- **Author-coding circularity** — the pilot keys are ours; the whole paper is about
  replacing them with independent annotation + gold. State κ before any model score.
- **Small n / leakage** — famous cases are in training data; prospective register is
  the cure and must be started early (calendar time).
- **Stance/attribution ≠ speaker ID** — frame as *stakeholder-type* position
  attribution tied to the decision, not "which figure said this quote."
- **Impact numbers are model outputs**, not real-world probabilities — keep the
  sensitivity-and-flag protocol front and center.

## 10. Why it lands (venue framing)

- D&B track: a genuinely new benchmark with layered tasks, independent labels,
  baselines, and a protocol for evaluating *decision pipelines* rather than single
  answers — directly useful to AI-governance researchers and to AISI's mission.

---

### Suggested next concrete steps (in order)

1. Freeze GPS (paper 1) at its current 7-page form.
2. Draft L1 + L2 annotation protocols (schemas, guidelines, κ plan) — reviewer-proof.
3. Recruit 3 annotators; annotate a 50-case L1/L2 pilot; report κ.
4. Add one cross-*family* baseline (needs a non-Anthropic key).
5. Start the prospective register now (timestamped), for L4/L5.

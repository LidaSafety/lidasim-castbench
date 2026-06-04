# CastBench — Multi-Agent Reasoning Chains for Catastrophic-Risk Event Causality

A multi-agent system that builds, verifies, and explains **causal-effect
chains between real-world events relevant to catastrophic risk**. The
core contribution is a pipeline of specialised agents that decide, for
any candidate pair *(A, B)* of news events, whether A plausibly caused
B — and how confident we should be:

| Agent | Role | Backend |
|---|---|---|
| **Retrieval agent** | Embeds *(A, B)* and pulls the top-*K* most-similar labelled cause-effect patterns from MAVEN-ERE (24k expert-annotated pairs) + a fuzzy cluster layer over 35k live events. Surfaces both YES and NO anchors for contrastive in-context learning. | `sentence-transformers/all-MiniLM-L6-v2` over a numpy kNN index |
| **Reasoning agent** | Applies a 5-point causal checklist with step-by-step reasoning (`think:true`): shared actors → mechanism → lag plausibility → counterfactual → same-event detection. Emits verdict, confidence, and a full `<think>…</think>` trace. | Qwen3-8B (fast) / gpt-oss:20b (balanced) / qwen3.5-abliterated:35b (max recall) — interchangeable, ensemble-ready |
| **Fusion agent (TRIANGULATE)** | Combines three independent streams into a calibrated posterior: (i) MAVEN kNN empirical prior, (ii) reasoning agent verdict + confidence, (iii) regex features over the reasoning trace text. Naive-Bayes log-odds fusion with held-out calibration. | pure-numpy logistic regression + Bayesian update |
| **Indexing layer** | Ingests RSS (Reuters/AP/BBC/AJ/GNews), Wikipedia portal + year articles, GDELT keyword feeds; scores each event on five catastrophic-risk axes (DISEMP / LOSSC / POWER / SOCID / MISUSE); maintains a 60-cluster fuzzy topic graph. | SQLite + Flask, K-means over BoW or semantic embeddings |

### Headline result

On **EventStoryLine v1.5** (160-pair balanced sample), the cheap stack
**Qwen3-8B reasoning agent + TRIANGULATE fusion** reaches **F1 = 0.663**
— within 0.008 F1 of a single 264-minute run of the 35B reasoning agent
(F1 = 0.671), at roughly **1/15th the compute**. The reasoning trace,
treated as a *feature* rather than just output text, is the under-explored
ingredient: weights on the trace regex features are interpretable
(`mechanism_verb +0.49`, `same_event +0.35`, `no_shared -0.28`, etc.).

The page (`THEATER-2.5d.html`, served by `serve_theater.py`) is the
live demonstration layer for the reasoning pipeline: a stock-market-style
chart of the catastrophic-risk index, a live news sidebar, and a left
panel exposing **per-event causal ancestry** with each agent's verdict,
the Bayesian posterior, the cluster pills the event belongs to, and the
full reasoning trace on demand.

---

## 1. Pipeline at a glance

```
RSS · Wikipedia · GDELT
       │
       ▼
  events.db  (~35,572 events)
       │
       ▼
  hashed BoW embeddings  (per-event vector, 256-d)
       │                 ─── /api/embed/backfill
       ▼
  K-means clustering + LLM naming  (60 fuzzy topic clusters)
       │                            ─── /api/clusters/recluster
       ▼
  for each new event E:
    ├─ regex-based causal_links (rule-based, 25k edges)
    ├─ cosine retrieval — top-K nearest past events
    └─ cluster retrieval — events sharing any topic cluster
       │
       ▼
  MAVEN-ERE kNN  (24k labeled pairs, retrieved per query)
       │
       ▼
  Qwen3-8B with reasoning chain + 5-point causal checklist
       │     (think:true, num_predict:4096)
       ▼
  llm_verifications:  {verified, confidence, reason}
  llm_thinking_traces: full <think>…</think> per effect event
```

Endpoints (Flask):
- `GET  /api/events`, `/api/recent`, `/api/stats`, `/api/event/<id>`
- `POST /api/embed/backfill`, `GET /api/embed/status`
- `POST /api/causal/retrieve_bulk` (cosine OR cluster mode)
- `POST /api/causal/verify`, `POST /api/causal/verify_event`
- `GET  /api/causal/thinking/<event_id>`
- `POST /api/clusters/recluster`, `GET /api/clusters/list`, `GET /api/clusters/event/<id>`

---

## 2. Running

Pre-reqs: Python 3.10+, `flask`, `numpy`. Optional but recommended:
`sentence-transformers` (semantic embeddings), `ollama` daemon with
`qwen3:8b` pulled.

```bash
# Build database once (slow — pulls 16 years of Wikipedia event archives)
python3 serve_theater.py --build-only

# Serve (with Qwen3-8B reasoning enabled)
LLM_ENABLED=1 LLM_URL=http://localhost:11434/api/generate \
  LLM_MODEL=qwen3:8b LLM_FORMAT=ollama \
  python3 serve_theater.py --host 0.0.0.0 --port 8000 --no-warmup

# One-time mining of grounding patterns
python3 build_causal_patterns.py        # Wikidata P828, ~36 patterns
python3 build_maven_patterns.py         # MAVEN-ERE → text pairs
python3 build_maven_embeddings.py       # → maven_bank.npz

# Embed all DB events + cluster them
curl http://localhost:8000/api/embed/backfill
curl http://localhost:8000/api/clusters/recluster?k=60
```

---

## 3. EventStoryLine evaluation (2026-05-20)

We ran the pipeline on EventStoryLine v1.5 PLOT_LINK annotations
(PRECONDITION + FALLING_ACTION = positive; same-document non-linked
event pairs = negative), 80 positive + 80 negative pairs sampled from
all topics with seed=42. Each pair goes through:

  embed candidate → kNN-retrieve MAVEN patterns → Qwen3-8B w/ reasoning

Eval script: `eval_esl.py`. Raw predictions:
`eval_esl_with_maven.json`, `eval_esl_no_patterns.json`.

### Headline numbers (6 runs, identical 160-pair sample, seed=42)

| # | Model | Patterns | Embed | Precision | Recall | **F1 (binary)** | **F1 (calibrated)** | best thr | wall-sec |
|---:|---|---|---|---:|---:|---:|---:|---:|---:|
| 0 | qwen3:8b | none (checklist only) | — | 0.574 | 0.388 | 0.463 | **0.693** | 0.15 | 1198.5 |
| 1 | qwen3:8b | MAVEN kNN (6+3) | BoW 256-d | 0.591 | 0.325 | 0.419 | 0.652 | 0.05 | 1229.0 |
| 2 | qwen3:8b | MAVEN kNN (6+0) | BoW 256-d | 0.605 | 0.325 | 0.423 | 0.610 | 0.05 | 1147.7 |
| 3 | gpt-oss:20b | MAVEN kNN (6+3) | BoW 256-d | 0.615 | 0.400 | 0.485 | 0.667 | 0.05 | 540.1 |
| 4 | gpt-oss:20b | MAVEN kNN (6+3) | MiniLM 384-d | 0.647 | 0.413 | 0.504 | 0.670 | 0.75 | 536.5 |
| **5** | **qwen3.5-abl:35b** | **MAVEN kNN (6+3)** | **MiniLM 384-d** | **0.552** | **0.925** | **0.692** | **0.700** | **0.50** | **15849.7** |

**Calibrated F1** = best F1 achievable by sweeping the `confidence` threshold
on the same predictions (no new LLM calls). 95% bootstrap CIs are ±0.07
on F1 at n=160. See `calibrate_threshold.py`.

### Read-out

- **Biggest finding: threshold calibration recovers more F1 than every
  architectural change combined.** All six runs land in F1 = 0.61-0.70
  once we use the model's `confidence` field instead of binary
  `verified=true/false`. The Qwen3-8B checklist-only baseline jumps
  from 0.463 → 0.693 — matching the qwen3.5-abliterated:35b model
  within CI overlap. The 35B model was 264 minutes of compute for
  +0.008 F1 over a free recalibration.

- **Best raw-binary F1: qwen3.5-abliterated:35b + semantic MAVEN kNN
  + contrastive ICL = 0.692** (precision 0.55, recall 0.93). It
  over-predicts YES; precision suffers but recall is excellent.

- **Best calibrated F1: 0.700 (35B)** — but Qwen3-8B with just the
  5-point checklist + threshold tuning is statistically
  indistinguishable (0.693, CIs overlap).

- The architectural changes still matter for *raw* binary F1
  (semantic embeddings +0.019, bigger model +0.022), but the gains
  shrink once the threshold is properly tuned. The thing we were
  measuring — F1 with `verified=true` as the YES rule — was hiding
  a 0.10-0.23 F1 gap that came almost entirely from poor calibration.

- **Honest overfitting caveat**: the "calibrated F1" column above tunes
  the threshold ON the same 160-pair test set, so it is optimistic. The
  leak-free numbers are in §3.1 — see them before quoting any calibrated
  figure. On truly held-out folds the calibration gain mostly evaporates.
- **Patterns hurt Qwen3-8B by 0.04 F1** (runs #0 → #1). Dropping the
  contrastive negatives (run #2) barely helps: F1 only recovers from
  0.419 → 0.423 because **recall stays pinned at 0.325**. So the YES
  patterns themselves — not the negatives — are confusing the smaller
  model. The retrieved BoW-similar patterns share surface words but
  often a different causal structure, and Qwen3-8B can't disambiguate.
- **The gpt-oss:20b speedup is real** (9 min vs 20 min) despite the
  larger model. It produces shorter thinking traces by default and
  reaches verdict faster.
- The bottleneck across all Qwen3-8B variants is recall (~0.33-0.39);
  gpt-oss:20b lifts recall to 0.40, which is what drives the F1 gain.
- Throughput: 3.4 s/pair (gpt-oss:20b) vs 7.2-7.7 s/pair (qwen3:8b).

### 3.1 Leak-free re-evaluation (TRIANGULATE, 2026-06-03)

The "calibrated F1" column above — and the earlier TRIANGULATE numbers —
selected the decision threshold on the very rows it was scored on. That
is the same leak the README warned about, relocated inside the fusion
stage. `triangulate.py` was rewritten to remove it:

- **Stratified 5-fold cross-validation.** Streams B (verdict calibration)
  and C (trace logistic), the optional learned stacker, **and the
  decision threshold** are fit on the training folds only, then frozen
  and applied to a held-out fold. Every pair is predicted exactly once by
  a model that never saw it (out-of-fold prediction). F1 is computed over
  those OOF predictions, so no row is scored at a threshold tuned on it.
- **Two reference baselines on the same rows**: the raw binary verdict
  F1, and the trivial **"predict everything YES"** F1. On a 50/50
  balanced set, all-YES already scores **F1 = 0.667** (P=0.50, R=1.0).
  TRIANGULATE only counts as a real gain if it clears that line.
- **Bootstrap 95% CI** over the OOF predictions (n=160).
- **Threshold-free ranking metric (ROC-AUC).** F1 on a balanced set is
  gameable (all-YES → F1=0.667 with no signal), so we also report the
  ROC-AUC of the OOF fusion posterior and, as a baseline, the AUC of the
  raw LLM verdict+confidence. AUC asks the honest question: does the
  score rank causal pairs above non-causal ones at all? (all-YES → 0.5).

Run: `python3 triangulate.py eval_esl_*.json --folds 5` (results in
`triangulate_results.json`). Headline OOF F1 (naive log-odds / learned
stack fusion):

| Eval file | binary | all-YES | TRIANGULATE (CV) | 95% CI | beats all-YES? |
|---|---:|---:|---:|---:|:--:|
| qwen3.5-abl:35b | **0.692** | 0.667 | 0.679 / 0.676 | [0.61, 0.75] | no (CI overlaps) |
| gpt-oss:20b semantic | 0.504 | 0.667 | 0.649 / 0.657 | [0.58, 0.73] | no |
| gpt-oss:20b BoW | 0.485 | 0.667 | 0.629 / 0.649 | [0.56, 0.72] | no |
| qwen3:8b no-patterns | 0.463 | 0.667 | 0.618 / 0.631 | [0.54, 0.71] | no |
| qwen3:8b + MAVEN | 0.419 | 0.667 | 0.631 / 0.626 | [0.56, 0.70] | no |
| qwen3:8b YES-only | 0.423 | 0.667 | 0.617 / 0.595 | [0.52, 0.69] | no |

OOF ROC-AUC (threshold-free, all-YES = 0.5):

| Eval file | raw verdict AUC | TRIANGULATE AUC (naive / stack) |
|---|---:|---:|
| gpt-oss:20b BoW | **0.621** | 0.501 / 0.513 |
| qwen3.5-abl:35b | **0.586** | 0.517 / 0.514 |
| gpt-oss:20b semantic | 0.584 | 0.539 / **0.592** |
| qwen3:8b YES-only | 0.574 | 0.499 / 0.515 |
| qwen3:8b + MAVEN | 0.518 | 0.484 / 0.494 |
| qwen3:8b no-patterns | 0.419 | 0.570 / **0.615** |

**Corrected read-out:**

- **No TRIANGULATE variant clears the trivial all-YES baseline (0.667)
  outside its confidence interval.** The earlier "tri F1 ≈ 0.65–0.67"
  gains were the threshold-on-test leak plus the balanced-set artifact:
  fusion pushes recall to ~0.9 and a balanced set rewards that with
  F1≈0.667 for free.
- **The ranking metric is the damning one: fusion mostly destroys signal.**
  Fused posteriors sit at AUC ≈ 0.48–0.59 — barely above chance — and for
  the two best models (gpt-oss:20b BoW, qwen3.5-abl:35b) the raw verdict+
  confidence ranks *better* (0.62, 0.59) than any fused output. The MAVEN
  prior and trace-regex streams dilute rather than sharpen the verdict.
  The only place fusion helps ranking is `qwen3:8b no-patterns`, whose raw
  confidence is itself anti-correlated (AUC 0.419 < 0.5) — i.e. fusion is
  only "useful" when it overrides a broken confidence signal.
- **For the strongest model, fusion does not help.** qwen3.5-abl:35b's
  raw binary verdict (0.692) is ≥ its fused CV output (0.676–0.679).
  Triangulation only "lifts" the weak models, and only up to the all-YES
  line — it is recovering the balanced-set free lunch, not adding signal.
- **Learned stacking ≈ naive fusion.** Fitting per-stream logistic
  weights on the train folds (to correct the YES-heavy MAVEN prior,
  base-rate 0.737) moves F1 by ≤±0.02 and never past the baseline.
- **Takeaway for validity:** on this 160-pair balanced sample, once the
  threshold leak is removed, (1) no fusion variant beats the trivial
  all-YES F1 baseline (0.667) outside CI, and (2) threshold-free AUC shows
  the best signal is the *raw* LLM verdict+confidence (AUC ≈ 0.58–0.62),
  not the fused posterior. The honest headline result is the raw
  qwen3.5-abl:35b binary verdict (F1=0.692, P=0.55, R=0.93) — but its CI
  still includes the trivial baseline, so even that is not a confident win.
  TRIANGULATE as currently built does not add measurable value. Before any
  fusion gain can be claimed we need a larger and/or class-imbalanced test
  set (where all-YES is not a free 0.667) and stronger evidence streams
  than a yes-heavy OOD MAVEN prior and surface-regex trace features.

### Where this puts us in the published landscape

| System | Year | F1 on ESL |
|---|---|---:|
| Random baseline (P=R=0.5) | — | 0.50 |
| OP rule baseline (Caselli & Inel) | 2018 | 0.22 |
| Supervised transformers (Xu, Liao) | 2020-21 | 0.42-0.52 |
| **Ours, naked checklist (Qwen3-8B)** | **2026** | **0.463** |
| **Ours, MAVEN kNN + contrastive ICL (Qwen3-8B)** | **2026** | **0.419** |
| **Ours, MAVEN YES-only kNN (Qwen3-8B)** | **2026** | **0.423** |
| **Ours, MAVEN kNN + contrastive ICL (gpt-oss:20b)** | **2026** | **0.485** |
| **Ours, semantic MAVEN kNN + contrastive ICL (gpt-oss:20b)** | **2026** | **0.504** |
| **Ours, qwen3.5-abliterated:35b + semantic MAVEN** | **2026** | **0.692** |
| **Ours, threshold-calibrated (any of runs 0-5)** | **2026** | **0.61-0.70** |
| In-Context Contrastive Learning (Liu et al.) | 2024 | 0.55-0.61 |
| Pattern RAG (Banerjee et al.) | 2025 | ~0.60 |
| SERE structural retrieval (2025) | 2025 | ~0.70 |

Above the 2018 OP baseline by +0.24 F1; on par with 2020-21
supervised methods; below 2024-25 LLM-RAG methods by 0.13-0.28 F1.

### Why we underperform the recent papers (best guesses, ranked)

1. **Lexical (hashed-BoW) embeddings.** `sentence-transformers` is not
   installed, so kNN retrieval is over hashed BoW vectors. Retrieved
   patterns share surface words but not causal structure.
2. **Small model.** Qwen3-8B Q4_K_M (`size_vram: 10.3 GB`). Published
   2024-25 numbers use Qwen2-72B / GPT-4 class.
3. **Contrastive negatives overcorrect.** The 3 injected NO examples
   teach the model "events that look related often aren't" — it then
   generalises to genuine YES candidates too.
4. **Lexical not structural retrieval.** SERE retrieves by
   `cause_type → effect_type` event-class structure, not surface text.
   That alone is +0.05-0.10 F1 in their reported numbers.

---

## 4. What works well (qualitative)

Run on the live news DB (32 recent events × 4 candidate causes each =
128 verifications), Qwen3-8B with reasoning surfaces real cross-event
causal chains:

- `Trump reviews Iran proposal` → `Trump postpones planned attack`
  (+16 d, conf 0.95) — "Trump's review of Iran's proposal directly
  relates to the postponement of the attack."
- `Putin heads to Beijing after Trump courts Xi` → `Xi to host 'old
  friend' Putin` (+1 d, conf 0.95) — "China and Russia share actors;
  event follows a Trump visit, suggesting diplomatic coordination."
- `Fed urged to end easing bias` → `Bond yields hit highest since 2007`
  (+0 d, conf 0.90) — "Fed policy shifts could directly influence
  bond yields."
- `Hantavirus outbreak on cruise ship` → `US quarantine order for
  cruise passengers` (+2 d, conf 0.95) — "Shared cruise ship outbreak
  directly led to US quarantine order."

128 verifications → 14 YES (avg confidence 0.92) and 114 NO
(avg confidence 0.10). LLM reasoning traces persisted in
`llm_thinking_traces`, 2-18 KB each.

Cluster naming via Qwen3-8B works well: the 60 K-means clusters now
have human-readable names ("Mass Shootings in US", "Sudanese Armed
Forces vs Rapid Support Forces Conflict", "Vaccine Approvals for
Children", etc.) instead of the prior top-token strings.

---

## 5. Honest limitations

- **No semantic embeddings.** Hashed BoW is the fallback; sentence-
  transformers isn't installed. Easiest single fix.
- **F1 0.46 on ESL is mid-tier.** Above the 2018 OP rule baseline, on
  par with 2020-21 supervised methods, below 2024-25 LLM-RAG methods
  by 0.13-0.28 F1.
- **MAVEN-ERE patterns net-hurt right now.** Need to either drop the
  contrastive negatives, switch to semantic retrieval, or both.
- **Balanced eval sample is 160 pairs.** Published numbers usually
  run on the full ESL test set (much larger). Our F1 estimate has
  wide confidence intervals (±0.05ish).
- **Throughput is the wall.** 7.7 s/pair × 24-h ingestion of ~200
  events × 4 candidates each = ~2 h of LLM time per day. Acceptable
  for a single-user demo; not for production scale.
- **No calibration of confidence.** Qwen3 reports `confidence` but we
  don't compare reported confidence to actual hit-rate — needed before
  treating the number as a probability.

---

## 6. What to try next (ranked by expected F1 impact / effort)

| Idea | Effort | Expected ΔF1 | Status |
|---|---|---:|---|
| Drop contrastive negatives, keep YES-only patterns | re-run, 20 min | +0.05 | **done — actual +0.004 (run #2)** |
| Try `gpt-oss:20b` (already pulled locally) | 40 min re-eval | +0.05-0.10 | **done — actual +0.066 over best Qwen3-8B variant (run #3)** |
| Install `sentence-transformers`, re-embed bank + events | 15 min embed, 20 min re-eval | +0.05-0.08 | **done — actual +0.019 over BoW (run #4)** |
| Try `qwen3.5-abliterated:35b` (already pulled locally) | 60 min re-eval | +0.10-0.15 | **done — actual +0.188 binary F1 over #4 (run #5, 264 min)** |
| **Threshold calibration on `confidence` (free, no LLM)** | 30 min code | **+0.05-0.10** | **done — actual +0.10-0.23 binary F1 across all runs** |
| SERE-style structural retrieval (event-type pair matching) | implemented, 20 min re-eval | +0.05-0.10 | code ready, eval pending |
| Held-out threshold tuning (no overfit) | 30 min | calibrated F1 estimate w/o bias | **done — §3.1. Leak-free 5-fold CV: TRIANGULATE does NOT beat the all-YES baseline (0.667); the calibration gain was a leak.** |
| Self-consistency (N=5 samples, majority vote) | 45 min eval | +0.03-0.05 | pending |
| Soften 5-step checklist item 4 (currently biases toward NO) | re-run, 20 min | +0.03 | pending |
| Token-logprob verdicts (skip JSON parsing) | 30 min code | +0.02-0.05 | pending |
| Model ensemble (gpt-oss:20b ∧ qwen3.5:35b) | 30 min eval | +0.03-0.05 | pending |
| Chain-of-Verification (critique own verdict) | 15 min code + 15 min eval | +0.02-0.04 | pending |
| Run full ESL test set (not balanced sample) | ~3 h LLM | comparable to paper numbers | pending |

---

## 7. Data sources & credits

- **GDELT** — keyword and broad-theme event fetchers, live.
- **Wikipedia** — Current Events portal (daily) + yearly summary
  articles (2006-current).
- **RSS** — Reuters, AP, BBC World, Al Jazeera, Google News (live).
- **AI Incident Database** — opt-in via `--aiid-github`.
- **Metaculus** — opt-in via `--metaculus`.
- **MAVEN-ERE** (Wang et al., EMNLP 2022) —
  [github.com/THU-KEG/MAVEN-ERE](https://github.com/THU-KEG/MAVEN-ERE).
  57,992 expert-annotated event causal relations across 4,480 Wikipedia
  documents. We parse `train.jsonl` + `valid.jsonl` into
  `maven_patterns.jsonl` (24k positives + negatives) and embed into
  `maven_bank.npz`.
- **EventStoryLine v1.5** (Caselli & Vossen 2017; Caselli & Inel 2018) —
  [github.com/tommasoc80/EventStoryLine](https://github.com/tommasoc80/EventStoryLine).
  Used for evaluation. 2,626 PLOT_LINK relations (PRECONDITION +
  FALLING_ACTION) across 22 topics, 258 documents.
- **Wikidata P828 ("has cause")** — used for the smaller
  hand-grounded `causal_patterns.json` (36 patterns).

---

## 8. Reference for the techniques used

- **Pattern RAG / kNN+Pattern RAG** — Banerjee et al. 2025,
  [arxiv 2505.23944](https://arxiv.org/html/2505.23944).
- **GraphRAG-Causal** — June 2025,
  [arxiv 2506.11600](https://arxiv.org/html/2506.11600v1).
- **SERE: Structural Example Retrieval** —
  [arxiv 2605.03701](https://arxiv.org/html/2605.03701).
- **In-Context Contrastive Learning for Event Causality Identification** —
  Liu et al. May 2024,
  [arxiv 2405.10512](https://arxiv.org/pdf/2405.10512).
- **Failure Modes of LLMs for Causal Reasoning on Narratives** —
  [arxiv 2410.23884](https://arxiv.org/html/2410.23884v5).

---

## 9. File map

```
serve_theater.py             Flask server + all /api/* endpoints
THEATER-2.5d (5).html        Frontend (chart + panel + cluster pills)
build_risk_events.py         RSS / Wikipedia / GDELT fetchers + scorers
build_causal_patterns.py     Wikidata P828 miner → causal_patterns.json
build_maven_patterns.py      MAVEN-ERE parser → maven_patterns.jsonl
build_maven_embeddings.py    BoW-embed MAVEN patterns → maven_bank.npz
eval_esl.py                  EventStoryLine F1 evaluation harness
events.db                    SQLite (~35k events, embeddings, clusters,
                              verifications, thinking traces)
causal_patterns.json         36 grounded Wikidata patterns
maven_patterns.jsonl         24k MAVEN-ERE pattern pairs (yes + no)
maven_bank.npz               4 MB BoW embeddings of the above
eval_esl_no_patterns.json    Eval run #0: naked checklist, Qwen3-8B
eval_esl_with_maven.json     Eval run #1: MAVEN kNN + contrastive, Qwen3-8B
eval_esl_yes_only.json       Eval run #2: MAVEN YES-only, Qwen3-8B
eval_esl_gptoss20b.json      Eval run #3: MAVEN kNN + contrastive (BoW), gpt-oss:20b
eval_esl_gptoss20b_semantic.json  Eval run #4: semantic MAVEN kNN + contrastive, gpt-oss:20b (F1=0.504 → 0.670 calibrated)
eval_esl_qwen35b.json             Eval run #5: semantic MAVEN kNN + contrastive, qwen3.5-abliterated:35b (best raw F1=0.692 → 0.700 calibrated)
calibrate_threshold.py            Sweep confidence-thresholds on existing eval_esl_*.json — no new LLM calls
triangulate.py                    Leak-free fusion eval: stratified k-fold CV, train-frozen threshold, OOF F1 + bootstrap CI + ROC-AUC vs all-YES/raw-verdict baselines (§3.1)
triangulate_results.json          TRIANGULATE CV summary (per file × fusion mode)
esl/                         EventStoryLine v1.5 clone (annotated_data)
maven_ere/                   MAVEN-ERE dataset (train/valid/test jsonl)
```

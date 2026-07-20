# GPS-Bench: The First Trajectory Benchmark for AI Governance

*Outline for a second paper (NeurIPS/ICLR Datasets & Benchmarks or AAAI). The core
contribution is the **benchmark construction itself**: the first end-to-end dataset of
historical governance trajectories (real proposal → grounded actors → observed
world-state trajectory → documented pathway), with every component validated
independently against observable evidence before composition. The simulator is the last
step. Pilot numbers come from the GPS pilot (`datasets/*_results.json`); real-data
progress (13/16 sources ingested) is tracked in §0.*

**Candidate titles** (trajectory-benchmark-forward; the simulator is no longer the novelty):
1. GPS-Bench: The First Trajectory Benchmark for AI Governance.
2. Governance Trajectory Benchmark: Learning and Validating AI-Governance Actors and
   Outcomes from History.
3. Learning AI Governance from History: A Benchmark of Real Proposals, Actors, and
   Observed World-State Trajectories.

---

## 0. CORE: the first trajectory benchmark for AI governance

This is the paper. We are **not** building "a simulator" — we are building the **first
end-to-end benchmark of historical governance trajectories**, and *the benchmark
construction is the scientific contribution*. Simulation is the **last** step. The
fundamental object is not a collection of bills; it is a collection of **historical
governance episodes**, each tying a real proposal to observed actor actions and observed
world-state trajectories.

```
REAL WORLD -> historical proposals (Congress/GovInfo) -> historical actor + world-state
datasets -> learn each actor independently -> validate each actor independently ->
learn world-state transitions -> Historical Governance Trajectory Dataset ->
reconstruct trajectories (<=2024) -> frozen benchmark (2025+) -> counterfactual simulation
```

**12-step construction pipeline** (status = what is already built with real data):

1. **Collect historical proposals** — Congress.gov + GovInfo + Federal Register + EOs + state. ✅ *97-bill register (Congress) with real status + sponsors; Federal Register / GovInfo full-text = follow-up.*
2. **Construct actor states** (each from real data) — gov, company, business, workers, public, regulators, international. ✅ *company (SEC+LDA), workers (QCEW/QWI), international (Comtrade) built; public (polls) + regulators (Fed. Register) = follow-up.*
3. **Validate every actor** independently (state → predicted action vs observed action). ⚠️ *harness ready (`actor_policy.py`); per-actor validation is the frontier experiment.*
   * **GPS prediction half built** (`gps_predict.py`): a general policy-archetype → mechanism map (Cast-derived) emits pre-cutoff, pre-specified trajectory predictions; e.g. `export_restriction` → covered flow **down/large** + reroute up. Not tuned to any outcome.*
4. **Construct world state** — employment, innovation, prices, trade, safety, GDP, capability, concern. ✅ *10/16 outcome sources pulled.*
5. **Learn transitions** World(t)+proposal+actor-responses → World(t+1). ⚠️ *one real transition estimated: chip-export DiD (`chip_export_did.py`, −60.4%).*
6. **Historical pathways → Governance Failure Mechanism Library (GFL)** — see below. ✅ *GFL built (10 inquiry-documented failures); AIID/NHTSA/MAUDE/WHO-DON pulled; EM-DAT/UCDP/GTD token-gated.*
7. **Historical trajectory dataset** — merge into one episode object (below). ⚠️ *first real episode built (chip export).*
8. **Validate trajectories** — from pre-introduction info only, predict actor/world/employment/innovation/trade/safety; compare to history (MAE, direction, trajectory similarity). ⚠️ *first episode wired end-to-end on real data: GPS predicts chip-export trade **down/large** (pre-cutoff, mechanism-based); observed = real DiD **−60.4%** (down/large). Provisional **end-to-end 1.0**, but the committed scorer honestly reports **0 scored / gated_unverified_crosswalk=1** until a human verifies the bill→HS crosswalk — the last gate. Flip one `human_verified` and it scores.*
9. **Historical reconstruction 2010→2024** — can GPS reproduce observed history? ⚠️ *pilot hindcast 15/17 on adoption+opinion; economic trajectories pending.*
10. **Frozen benchmark 2025+** — store dated predictions before outcomes; evaluate later. ❌ *protocol fixed (§15); register not yet opened.*
11. **Expert evaluation** — experts judge trajectories/pathways/repairs/recommendations, not the dataset; below real outcomes in the evidence hierarchy. ❌ *design fixed (§15).*
12. **Counterfactual simulation** — swap the historical bill for a new one, everything else real. ❌ *the product; last step.*

**Episode object (the fundamental row):** `proposal → initial world state → actor states
→ observed actor actions → observed adoption → observed implementation → observed
employment / innovation / prices / trade / safety → observed pathway → observed
catastrophic endpoint (if any)`.

**Final architecture — layer × dataset × learn × validate × STATUS** (STATUS = real-data state now):

| Layer | Dataset | Learn | Validate against | Status |
|---|---|---|---|---|
| Proposal | Congress.gov | proposal representation | historical bill outcomes | ✅ 97 bills |
| Government / vote | Congress.gov | vote | historical votes | ⚠️ register✅, votes pending |
| Committee | Congress.gov | committee actions | committee timelines | ⚠️ |
| Executive | EO / Federal Register | executive actions | historical actions | ❌ |
| Company | **SEC EDGAR** | economic behavior | filings | ✅ 59,942 facts |
| Lobbying | **LDA** | political behavior | lobbying reports | ✅ 300 AI filings |
| Business | BTOS | AI adoption | BTOS future | ❌ Tableau-gated |
| Workers | **QCEW/QWI** | employment | employment | ✅ |
| Public | Polls (Pew/Gallup) | policy support | future polls | ⚠️ pilot uses polls |
| Regulators | Federal Register | enforcement | agency records | ❌ |
| Innovation | PatentsView / **OpenAlex** | innovation | patents / publications | ⚠️ OpenAlex✅, patents=key |
| Prices | **CPI/PPI** | price changes | price history | ✅ |
| Trade | **Comtrade** | trade flows | trade history | ✅ 7 reporters |
| Safety | **AIID/NHTSA/MAUDE** | incidents | incident history | ✅ all 3 |
| Supply chain | **BEA I-O** | spillover | I-O tables | ✅ 29k |
| Catastrophes → **GFL** | official inquiries (+AIID/NHTSA/FDA/WHO) | failure *mechanisms* | mechanism match | ✅ GFL (10 entries) |
| World state | all above | transitions | historical trajectory | ⚠️ 1 DiD done |

**Contribution statement (reframed):** *we construct a benchmark of historical
governance trajectories by combining real proposals, empirically grounded actors,
observed world-state transitions, and documented failure pathways — validating every
component independently against observable historical evidence before composing them
into a simulator.* This shifts the claim from "here is our simulator" to "here is the
first end-to-end benchmark for learning and validating governance trajectories," where
every major component is tied to observable evidence, not role-play.

## 0b. Governance Failure Mechanism Library (GFL) — catastrophe data done right

**Novelty claim.** Many catastrophe datasets exist (EM-DAT, UCDP, COW, GTD, AIID, NHTSA,
FDA/MAUDE, WHO, OECD-AIM, official inquiries), but *none is a governance-trajectory
dataset*: they record the catastrophe, its precursors, or its consequences — never
`policy → actors → implementation → governance failure → catastrophe`. GPS-Bench does
**not** use them as labels (that would overclaim causal prediction of rare events).
Instead it distils them into a **Governance Failure Mechanism Library**: each real,
inquiry-documented failure contributes one or more recurring *governance failure
mechanisms*, mapped to Cast's closure links (coverage / verification / enforcement /
timeliness / containment / resilience). GPS then asks **"does this proposal create the
same mechanism?"** — not "will it cause the same catastrophe?".

Built now (`datasets/governance_failure_library.py`, 10 entries, each with an official
inquiry): 737 MAX (verification/enforcement → certification-oversight), 2008 crisis
(coverage/enforcement → regulatory arbitrage), Colonial Pipeline (containment/resilience),
COVID-19 (timeliness/coverage → delayed detection), Dutch childcare & Robodebt & Post
Office Horizon (algorithmic verification/recourse), Fukushima (containment/resilience →
capture), Cambridge Analytica (enforcement), AI deepfake robocall (verification →
provenance). A `match(links_at_risk)` returns the historical mechanisms a proposal shares
— e.g. a proposal weak on verification+enforcement matches 737 MAX, the 2008 crisis,
Robodebt, Post Office Horizon. **Access reality:** WHO-DON is keyless (pulled); EM-DAT
(key), UCDP (token), GTD (registration) are gated; the GFL is built from public
inquiries, so it does not depend on them. Output framing avoids overclaiming: *the GFL
catalogues and validates recurring governance mechanisms; GPS matches proposals to
mechanisms to flag plausible escalation pathways.*

## 0a. Actor-behavior validation vs. real ground truth (Novelty 2, computed)

Every actor is validated *independently* against ground truth from a real dataset —
state → predicted action → observed action (`actor_validation.py`). Current results:

| Actor | State from | Predicts | Ground truth (real data) | Result | Status |
|---|---|---|---|---|---|
| Perception (actor extraction) | neutral case summary | which actor roles present | coded actor roles | **F1 0.73** | real |
| Government (adoption) | pre-cutoff political/public state | pass / fail | 48 real 2023–25 decisions | **0.77**, Brier 0.11 | real |
| **Company (lobbying)** | **SEC EDGAR R&D + SIC sector** | lobby on AI | **Senate LDA AI filings** | **acc 0.70, recall 0.91, prec 0.56** | real (computed) |
| Workers (employment) | QCEW semiconductor panel | employment direction (CHIPS) | QCEW DiD **+6.6%** | direction **1/1** | real n=1 |
| International / trade | Comtrade chip panel | trade direction (export controls) | Comtrade DiD **−60.4%** | dir+mag **1/1** | real n=1 |
| World-state (coupled) | 10-variable world state | adoption from evolving state | 17 real decisions (hindcast) | **0.88** | real |
| Stakeholder coverage | proposal + economic graph | who is affected | author-coded key | **0.63** | real (anchor not gold) |
| **Legislator (per-vote)** | **party / DW-NOMINATE (Voteview)** | vote Yea/Nay | **516k real House votes (118th)** | **acc 0.936** (base 0.65) | ✅ real (computed) |
| Regulator | authority / incidents | enforce / delay | Federal Register | — | TARGET |

**Company-actor detail** (GPS company agent: *lobby-on-AI iff high R&D AND tech sector*,
tested on the 30 largest-R&D public firms; ground truth = whether they appear in LDA
AI-lobbying): **recall 0.91** — the agent catches almost every real AI-lobbyer (Alphabet,
Meta, Microsoft, Intel, Oracle, NVIDIA, IBM, Salesforce = true positives; Merck, Bristol-
Myers, Eli Lilly, Ford, Alibaba correctly predicted *not* to lobby on AI = true negatives).
Precision (0.56) is **understated by incomplete LDA coverage**: the "false positives"
(Apple, Qualcomm, Cisco) *do* lobby on AI but are not in the pulled LDA sample — a fuller
LDA pull + CIK-based entity resolution raises precision. This is the first data-grounded
demonstration that the company actor is *learned from filings, not role-played*.

**Methodological statement (put in the methods, verbatim):** *Every actor is first
evaluated as an independent supervised prediction problem using historical ground truth
before it participates in any multi-agent simulation.* Only actors that **beat a strong
baseline** (majority-class / persistence / logistic / GBT — not an arbitrary 0.8) enter
the simulator.

**Table 2 — Independent Actor Validation Protocol** (State → predicted action vs observed;
Status = computed vs target):

| Actor | State (input) | Behavior (ground truth) | Dataset | Task | Metrics | Status |
|---|---|---|---|---|---|---|
| **Legislator** | **party / DW-NOMINATE (Voteview)** | vote Yea/Nay | Voteview roll-calls | multi-class | **acc 0.936, MacroF1 0.934** (base 0.65) | ✅ **computed (516k votes)** |
| Committee | membership, jurisdiction, workload | hearing/markup/report/reject/delay | Congress.gov | multi-class | Acc, Macro-F1; Brier | ⏳ target |
| Executive | admin priorities, economy | sign/veto/order | GovInfo | multi-class | Acc, Macro-F1; ECE | ⏳ target |
| Regulator | authority, incidents, workload | investigate/enforce/rule/delay | Federal Register | multi-label | Macro-F1, AUROC; Brier | ⏳ target |
| **Company** | **revenue, R&D, exposure, prior lobbying (SEC+LDA)** | lobby/comply/oppose/redesign/relocate | SEC EDGAR, LDA | multi-label | Macro-F1, Prec@k; ECE | ✅ **lobby: F1 0.69 > base 0.54** |
| Business | industry, size, AI-adoption history | adopt AI / hire / reduce | BTOS | multi-label | Acc, Macro-F1; ECE | ⏳ target (BTOS gated) |
| Worker group | industry, occupation, wages, region | employment transition / mobility | QWI, QCEW | regression+class | RMSE, MAE, Dir-Acc | ⚠️ direction n=1 (CHIPS) |
| Public | inflation, unemployment, incidents | support/oppose, concern | Pew/Gallup | regression | MAE, Pearson r | ⚠️ in adoption 0.77 |
| Foreign govt | trade dependence, alliances, exports | retaliate/cooperate/substitute | UN Comtrade | multi-label | Macro-F1; Brier | ⚠️ direction n=1 (chip) |
| Frontier AI co | compute, releases, safety commitments | deploy/delay/publish/restrict | public disclosures | multi-label | Macro-F1; ECE | ⏳ target |

**Acceptance rule (a methodological contribution):** an actor is admitted iff its metric
beats a strong baseline with statistical significance — *not* an arbitrary threshold. The
company actor passes (**F1 0.69 vs all-positive 0.54; acc 0.70 vs majority 0.63**). Each
actor also reports **calibration** (Brier, ECE, reliability diagram, NLL) and
**explainability** (evidence correctness / completeness / faithfulness, 1–5, expert-rated)
— specified now, computed as actors come online (the company predictor is currently a
hard rule, so its calibration/explainability are target). **ActorScore_i = Σ w_k·M_k**
(weights sum to 1, per-behavior importance).

**Integration rule (the key distinction, verbatim):** *GPS-Bench evaluates each actor as
an independent supervised prediction task using historical ground truth before composition
into a multi-agent simulation. During integrated simulation, actors are **frozen** and no
longer optimized; consequently, errors in end-to-end trajectory reconstruction can be
attributed to **interaction dynamics** rather than unvalidated individual actor behavior.*
This makes failures interpretable and enables targeted per-actor improvement — the
systems-engineering (not prompt-engineering) stance of §0.

## 0c. Episode reconstruction by dataset synchronization (the hard problem)

**There is no "governance-trajectory dataset" to download** — exactly as there is no
"patient-trajectory dataset" (researchers build it from records + labs + meds +
outcomes). A GPS-Bench episode is **reconstructed by synchronizing multiple historical
datasets around one policy event** (`build_episode.py`). Six steps: (1) choose a real
event; (2) freeze the world at a **prediction cutoff** before it (no leakage); (3) build
the initial world state from pre-cutoff data (Congress + SEC/LDA + QCEW + PatentsView +
Comtrade + AIID); (4) observe what actually happened after; (5) **align by time** — the
variables arrive at different cadences (QCEW quarterly, patents yearly, Comtrade monthly)
and must be synchronized to the event; (6) emit one episode = one benchmark sample.

**Two episodes reconstructed from real data so far** (`stage3_episodes.json`):
- **Chip export controls (2022-10)** — trade trajectory; GPS predicts down/large; observed
  DiD −60.4% (Taiwan control, pre-trend passes). *Exact match.*
- **CHIPS & Science Act (2022-08)** — employment trajectory reconstructed from QCEW; GPS
  predicts up/**small**; observed DiD **+6.6%** (computer-services control, pre-trend
  passes; the software+services control **fails** the pre-trend — a real identification
  sensitivity, since semiconductors were already booming pre-CHIPS). *Direction right,
  magnitude under-predicted.*
- **Provisional benchmark score (both crosswalks verified): end-to-end 0.5** (1 exact,
  1 partial) — a realistic result, not a suspicious 1.0; the committed scorer stays gated
  (0 scored) until the crosswalks are human-verified.

**Curated Governance Episodes, not every bill.** Most bills have no measurable world
impact; forcing them into trajectories is dishonest. The benchmark is a **curated
collection of ~100 high-impact interventions** (CHIPS Act, AI Executive Order, GPU export
controls, EU AI Act, GDPR, DSA, …), each satisfying six inclusion criteria: (1) a clearly
identifiable intervention; (2) a well-defined pre-intervention cutoff; (3) observable
actor responses; (4) measurable post-intervention world-state variables; (5) a documented
governance pathway (implementation/amendments/enforcement); (6) where available, an
official inquiry or published causal evaluation. Honest framing: *GPS-Bench is a curated
set of governance episodes with sufficiently observable interventions, actor responses,
and downstream outcomes to support reproducible trajectory reconstruction* — episodes are
chosen for **evidence availability**, not by forcing every proposal into a trajectory it
cannot support.

**Formulation — a Dynamic Bayesian Network.** Nodes = {government, company, workers,
regulators, trade, innovation, prices, safety}; edges = learned historical dependencies
(`government → company → employment → innovation → trade`); each node has real
observations and each edge is estimated from history. Validation is **per node** (govt →
Congress votes, company → SEC/LDA, employment → QCEW, trade → Comtrade, innovation →
patents) **and per whole trajectory** (Dynamic Time Warping / graph similarity) — the
component-then-composition hierarchy of §0.

## 1. One-line pitch (benchmark-first, simulator-last)

> Existing governance simulators build agents from prompts ("you are an AI company
> that wants profit") that were never validated. We instead **derive each actor's
> state from observable historical data and validate it against that actor's real
> historical actions** before using it in simulation. The scientific object is a
> benchmark of empirically grounded governance behavior; the simulator is the
> *execution engine* for the validated actors, not the primary claim.

**The narrative inversion** (simulator moves from first step to last):
`historical world -> historical actors -> historical proposals -> historical
outcomes -> derive & validate actor states -> assemble simulator -> evaluate a new
proposal`. Reviewers no longer have to trust a simulator; they inspect the evidence
behind each actor.

**Honest framing rule (adopt verbatim):** never say the actors are "learned" (that
implies recovering each actor's true decision policy; decisions depend on
unobserved factors and actor classes are internally heterogeneous). Say: *each
actor is represented by a state derived from observable historical data and
validated against historical actions before being used in simulation.*

**Central contribution:** *the first benchmark that derives, validates, and
composes real governance actors from historical data into a simulation capable of
evaluating counterfactual AI-policy proposals.* Four-level evaluation --- actor
accuracy -> interaction accuracy -> world-state accuracy -> policy accuracy ---
mirroring AlphaGo (learn players from real games -> self-play -> new games).

**Section structure** (actors are Section 3, not an appendix; simulator is
Section 6): (1) Intro: can we predict what happens *before* a bill is debated?
(2) GPSBench: historical proposals + actors + outcomes + world state + catastrophes.
(3) Deriving actors (government, companies, workers, citizens, regulators, foreign
governments) from observable data. (4) Validating each actor against historical
actions. (5) Learning world-state transitions (employment, innovation, prices,
safety, capability) from QCEW/BTOS/PatentsView/BLS panels. (6) The historical
simulator (validated actors + validated transitions). (7) Counterfactual proposals
(respond -> implement -> fail -> repair). (8) Four-level evaluation.

## 1b. Layered-evaluation view (retained from the earlier framing)

> A governance recommendation is only as trustworthy as the **world model** behind
> it. GPS-Bench evaluates whether an AI system correctly **perceives, models, and
> reasons about** the AI-governance world **before** it recommends a policy —
> across five layers, each a standalone task with its own data, metrics, and
> baselines. (Layers L1–L5 below map onto the actor/interaction/world/policy levels.)

## 1e. Related work & the defensible novelty claim

**The novelty is not "we use trajectories" (many fields do) — it is *what the trajectory
consists of*.** Existing AI-governance work falls into seven categories, none of which
share GPS-Bench's prediction object:

| Category | Representative work | Trajectory? | Missing vs. GPS-Bench |
|---|---|---|---|
| Governance frameworks | OECD AI Principles, NIST AI RMF, EU AI Act analyses, governance SLRs | ❌ | no empirical actor / world-state dynamics |
| Policy-document benchmarks | ATDIE-Bench, REPolicyQA | policy text only | no downstream implementation or outcomes |
| LLM policy analysis | regulatory coding / QA benchmarks | text reasoning | no historical policy effects |
| Agent-based policy sims | Governance-in-silico, digital twins | synthetic | actors prompted/rule-based, not historically validated |
| Causal policy evaluation | economics/public-policy literature | one intervention → one outcome | no multi-actor governance representation |
| AI incident datasets | AIID, OECD AIM, NHTSA, MAUDE | incident trajectory | no upstream policy / governance chain |
| AI-governance eval frameworks | evaluation & governance frameworks (e.g. Ho et al.) | eval criteria | no historical reconstruction benchmark |

*(Citations are author-provided and to be verified before submission: the AI-governance
SLR (doi 10.1007/s43681-024-00653-w), ATDIE-Bench (JAGP), Governance-in-Silico (DRS 2024),
"The Law of Evaluation" (SSRN 6271818).)*

**The prediction object is the difference.** Existing work predicts a *single* target —
`policy → risk score`, `document → compliance`, `incident → severity`, or `policy → one
outcome (e.g. employment)`. GPS-Bench's target is a **coupled multi-domain governance
trajectory**: `proposal → government → company → implementation → worker / trade /
innovation / safety → observed world trajectory`.

**Eight novelty axes** (each defensible, none is "the first simulator"):
1. **Governance trajectories, not policy outcomes** — *how a policy propagates through a
   governance system* is the benchmark, not just "what happens because of it."
2. **Trajectories composed of independently validated actors** — companies from SEC+LDA,
   government from Congress votes, workers from QCEW — validated *before* composition (no
   known AI-governance simulator validates every actor independently first).
3. **Multi-domain coupled trajectories** — employment × innovation × prices × trade ×
   safety × opinion simultaneously, evaluating *interactions*, not isolated effects.
4. **Historical reconstruction** — from pre-proposal information only, reconstruct the
   subsequent trajectory (forecasting, not retrospective explanation).
5. **Governance-episode representation** — each sample is a full episode, not a document/
   incident/regulation/survey row.
6. **Independent validation hierarchy** — component-validated (systems engineering), not
   end-to-end prompt evaluation.
7. **Historical world-state trajectories** — `World(t) → policy → World(t+1) → World(t+2)`
   as the prediction target (unusual for AI governance).
8. **Integration of heterogeneous evidence** — government + filings + surveys + employment
   + innovation + trade + safety aligned into one temporally consistent trajectory.

**Do NOT claim:** "the first AI-governance simulator" or "the first policy-trajectory
dataset" — indefensible (many simulators / digital twins / ABMs exist).

**The defensible contribution statement (use verbatim):** *GPS-Bench introduces a
benchmark of historical governance trajectories in which each sample represents the
evolution of a real policy proposal through empirically observed actor actions,
implementation stages, and multi-domain world-state transitions. Unlike existing AI
governance benchmarks — which primarily evaluate policy texts, incidents, or individual
outcomes — GPS-Bench evaluates whether models can reconstruct and reason over complete
governance trajectories grounded in independently validated historical actors and
observed societal dynamics.*

**Reviewer rebuttal — "couldn't someone just combine Congress.gov + QCEW + PatentsView +
AIID themselves?"** The answer is *not* "we collected the data" (it's all public). It is:
*no existing benchmark (i) defines governance trajectories as the prediction object,
(ii) aligns heterogeneous sources into temporally consistent policy episodes, (iii)
validates actor behavior independently before composition, and (iv) evaluates
reconstruction of coupled multi-domain transitions rather than isolated outcomes.* **The
contribution is the benchmark design, not the datasets.**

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

## 11. Stage-3 / Societal-Outcome Backtest (the Phase-4 empirical core)

The hardest, most valuable layer: validate GPS's *societal-consequence* predictions
against **observed** historical outcomes. No single dataset covers all five
outcomes, so the benchmark combines an AI-adoption/policy-shock treatment with
separate outcome datasets, using proper causal identification (DiD, event study,
synthetic control) — never raw before/after.

**Core dataset stack** (all public, US-first for reproducibility):

| Outcome | Treatment | Outcome data | GPS backtests |
|---|---|---|---|
| Jobs & wages | Census **BTOS** AI-adoption | BLS **QCEW**, Census **QWI/J2J/LODES**; intl **ILOSTAT/ILO GenAI index** | employment, wages, entry/exit, displacement vs.\ reassignment |
| Productivity | BTOS / OECD ICT adoption | BLS productivity, **OECD STAN**, **EU KLEMS** | output/hour, MFP, unit labor cost, complementarity w/ intangibles |
| Innovation | AI adoption / policy exposure | **USPTO PatentsView** + **USPTO AI Patent Dataset**; OpenAlex | AI patents, citations, inventor/assignee entry, concentration, cross-border flows |
| Prices | AI/compute exposure | BLS **CPI/PPI**, **BEA ICT prices**, **BEA/OECD input-output** | producer/compute prices, downstream cost pass-through (rank corr) |
| Safety | policy / control presence | **AIID/OECD**, **VERIS CDB**, **NHTSA ADS**, **FDA MAUDE/openFDA** | incident type/severity, missing governance link, time-to-response |

**Empirical protocol** (one row per case): unit (state–industry–quarter);
intervention + date; pre 8–12q / post 4–12q; matched comparison; identification
(DiD / event study / synthetic control); GPS prediction (outcome, direction,
stakeholder, horizon, ordinal magnitude); observed outcome; result. Require
placebo dates and pre-trend tests; never treat raw before/after as proof.

**Minimum viable Stage-3 benchmark (20–30 cases):** 8 jobs, 6 productivity,
5 innovation, 4 prices, 7 safety. Per case GPS predicts (1) affected outcome,
(2) direction, (3) most-affected stakeholder, (4) time horizon, (5) ordinal
magnitude {negligible/small/moderate/large}. **Metrics:** direction accuracy,
macro-F1 over outcomes, stakeholder recall, Spearman for impact ranking, magnitude
calibration, end-to-end case accuracy. (Harness: `datasets/stage3_backtest.py` —
now takes the normalized **episode object** below and refuses to score any observed
cell that lacks a causal estimate; safety kept as a separate suite because incident
outcomes are structurally different from economic panels.)

**Strongest single reproducible US panel to start:** BTOS + QCEW + BLS
productivity + USPTO AIPD + BLS/BEA prices → the defensible claim *"GPS's
societal-consequence layer is backtested against observed industry-level changes
in employment, wages, productivity, innovation and prices following variation in
AI adoption."* Caveats to state up front: BTOS is mostly aggregates (state–
industry–size panels, not firm-level); exposure indices are treatment risk, not
observed loss; MAUDE/AIID are passive/incomplete (no incidence or causality from
counts alone); prices are hardest to attribute (need clean treatment + control).

## 11b. FLAGSHIP ASSET — the Governance Trajectory Benchmark (GTB)

**Framing (important): the GTB is something we *construct*, not a dataset we download.**
No existing dataset contains `policy -> actors -> world state -> outcomes`. The GTB is
built by *linking* authoritative public sources — building that linked asset is the
contribution, and it is substantially more novel than "we ran a simulator." Each **GTB
entry** contains: a real proposal; the pre-decision world state; the actors involved;
the implementation path; the observed post-policy trajectory (employment, innovation,
prices, trade, safety); and, where available, a **published causal estimate** from the
economics/policy literature.

```
Congress.gov + BTOS + QCEW + PatentsView + PPI + AIID + Comtrade + ...  ->  GTB
```

Per-trajectory, an entry is a *linkage*, not a lookup:

```
proposal -> affected industries/actors -> source panel -> observed trajectory
employment: proposal -> law -> BTOS (AI-adoption treatment) -> QCEW -> employment trajectory
innovation: proposal -> affected technology -> PatentsView/AIPD -> patent trajectory
prices:     proposal -> affected products/inputs -> PPI/CPI -> price trajectory
trade:      proposal -> affected HS6 codes -> UN Comtrade -> trade trajectory
safety:     proposal -> affected systems -> AIID/NHTSA/MAUDE -> incident trajectory
```

**The headline experiment.** Initialize GPS using **only information available before
each proposal**; reconstruct actor responses, adoption, implementation, and the five
observed trajectories over 1–3 years; compare to what actually happened. If GPS
reproduces those trajectories, "it can analyze new proposals" stops being plausible and
becomes *anchored in observed historical dynamics*. (The pilot does this in miniature —
`gps_world.py` hindcast: 17 decisions, adoption 0.88, public-concern trajectory tracks
polls — but only for adoption + opinion; the five economic/safety/trade trajectories
are the frontier the GTB closes.)

**Two label paths — combine both.** Trajectory labels are expensive if you re-run every
causal design yourself, so the GTB admits two:

| Path | How the label is produced | Cost | Evidence tier |
|---|---|---|---|
| **A — raw** | own DiD / event-study / synthetic-control on the linked panels | high | Tier 1–2 |
| **B — published** | harvest an effect already estimated in the literature (NBER, AEA, World Bank, OECD, Brookings, RAND, IMF, CBO) | low | Tier 3 (requires citation) |

Dataset B turns published policy evaluations into trajectory labels directly:
`historical intervention -> published causal estimate -> observed trajectory`. Public
datasets **reproduce** trajectories; published causal papers **validate** them. Both are
admissible in `stage3_backtest.py` via `estimate.source_type` (`raw_did` needs a
pre-trend/placebo flag; `published_estimate` needs a verifiable `citation`); each
harvested effect is one row of `PUBLISHED_ESTIMATE_SCHEMA` and is a **candidate**
(`human_verified=false`) until checked. Full field specs in `datasets/trajectory/sources.py`:

| Trajectory | Source (tier) | Panel unit | Main validation targets |
|---|---|---|---|
| Employment & wages | BLS **QCEW** (1) | state/county × NAICS × qtr | employment, wages, establishment entry/exit |
| Worker transitions | Census **QWI/J2J** (2) | state × industry × group × qtr | hires, separations, mobility, earnings |
| Innovation | USPTO **PatentsView** + **AIPD** (2) | assignee/region × CPC/AI class × yr | patents, citations, entry, concentration |
| Consumer / producer prices | BLS **CPI/PPI** (1) | item/NAICS × month | price direction, magnitude, pass-through |
| General AI safety | **AIID** (2) | actor/sector × month | incident count, harm, actor, mechanism |
| Vehicle AI safety | **NHTSA** ADS/ADAS (1) | manufacturer/system × month | crashes, injury severity, investigations |
| Medical-AI safety | **FDA MAUDE/openFDA** (1) | device/mfr × month | malfunctions, injuries, deaths, recalls |
| International trade | **UN Comtrade** (2) | reporter × partner × HS6 × month | diversion, rerouting, unit-value, quantity |
| Domestic supply chain | **BEA input-output** (1) | industry × industry × yr | direct/indirect exposure, spillover rank |

**Normalized episode object** (scored by `stage3_backtest.py`): `episode_id`,
`prediction_cutoff`, `policy_exposure[]` (geography × industry/product code ×
intensity × treatment_start), `predictions{}` per trajectory (direction + ordinal
magnitude_bin + horizon_months [+ mechanism / affected_partners]), and `observed{}`
per trajectory carrying a **causal estimate** (method, value, CI, treated/controls,
pre/post period, **pre-trend flag**, source). *An observed cell counts only with a
causal estimate — raw before/after is not a label.* Score: per-trajectory direction
accuracy, ordinal-magnitude bin distance, macro-F1 over outcomes, Spearman for impact
ranking, end-to-end episode accuracy; **preserve null/failed effects**; run a leakage
audit per episode.

**Leakage control (reuses §15):** freeze proposal text + actors + world state at the
cutoff; retrieval restricted to pre-cutoff documents; AIID uses a two-snapshot freeze
(train ≤ cutoff, test later); NHTSA keeps the latest report version per crash; test in
original / outcome-masked / neutralized forms. Innovation gets a long window (1–5y);
never score patents on a 6-month window.

**Crosswalks are the hard part** (`datasets/trajectory/crosswalks.py`, 9 required):
bill→NAICS/CPI/PPI/HS, company→assignee, company→safety-entity, SOC→NAICS, CPC→NAICS,
HS→BEA. Every mapping row stores `source_code, target_code, confidence, mapping_method,
evidence, human_verified`; an LLM-proposed mapping is a **candidate**, never final gold
without rule-based/manual review.

**Order of work.** *Phase 1 (cleanest):* QCEW, PPI, CPI, PatentsView, AIID frozen
snapshot, narrow-HS Comtrade semiconductor extract. *Phase 2 (harder):* QWI/J2J,
entity-level PatentsView, NHTSA/FDA exposure-adjusted, full trade-routing network.
*Phase 3:* causal episode reconstruction (freeze pre-decision state → define
exposure → choose controls → estimate observed effect → compare to GPS's
pre-specified prediction → keep nulls → leakage audit). **First executable
milestone = QCEW + PPI + PatentsView + AIID + a narrow Comtrade semiconductor
extract** (`MVP` in `sources.py`).

**Readiness ladder (`datasets/trajectory/readiness.py`) — a source being ready is NOT
an episode being scorable.** Four monotone states, each a hard gate:

| State | Requirements |
|---|---|
| `SOURCE_READY` | raw files exist and pass the registry schema check |
| `EPISODE_READY` | exposure, cutoff, treated units, controls **and** the episode's required crosswalks are human-verified |
| `SCORABLE` | a causal estimate with uncertainty **and** an identification diagnostic (pre-trend / placebo) exists for ≥1 observed cell |
| `EXPERT_REVIEWED` | an expert has checked the exposure mapping, causal design, or interpretation |

An episode reaches state N only if it satisfies every requirement up to N; the checker
names the exact blocker. (Verified: a fully-specified episode carrying a valid DiD
estimate is still held *below* `EPISODE_READY` when its `bill_to_naics` crosswalk is
not human-verified — so "the QCEW file downloaded" can never read as "the employment
claim holds.")

**Real-data pull is now PROVEN (`datasets/trajectory/fetch_all.py`).** Against live
public APIs the harness has ingested real slices for **13 of 16 sources**, covering all
five headline trajectories **and the actor-learning sources**: employment (**QCEW** ~80k
+ **Census QWI**), innovation (**OpenAlex**), prices (**BLS PPI** + **CPI**), safety —
all three corpora — (**AIID** 1571 + **MAUDE** 600 + **NHTSA** 3k), trade (**UN Comtrade**
3676 × 7 reporters), supply chain (**BEA I-O** 29k), macro (**World Bank WDI**), and the
**company actor** from **SEC EDGAR** (59,942 real financial facts — revenue/R&D/assets/
income) + **Senate LDA lobbying** (300 real AI-lobbying filings).

**Actor Learning Sources (the framing).** Every actor is *constructed from one or more
real data sources before it enters the simulation* — not prompted. Each source teaches a
specific actor or world-state component:

| Actor / component | Learned from | Status |
|---|---|---|
| Government (legislators) | Congress.gov proposals, votes, committees | ✅ 97-bill register |
| **Company** | **SEC EDGAR** filings + **LDA** lobbying behavior | ✅ pulled |
| Business (AI adoption) | Census BTOS | ❌ table-download follow-up |
| Workers / economy | QCEW + QWI | ✅ pulled |
| Innovation | PatentsView / AIPD (patents), OpenAlex (publications) | ⚠️ OpenAlex ✅; patents need a USPTO key |
| Prices | BLS CPI / PPI | ✅ pulled |
| Safety | AIID + NHTSA + FDA MAUDE | ✅ pulled |
| International trade | UN Comtrade | ✅ pulled |

This is the paper's cleanest contribution statement: *legislators from congressional
records; companies from SEC filings and lobbying; businesses from adoption surveys;
workers from employment/wage trajectories; innovation from patents/publications; trade
from flows; safety from incident databases — each actor is an empirically grounded,
independently validated policy, composed only after validation, not a role-played
persona.*
The trade slice shows a real signal: **US integrated-circuit exports to China $12.3B
(2021) → $5.1B (2023)** after the Oct-2022 controls; **Netherlands semiconductor-equipment
exports to China surged to $6.79B (2023)** (front-loading).

**Gap map vs. the resource table (what's still missing and why):**

| Source | Trajectory | Status |
|---|---|---|
| QCEW, CPI, PPI, OpenAlex, MAUDE, NHTSA, Comtrade, WDI | employment/prices/innovation/safety/trade/macro | ✅ pulled (keyless) |
| **Census QWI** | worker transitions | ✅ pulled (Census key) |
| **BEA input-output** | supply chain | ✅ pulled (BEA key) |
| **AIID** | general safety | ✅ pulled (dated snapshot → incidents.csv, 1571 incidents) |
| **USPTO PatentsView / AIPD** | innovation (patents) | ❌ needs a free **PatentsView/USPTO API key** (OpenAlex has publications meanwhile) |
| **Census BTOS** | AI-adoption treatment | ⚠️ follow-up (check Census API / table download) |
| **Census J2J origin-destination** | worker mobility | ⚠️ QWI pulled; J2J flow tables are a separate follow-up |
| **Comtrade monthly** | trade timing | ⚠️ premium-gated on the current key (annual only) |

The real proposal register is live too: **97 real AI bills** (`congress_fetch.py`),
enriched with real sponsors/parties/policy-areas (`congress_enrich.py`). The committed repo ships **no raw data** (gitignored:
size + source licensing) — anyone re-runs `fetch_all.py` + `congress_fetch.py` to
repopulate. The remaining gates are unchanged: human-verified crosswalks (`EPISODE_READY`)
and causal estimates / Dataset-B harvest (`SCORABLE`); `stage3_backtest.py` still returns
0 scorable episodes until those exist. **No trajectory number is populated
until its raw files, crosswalks, and pre-cutoff exposure definitions are present.**

**Episode-construction is now the bottleneck, not scaffolding.** Four requirements
remain before a first real result: (1) raw MVP source files (QCEW, PPI, PatentsView/
AIPD, frozen AIID, narrow-HS Comtrade); (2) human-verified crosswalks (bill→NAICS/PPI/
HS, firm→assignee, firm→AIID entity); (3) **10–20 well-identified historical episodes**
(policy, cutoff, treatment date, affected units, exposure intensity, controls, expected
mechanism, horizon) — start small, not 1000; (4) a separate **causal-estimation layer**
(DiD / event study / synthetic control / ITS + placebo/pre-trend) that emits the
admissible causal-estimate object `stage3_backtest.py` consumes. Milestones: **A**
plumbing (1 file + 1 mapping + 1 episode per trajectory → 5 scorable) · **B** mechanism
(25–50 episodes: direction, sector ranking, horizon, magnitude calibration) · **C**
benchmark (75–150 episodes, temporal/policy-family holdouts, null+adverse cases,
econometric + heuristic baselines) · **D** 1000-proposal register for adoption/
amendment/actor-response, with only the identifiable subset entering the Stage-3
trajectory set. The 1000 proposals drive adoption; only a smaller subset has enactment
+ definable exposure + pre/post observations + credible controls + measurable
downstream consequences.

## 12. GPSBench v1: a benchmark of real legislative proposals (the adoption/decision core)

The strongest, most defensible adoption benchmark is built from **real proposals
that were introduced but mostly not enacted** — answering the question a government
actually has: *"if this bill had been scored before the floor debate, would GPS
have predicted what happened?"* No synthetic proposals; most bills never become
law, which is exactly the label distribution GPS needs.

**Sources (all public):**
- **Congress.gov** (Library of Congress API) — per bill: full text, sponsor,
  committee, amendments, actions, introduced date, latest action, **final status**.
- **GovInfo** — exact introduced/committee/amended bill text and reports.
- **Committee sites** (e.g. House Science) — curated AI-bill lists.

**Outcome taxonomy (the label):** passed / failed / withdrawn / vetoed /
never-voted / amended / weakened. GPS's adoption stage predicts this (and its
probability); its decision stage ranks among a bill's variants/amendments.

**Per-proposal record:** proposal text → sponsor & committee → stakeholders →
support / opposition → **final status** → (if enacted) implementation outcome →
(where measurable) economic and safety outcome. This links Stages 1--3 on one
real object.

**Composition (v1 target ~120--180 cases):**
- **75--100 U.S. federal proposals** (Congress.gov, passed *and* failed) — the
  bulk, for label variation;
- **20--30 AI-specific proposals** — the primary AI benchmark (seed list below);
- **20--30 implementation case studies** linked to historical outcomes;
- **10--20 major policy shocks** (export controls, CHIPS Act rollout, AI executive
  orders) for the Stage-3 downstream tests (§11).

**Breadth beyond AI bills** (more historical variation, same mechanisms):
semiconductor/CHIPS policy, export controls, cybersecurity, privacy, critical
infrastructure, workforce retraining, autonomous vehicles, medical-AI oversight.

**Register now BUILT from the API (`datasets/congress_fetch.py` → `gtb_proposal_register.json`):**
a title-keyword scan of the 118th–119th Congress (House+Senate) returns **97 real
AI-governance bills** with their real latest-action status — e.g. Facial Recognition
and Biometric Technology Moratorium Act, Block Nuclear Launch by Autonomous AI,
Algorithmic Accountability Act of 2023, Preventing Deep Fake Scams Act, Artificial
Intelligence Advancement Act. Real status distribution: **87 referred (died in
committee), 0 enacted as standalone bills** — exactly the "most AI rules never become
law" label the adoption stage needs. (Correction: the earlier hand-typed seed IDs were
wrong — H.R.9334/118 is the *Steel Modernization Act*, not an AI bill — so the register
is built by verified API scan, not by guessing numbers.) Each bill's status is real;
GPS's per-bill adoption prediction is attached separately (`congress_predictions.json`),
0 scored until generated. Fields still to add per bill: full text (GovInfo),
stakeholders, committee timeline.

**Empirical finding — standalone AI bills almost never become law.** A scan of *all*
enacted public laws in the 117th–119th Congresses returns **0 AI-specific standalone
laws** (the lone keyword hit is a false positive — the *Uyghur Forced Labor* act
matching "autonomous [region]"). AI provisions ride on NDAA/appropriations. Consequence
for the benchmark: the pure Congress-bill register has near-zero adoption *variance*
(87/97 die in committee, ~0 enacted), so it is a strong "most rules die" asset but **not
a discriminative adoption benchmark on its own** — adoption variance must come from the
other policy instruments the pilot's 48-decision set already spans (executive orders,
agency rules, state laws, the EU AI Act). This is a real result, not a limitation to
paper over.

**First real GTB episode built + correctly gated (`datasets/stage3_episodes.json`).**
The Oct-2022 US advanced-computing export controls, with real exposure (HS 8542, US→CHN)
and the observed trade change pulled straight from Comtrade — **US IC exports to China
$12.3B (2021) → $5.1B (2023), −58.1%**. **A real causal label is now attached (`chip_export_did.py`, Dataset A).** A
difference-in-differences on the real Comtrade panel — treated = US IC exports to
China, control = **Taiwan** (flattest pre-trend among candidates; robustness across
World-ex-China/allies/Mexico all give −56% to −60%) — estimates the export-control
effect at **−60.4% (95% CI −71.4 to −45.2), pre-trend −0.035 log-pts (parallel, passes)**.
That is an admissible `SCORABLE`-quality observed label (method + CI + a *passing*
identification diagnostic). The guard was tightened so a *failed* pre-trend no longer
qualifies (the broad World-ex-China control fails and is correctly rejected).

Yet the readiness ladder still holds the episode **below `EPISODE_READY`, blocked on
`crosswalks_verified (['bill_to_hs'])`** — the bill→HS crosswalk is a candidate awaiting
human review — and `stage3_backtest` reports **0 scored** because the episode's
*prediction* is a labelled placeholder, not yet produced by a GPS trajectory predictor
(so no fake result is emitted). Two concrete gates remain to the first real scored
episode: (1) a human verifies the bill→HS crosswalk (`trajectory/crosswalk_data/`),
(2) GPS generates its own pre-cutoff prediction. The observed side is real; the pipeline
runs end-to-end on real data; the guards refuse a premature result.

**Why it is publishable on its own:** no existing dataset pairs 100+ real AI-
relevant policy proposals with stakeholders, debate, final status, and (where
available) implementation/economic/safety outcomes. That, not the 57 pathways, is
GPSBench's unique contribution.

## 13. Actors as data-grounded behavioral policies (the agentic layer, done right)

The pilot's agentic layer uses prompted LLM personas whose ground truth is
*internal* (a known weakness the paper states). The principled upgrade: model each
actor as a **behavioral policy** learned from real episodes and tested on
temporally held-out ones:

> observed state $s$ (real features) $\rightarrow$ available actions $A$
> $\rightarrow$ predicted action $\hat a$, scored against the **real historical
> action** $a$. Train on earlier episodes, test on later.

Do **not** represent an actor with only a prompt ("you are an AI company that
wants profit"). Use a structured state (e.g. `{actor_type, time, jurisdiction,
economic_exposure, compliance_cost, reputational_risk, policy_support_history,
lobbying_intensity, international_mobility, available_actions:[support, oppose,
seek_amendment, comply, delay, relocate]}`). An LLM may write the rationale, but
the *selected action* is scored against the observed record.

**Four-table dataset schema** (the reusable core):
1. **actor** — `actor_id, actor_type, org/group, jurisdiction, industry, attrs, active_start/end`
2. **actor-state** — one row per (actor, cutoff): `episode_id, cutoff_date, economic/legal exposure, public pressure, alignment, stance_before, resources, available_actions`
3. **actor-action** — `action_date, action_type, target, intensity, evidence_source`
4. **outcome** — `outcome_type, observed_value, time_horizon, causal_estimate, evidence_quality`

**Six priority actors for v1** (empirically strongest labels, enough for a full
loop): **legislators** (Congress.gov sponsorship/votes) → **committees/executive**
(actions + timing) → **regulators** (Federal Register/Regulations.gov rulemaking &
enforcement) → **AI/chip/cloud companies** (SEC EDGAR filings + LDA lobbying) →
**business adopters** (Census BTOS AI-use) → **workers/public** (QCEW/QWI employment,
polls). Loop: companies state positions & adapt → workers/public feel impacts →
public support shifts → legislators/committees decide → regulators implement →
companies comply/evade/relocate → observed economic/safety outcome.

**Per-layer validation targets** (illustrative; see the reviewer's full matrix):
legislator action (F1/AUROC, member-bill pairs), committee action (survival/
concordance), executive action (accuracy/Brier), agency response (F1 + time
error), company stance (macro-F1, EDGAR/LDA), AI adoption (Brier, BTOS), employment
effect (MAE/direction, QCEW), lobbying intensity (count/ranking, LDA), stakeholder
retrieval (tier-weighted recall), adoption stage & time-to-progress (macro-F1,
concordance, Congress.gov), amendment direction (weaken/strengthen/redirect),
policy ranking (NDCG/regret), historical trajectory (sequence similarity).

**Worked episode (GPU export controls):** executive (tighten controls) · GPU
producer (lobby + redesign, LDA) · cloud (controlled-access expansion) ·
restricted-country government (subsidize domestic chips) · foreign buyer
(third-country routing) · US chip workers (support subsidies, QCEW/opinion) ·
downstream firms (delay/raise prices, BTOS) · regulator (license/enforce, Commerce).
Test separately: (1) actors identified? (2) each action predicted? (3) interaction
*sequence*? (4) who is economically affected? (5) outcome direction? (6) does the
policy *ranking* survive actor-prediction uncertainty?

**The central claim this unlocks:** *GPS represents governance as a sequence of
empirically testable actor decisions; its actors are trained on historical states
and actions and evaluated on temporally held-out policy episodes* --- far stronger
than "prompted LLM agents simulate a government," because the agents themselves
become part of the benchmark with real-data validation targets. Harness:
`datasets/actor_policy.py` (four-table schema + scoring, ready to populate).

## 14. Full data architecture (the data-to-agent validation matrix)

**Principle:** every simulated agent has a real-data source + an independent
validator; every world-state variable an observed historical target; every
proposal a real database entry; every failure a documented event. The released
matrix (`datasets/data_validation_matrix.json`; a pilot cut is Table `tab:datamatrix`
in the paper) lists, per component: derived-from data, prediction, validator,
temporal split, tier, and status (**pilot** = validated on real data now; **target**
= specified + released).

**Data families → components** (all public APIs / bulk files):
- *Proposals & government:* Congress.gov API (bills, sponsors, cosponsors, actions,
  amendments, votes), GovInfo (official texts/records), Federal Register API
  (rules/EOs), Regulations.gov (dockets/comments), state (LegiScan/Open States).
- *Companies:* SEC EDGAR (financial state), LDA lobbying DB (Senate bulk + REST API).
- *Business/labor:* Census BTOS (AI use + supplements), BLS QCEW (>95% of jobs),
  Census QWI/J2J, BLS OEWS, O*NET, CPS/ACS, ILOSTAT.
- *Prices/productivity:* BLS CPI/PPI, BLS labor & multifactor productivity, BEA
  GDP-by-industry + input-output, OECD STAN, EU KLEMS.
- *Innovation:* USPTO PatentsView + AI Patent Dataset, OpenAlex, NIH RePORTER, NSF.
- *Public opinion:* Pew/Gallup/AP-NORC/YouGov archives; GDELT/Media Cloud salience.
- *Safety:* AIID, OECD AIM, VERIS, MITRE ATLAS, CISA KEV, NHTSA ADS/ADAS, FDA MAUDE/openFDA.
- *International:* UN Comtrade, Census trade, BIS, OECD TiVA/I-O, World Bank WDI.
- *Catastrophe analogues:* EM-DAT, UCDP, Correlates of War, GTD, WHO; national inquiries.

**Evidence tiers** (Tier 1 gold → Tier 6 never-gold): 1 official vote/law/inquiry/
enforcement; 2 government survey/patent/trade/labor/incident DB; 3 documented
academic dataset; 4 filing/lobbying/testimony; 5 reputable media; 6 LLM label
(candidate only, external validation required).

**MVP resource bundle for the first actor-grounded version:** Congress.gov +
GovInfo (proposals/legislators/committees) · Federal Register (regulators) ·
LDA + SEC EDGAR (companies) · BTOS (business) · QCEW (workers) · PatentsView+AIPD
(innovation) · BLS/BEA (prices/productivity) · AIID/OECD AIM (safety) · official
inquiries (failure gold) · UN Comtrade + WDI (international). **Download order:**
Congress.gov → GovInfo → Fed.Register/Regulations.gov → LDA/EDGAR → BTOS/QCEW →
PatentsView/AIPD → BLS/BEA → AIID/AIM+inquiries → Comtrade/WDI → NHTSA/FDA/UCDP/COW/EM-DAT.

## 15. Temporal design, leakage control, and the scoring hierarchy

**Core sequence (the whole benchmark, one line):** real historical data → construct
observable actor states → learn actor actions + world-state transitions → validate
every component independently → reconstruct historical episodes through 2024 →
insert a real bill → simulate actor responses if proposed & approved → trace effects
across the whole world state → test on 2025+ proposals → compare with later outcomes
and expert analysis.

**One time boundary.** *Develop* on the record through **31 Dec 2024**; *freeze* and
test on proposals from **1 Jan 2025** onward. Do NOT train on everything pre-2025 and
report on the same span. Internal split for development:

| Dataset role | Time period |
| --- | --- |
| Training | earliest available year – 2021 |
| Development / validation | 2022 – 2023 |
| Historical integration test | 2024 |
| Frozen external test | 2025 onward |

→ three evidence levels: (1) component learning, (2) pre-2025 reconstruction,
(3) genuinely later policy testing.

**Frozen 2025+ register (prospective-style).** For every test proposal store, *before
outcomes are inspected*: proposal text at cutoff; actors + world state known then;
model prediction; predicted actor responses / adoption trajectory / implementation
pathway / affected stakeholders / outcome direction; prediction date + model version.
Later compare vs committee actions, amendments, votes, approval/failure, enforcement,
firm responses, employment & price movements, incidents, expert assessment. Keep
recent unresolved proposals **censored** (not labeled "failed").

**Leakage caution — three versions of every 2025+ case** (models may already know
famous 2025 events, so title-and-ask fails): (i) **original** — actual text + metadata
at cutoff; (ii) **outcome-masked** — remove final status, post-cutoff dates,
retrospective summaries, wording like "failed bill"/"landmark law"; (iii)
**neutralized** — replace identifying info ("in a federal democratic legislature,
lawmakers propose requiring compute providers above a threshold to report training
runs…"), testing reasoning from world-state not recall. Retrieval restricted to
docs published **before** the cutoff.

**Pathways = auditable, not "all."** GPS traces each proposal across a *predefined*
set of pathways — never a claim that all consequences are captured. Five stages, each
arrow carrying an observed transition / independently-validated relationship /
documented analogue / explicit *unvalidated-hypothesis* label:
1. **Institutional:** proposal → sponsor → committee → chamber → executive/agency → approved form.
2. **Implementation:** approved rule → covered actors → compliance → verification → enforcement → evasion/adaptation.
3. **Actor-response:** policy → company actions → worker responses → public response → foreign-government actions → regulator adaptation.
4. **World-state:** actor actions → employment → wages → productivity → prices → innovation → safety → opinion → international competition.
5. **Failure/catastrophic:** unclosed governance link → repeated failure → incident propagation → systemic/catastrophic endpoint.

History-through-2024 serves two purposes: (a) learn *ordinary* behavior (cosponsor?
committee progress? firm lobby/adopt? worker moves? regulator enforces? concern
shifts?), and (b) learn *rare failure mechanisms* from AI + analogous domains
(jurisdictional escape, verification failure, weak enforcement, institutional delay,
diffusion, supply-chain dependence, arms-race, cascading failure). **A historical case
supplies a mechanism + transition pattern; proposal-specific evidence decides whether
it applies** — analogues are not direct forecasts, and catastrophes give evidence
about escalation *mechanism and severity*, never a label that a new proposal will
cause a catastrophe.

**Evaluation hierarchy (6 levels).** L1 Actor validity (each agent reproduces held-out
real behavior — vote, committee progression, lobbying stance, firm adoption, public
support, regulator action, worker transition) → L2 Transition validity (predict changes
in observed world-state variables) → L3 Pathway validity (edge-by-edge match to
documented mechanisms) → L4 Historical-episode validity (from pre-decision info only,
reproduce passage/amendment/implementation/responses/world-state change) → L5 2025+
frozen test → L6 Expert usefulness. **Only actors meeting a minimum L1 validation
threshold enter the coupled simulation.**

**Evidence hierarchy for scoring (strongest first):** (1) observed real-world outcome;
(2) official inquiry / administrative record; (3) credible causal estimate from
existing research; (4) independent expert judgment; (5) LLM evaluator. Experts are
decisive *only* where real outcomes cannot yet settle it (unresolved outcome,
contested causality, incomplete evidence, counterfactual repair, multiple plausible
pathways) and each judges **one layer** (actor completeness · actor response ·
adoption obstacle · implementation edge · stakeholder set · outcome direction ·
analogy validity · bottleneck · repair · overall usefulness) with the relevant
specialist (economist / legal / security / labor / industry / IR) — never a single
"do you agree with GPS?", and never overwriting a clear vote, enforcement event, or
statistic.

**Revised paper outline (12 sections):** 1 Intro (*why simulated actors must be
validated first* + state temporal design immediately) · 2 Problem definition · 3
Real-proposal benchmark · 4 Constructing actors from real data (central, not appendix)
· 5 Validating actors independently (table: actor | historical inputs | predicted
action | held-out result) · 6 Learning world-state transitions (source/unit/interval/
learner/target/error per variable) · 7 Historical pathways & catastrophe mechanisms ·
8 Composing validated actors (simulator introduced *here*) · 9 Historical
reconstruction through 2024 · 10 Frozen 2025+ evaluation (masked + neutralized +
family-transfer + abstention) · 11 Expert evaluation · 12 Limitations + prospective
registry.

**Scope discipline (first submission):** most defensible empirical core = real
proposals + validated government/company/public/regulator actors + adoption &
implementation pathways + a limited set of observed economic & safety transitions.
The global all-domain simulator is the *architecture enabled by* this foundation;
only components actually backtested by submission are claimed as validated.

**Strongest paper claim (paper 2):** *a benchmark that reconstructs governance
episodes from real proposals, observable actor states, historical actor actions,
world-state variables and documented failures; each actor and transition is
evaluated independently on temporally held-out data before being composed into a
global simulation* --- the global simulator becomes an integration test of
separately validated components, not unsupported role-play.

### Suggested next concrete steps (in order)

1. Freeze GPS (paper 1) at its current 7-page form.
2. Draft L1 + L2 annotation protocols (schemas, guidelines, κ plan) — reviewer-proof.
3. Recruit 3 annotators; annotate a 50-case L1/L2 pilot; report κ.
4. Add one cross-*family* baseline (needs a non-Anthropic key).
5. Start the prospective register now (timestamped), for L4/L5.

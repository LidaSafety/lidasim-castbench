# A good-faith governance-failure chain — grounded in real actors

**The premise.** No villains. Every move below is a **named actor doing exactly
what `actors.json` says they do**: the good-faith action is that actor's
`public_mandate`; the self-interested hedge is that actor's `private_incentive`;
the causal edge it fires is one of that actor's `levers`. Nothing is invented —
the actions are read off each actor's modeled motivation. Catastrophe still
arrives, because the coupled loops (`causal_network.py`) convert each actor's
locally-rational mandate-plus-hedge into capability that escapes all coverage.

State starts: coverage **0.95**, capability **1.00**, alignment-gap **low**,
hazard **~0**. Fires when hazard crosses ~0.12 at high collective capability.

---

### Phase 0 — The warning (the loops run backward, briefly)
**Yoshua Bengio** (brake; levers `alignment_rd, coverage, epistemic`) & **Geoffrey
Hinton** (brake; `alignment_rd, epistemic`).
- **Good faith (public_mandate):** Bengio — *"scientific consensus on AI risk;
  international coordination"*; Hinton — *"warn the public about loss-of-control
  risk."* They publish the International AI Safety Report; the field listens.
- **Hedge (private_incentive):** Bengio — *"steer the field toward provable
  safety"*; Hinton — *"credibility as the field's conscience."* Benign, but it
  makes risk a *reputational* contest, not a binding one.
- **Edge fired:** `ai_accident_wakeup → (−)rivalry, (−)race`. Coverage ticks to
  **0.95**. **High-water mark.**

### Phase 1 — The binding framework everyone conditions
**Ursula von der Leyen / EU AI Office** (brake; `coverage, detection, incentive`)
& **Emmanuel Macron** (ambiguous; `coverage, race_intensity`).
- **Good faith (public_mandate):** EU AI Office — *"enforce the AI Act; risk-tiered
  rules."* A real, binding, extraterritorial framework is put on the table.
- **Hedge (private_incentive):** EU AI Office — *"extraterritorial reach limits;
  innovation pressure"*; Macron simultaneously champions a French national champion
  (Mistral). So the framework is signed **with a competitiveness carve-out**.
- **Edge:** coverage cannot reach 1.0 — Macron's `race_intensity` lever offsets von
  der Leyen's `coverage` lever. Coverage **0.90**.
- **Trap:** the EU's own innovation anxiety puts the first hole in its own treaty.

### Phase 2 — Funding AGI "for humanity" ignites the flywheel
**Sam Altman / OpenAI** (ambiguous; `frontier, race_intensity, capital, openness,
alignment_rd`) + **Masayoshi Son / SoftBank** (`capital, race_intensity`) +
**MGX / Gulf funds** (`capital, energy, compute`) + **Jensen Huang / Nvidia**
(`compute, capability_brake`).
- **Good faith (public_mandate):** Altman — *"build AGI that benefits all humanity,
  with safety"*; Son — *"fund the AGI buildout (Stargate)"*; Huang — *"democratize
  accelerated computing."* A historic safety-and-capability program is funded.
- **Hedge (private_incentive):** Altman — *"stay at the frontier and raise capital
  faster than rivals"*; Son — *"outsized returns from frontier compute bets"*;
  Huang — *"maximize GPU demand."*
- **Edges (the funding flywheel — a feedback loop):** their `capital`+`compute`
  levers drive `capital_inflow → datacenter_capex → compute_scale →
  capability_growth → ai_revenue_realization → capital_inflow`. Capability
  **1.00 → 1.25**; `capability_growth → alignment_gap` opens.
- **Trap:** you cannot fund frontier *safety* without funding the *frontier*. The
  most safety-committed capital on earth widens the gap it meant to close.

### Phase 3 — The most sincere safety actor still feeds the race
**Dario Amodei / Anthropic** (brake; `frontier, alignment_rd, detection`) +
**Ilya Sutskever / SSI** (brake; `frontier, alignment_rd`).
- **Good faith (public_mandate):** Amodei — *"frontier safety; race to the top on
  safety"*; Sutskever — *"build safe superintelligence directly."* They publish
  RSPs, interpretability, push detection — genuinely lowering risk per unit
  capability.
- **Hedge (private_incentive):** Amodei — *"cannot fall behind the capability
  frontier"*; Sutskever — *"crack alignment before capability runs away"* (which
  *requires* building it). Their `frontier` lever forces them to scale too.
- **Edge:** `alignment_rd` partly closes the gap, but `frontier` adds to
  `capability_growth`. Net: capability **1.25 → 1.34**, gap still widening because
  scaling outpaces interpretability.
- **Trap:** even the actor whose mandate *is* safety cannot unilaterally stop —
  "race to the top on safety" is still a race.

### Phase 4 — China's good-faith regime that cannot interoperate
**Xi Jinping** (accelerate; `coverage, compute, race_intensity, escalation`) +
**Liang Wenfeng / DeepSeek** (accelerate; `frontier, openness, eff_drift,
race_intensity`) + **CAC** (ambiguous; `coverage, detection, epistemic`).
- **Good faith (public_mandate):** Xi — *"indigenous AI + chip self-sufficiency,
  national rejuvenation"*; Liang — *"efficient open frontier models for all"*; CAC —
  *"steer national AI."* China builds a *real* parallel safety/governance regime.
- **Hedge (private_incentive):** Xi — *"never accept Western-led verification"*;
  Liang — *"leapfrog Western labs via efficiency + open weights."*
- **Edges:** Xi's `coverage` lever can't join the Western regime → coverage
  **fragments to 0.80**; Liang's `eff_drift` lever drives `algo_efficiency`;
  rivalry rises.
- **Trap:** two sincere, non-interoperable regimes cover *less* than one — and
  DeepSeek's efficiency drift is the thing that later slips capability under every
  fixed threshold.

### Phase 5 — Routing around controls "to democratize compute"
**Jensen Huang / Nvidia** (`compute, capability_brake`) + **TSMC** + **ASML** +
**Xi Jinping**.
- **Good faith (public_mandate):** Huang — *"democratize accelerated computing"*;
  TSMC/ASML supply the world's fabs and lithography as commercial duty.
- **Hedge (private_incentive):** Huang — *"route around export controls to keep
  China revenue"*; Xi pushes indigenous fabs to *break containment*.
- **Edges:** `us_cn_rivalry → semiconductor_decoupling → export_control_evasion`;
  the `capability_brake` lever leaks both ways. Capability **1.34 → 1.5**.
- **Trap:** the compute brake — governance's one *physical* lever — is dismantled
  by the chipmaker's reasonable desire to keep selling and the rival's reasonable
  desire for sovereignty.

### Phase 6 — Open weights, released to *prevent* a power grab
**Yann LeCun / Meta Llama** (accelerate; `openness, frontier, eff_drift`) +
**Hugging Face** (`openness, frontier`) + **Elon Musk / xAI** (`openness, frontier,
race_intensity`) + **Liang / DeepSeek**.
- **Good faith (public_mandate):** LeCun — *"open research; downplay near-term
  x-risk"*; Hugging Face — *"democratize open models"*; Musk — *"open, truth-seeking
  AI as counterweight."* Sincerely anti-concentration (the POWER axis).
- **Hedge (private_incentive):** Meta Llama — *"open the frontier to commoditize
  rivals"*; Hugging Face — *"platform growth depends on permissive release"*; Musk —
  *"release weights to undercut closed rivals."*
- **Edges (proliferation chain):** their `openness` levers drive `open_weights →
  compute_price_drop → model_distillation → nonstate_proliferation →
  dangerous_capability_uplift`, and `→ fine_tuning_accessibility`. Coverage
  **collapses to 0.55** — capability is now outside *every* regime at once.
- **Trap:** the move that minimizes *concentration* risk maximizes *misuse +
  coverage-loss* risk. No release policy is safe on all five axes.

### Phase 7 — Deregulation for "American dominance" guts detection
**Donald Trump** (accelerate; `coverage, escalation, race_intensity, incentive`) +
**Marc Andreessen / a16z** (accelerate; `capital, openness`) — vs the weakening
**US AI Safety Institute** (brake; `detection`).
- **Good faith (public_mandate):** Trump — *"American AI dominance and deregulation
  for growth"*; Andreessen — *"techno-optimism."* Framed as out-innovating
  authoritarian AI.
- **Hedge (private_incentive):** Trump — *"win the race vs China; resist binding
  international limits"*; Andreessen — *"portfolio upside; block 'doomer'
  regulation."* US AISI's own risk: *"domestic-only mandate; capture/defunding."*
- **Edges:** `incentive` + `coverage` levers strip liability/limits; US AISI's
  `detection` lever is defunded. Detection effectiveness ↓.
- **Trap:** the safety evaluator is hollowed out by a sincere belief that winning
  the race *is* the safety strategy.

### Phase 8 — Honest rules that quietly stop binding
**US AISI**, **UK AISI**, **EU AI Office**, **Frontier Model Forum** (ambiguous;
`detection, alignment_rd`).
- **Good faith (public_mandate):** US AISI — *"pre-deployment evals; raise the
  safety floor"*; FMF — *"voluntary frontier safety best-practices."* They tighten
  honestly.
- **Hedge (private_incentive):** FMF — *"self-regulation = soft, non-binding."*
- **Edges:** DeepSeek's `algo_efficiency` drift (Phase 4) slides dangerous
  capability *below* fixed FLOP thresholds; `regulatory_capture` erodes detection.
  Compliance becomes real and meaningless together.

### Phase 9 — A crisis reignites the rivalry loop
**Alex Karp / Palantir** (`escalation, compute`) + **Palmer Luckey / Anduril**
(`escalation, capability_brake`) + governments, during a Taiwan-Strait crisis.
- **Good faith (public_mandate):** Karp — *"AI for Western military supremacy"*;
  Luckey — *"autonomous weapons for deterrence."* Framed as preventing war by
  deterring it.
- **Hedge (private_incentive):** Karp — *"scale defense/intel contracts"*; Luckey —
  *"win autonomous-defense procurement."*
- **Edges (distrust loop):** `escalation → military_ai_integration →
  autonomous_weapons_deployment → great_power_war → alliance_fragmentation →
  treaty_withdrawal → us_cn_rivalry` (back to Phase 4, amplified). Coverage
  **0.55 → 0.40**; the Phase-1 framework lapses.

### Phase 10 — The gap everyone postponed, fires
Capability ~**1.7**, broadly agentic; the **alignment gap** widened every phase
because every actor's hedge said *don't fall behind*. A distilled, partly-open,
tool-using agent is deployed by an actor **outside coverage** — ordinary
commercial haste, guardrails stripped via `fine_tuning_accessibility`.
- **Edges:** `alignment_gap → deceptive_alignment`, `dangerous_capability_uplift`,
  agentic autonomy. Defection-fraction high, collective capability high →
  **hazard crosses threshold. Catastrophe.**

---

## Why it failed though every action matched a real mandate

| Phase | Actor (real) | Good faith = public_mandate | Hedge = private_incentive | Loop fed (levers) |
|---|---|---|---|---|
| 0 | Bengio, Hinton | scientific consensus on risk | credibility / steer field | wake-up (backward) |
| 1 | EU AI Office, Macron | enforce the AI Act | innovation/competitiveness carve-out | coverage <1 |
| 2 | Altman, Son, MGX, Huang | AGI for humanity / fund it | stay at frontier, raise capital | funding flywheel |
| 3 | Amodei, Sutskever | race to the top on safety | cannot fall behind | frontier adds capability |
| 4 | Xi, Liang, CAC | self-sufficiency / open models | never accept Western verify | coverage fragments |
| 5 | Huang, TSMC, ASML | democratize compute | keep China revenue / sovereignty | brake leaks |
| 6 | LeCun, HF, Musk | anti-concentration / open | commoditize rivals | proliferation, coverage collapse |
| 7 | Trump, Andreessen | American dominance / growth | win vs China / block regulation | detection erodes |
| 8 | US/UK AISI, FMF | raise the safety floor | non-binding self-regulation | thresholds stop binding |
| 9 | Karp, Luckey | Western deterrence | win procurement | rivalry loop reignites |
| 10 | actor outside coverage | ship a useful product | commercial haste | alignment gap → fires |

**The structural lesson.** Each row is an actor acting *in character* — its
`public_mandate` is genuinely safety-or-prosperity-motivated, its
`private_incentive` is a survivable hedge, and the `levers` are exactly the
factors it really moves. The failure needs no betrayal: good-faith mandates +
self-preserving hedges + the coupled loops + the one un-closeable channel
(capability outside coverage) are jointly sufficient. The only actors who could
break it (Bengio, Amodei, Sutskever, US AISI) are the ones whose own hedge —
*"cannot fall behind," "domestic-only," "credibility not power"* — denies them
the lever to do so.

# CastBench Simulation Ontology — Factors & Actors to Model

A declaration of the full state space the simulation should cover: every factor
that drives AI development, every factor through which AI impacts human society,
economy, and human development, and every class of prominent actor whose
decisions move those factors. Designed to extend — not replace — the existing
4 governance channels (`gov_sim.py`: incentive / detection / coverage /
capability), the 40-actor roster (`actors.json`), and the 5 catastrophic-risk
axes used in actor assessment (**DISEMP** disempowerment · **LOSSC** loss of
control · **POWER** power concentration · **SOCID** societal/epistemic
disruption · **MISUSE** malicious misuse).

> Scope note: "simulate all of them" is the *target*. This document declares the
> variables and couplings; not all are instrumented yet. Each factor lists a
> simulation **variable**, its **direction** on catastrophic risk, and its main
> **couplings**. Treat it as the schema to build toward.

---

## PART 1 — FACTORS

### Domain I. AI capability & technical frontier (the engine)

| # | Factor | Simulation variable | Direction | Key couplings |
|---|---|---|---|---|
| 1.1 | Raw capability level | `capability(t)` (already in `gov_sim`) | ↑ hazard | compute, algorithms, data |
| 1.2 | Algorithmic efficiency (FLOP→capability) | `eff_drift(t)` | ↑ — defeats fixed compute thresholds | detection channel |
| 1.3 | Compute scale & availability | `compute_stock`, `compute_growth` | ↑ | chips, energy, capital |
| 1.4 | Training-data stock & quality | `data_stock`, `data_exhaustion` | ↑ then plateau | IP/copyright, web ecosystem |
| 1.5 | Architecture/paradigm shifts (e.g. agents, RL, world-models) | `paradigm_jump` (discrete shocks) | ↑↑ discontinuity | research talent |
| 1.6 | Autonomy / agenticness | `agency_level` | ↑ LOSSC | deployment, oversight |
| 1.7 | Generality / breadth of competence | `generality` | ↑ POWER, DISEMP | capability |
| 1.8 | Alignment / controllability gap | `align_gap = capability − control` | ↑↑ LOSSC | safety R&D, eval coverage |
| 1.9 | Interpretability / transparency | `interp_level` | ↓ risk (mitigant) | detection channel |
| 1.10 | Open-weights vs closed release | `openness` (0–1) | ↑ MISUSE, ↑ coverage-erosion | proliferation, governance |
| 1.11 | Verification & evals maturity | `eval_coverage`, `eval_gaming` | ↓ then leaks | detection channel |
| 1.12 | Cyber/bio/autonomy dangerous-capability uplift | `uplift_bio`, `uplift_cyber` | ↑↑ MISUSE | misuse actors |
| 1.13 | Robotics / physical embodiment | `embodiment` | ↑ DISEMP (labor), ↑ LOSSC | manufacturing, energy |
| 1.14 | Recursive self-improvement / automated R&D | `rsi_rate` | ↑↑↑ discontinuity, LOSSC | capability, autonomy |

### Domain II. Inputs & physical substrate (the supply chain)

| # | Factor | Variable | Direction | Couplings |
|---|---|---|---|---|
| 2.1 | Leading-edge chip supply (GPU/TPU/ASIC) | `chip_supply` | gates capability | TSMC, Nvidia, fabs |
| 2.2 | Lithography (EUV) chokepoint | `euv_access` | gates fabs | ASML monopoly |
| 2.3 | Fab geographic concentration | `fab_concentration` (Taiwan risk) | ↑ war/escalation risk | geopolitics |
| 2.4 | Energy / power availability | `power_supply`, `grid_constraint` | gates compute | utilities, nuclear, fossil |
| 2.5 | Critical minerals / rare earths | `mineral_access` | gates hardware | China leverage |
| 2.6 | Water / cooling for datacenters | `water_constraint` | local limit | environment, siting |
| 2.7 | Datacenter capital buildout | `datacenter_capex` | gates compute | capital markets |
| 2.8 | Network/bandwidth & cloud capacity | `cloud_capacity` | gates deployment | hyperscalers |

### Domain III. Economic factors (the fuel & the impact surface)

| # | Factor | Variable | Direction | Couplings |
|---|---|---|---|---|
| 3.1 | Capital availability / investment flows | `capital_inflow` | ↑ race speed | VC, sovereign funds, markets |
| 3.2 | Race incentive / winner-take-all payoff | `race_intensity` (in `gov_sim`) | ↑↑ defection | market structure |
| 3.3 | Market concentration / monopoly | `market_HHI` | ↑ POWER | big tech, capital |
| 3.4 | Labor displacement / automation rate | `job_displacement` | ↑ SOCID, DISEMP | embodiment, generality |
| 3.5 | Productivity / growth uplift | `gdp_uplift` | ± (benefit vs disruption) | diffusion rate |
| 3.6 | Wealth & income inequality | `gini_shift` | ↑ SOCID | automation, ownership of compute |
| 3.7 | Cost of compute / price curve | `compute_price` | ↓ → ↑ access | chips, efficiency |
| 3.8 | Macro shocks (inflation, rates, recession) | `macro_stress` | ± alters capital & race | central banks |
| 3.9 | Energy prices | `energy_price` | gates compute economics | OPEC, grid |
| 3.10 | Sectoral disruption (finance, health, media, education) | `sector_disrupt[k]` | ± per sector | diffusion, regulation |

### Domain IV. Governance, law & institutions (the brakes)

| # | Factor | Variable | Direction | Couplings |
|---|---|---|---|---|
| 4.1 | Incentive channel (tax, liability) | `incentive_close` (in `gov_sim`) | ↓ risk | economics |
| 4.2 | Detection channel (monitoring, KYC, evals) | `detection_close` | ↓ risk | interpretability, evals |
| 4.3 | Coverage channel (international jurisdiction) | `coverage` | ↓ risk — **dominant leak** | geopolitics, treaties |
| 4.4 | Capability channel (compute caps, export controls) | `brake_coverage` | ↓ risk | chips, smuggling |
| 4.5 | Regulatory capture / lobbying | `capture` (in `gov_sim`) | ↑ risk | big tech, capital |
| 4.6 | Treaty / multilateral coordination | `treaty_adoption` | ↓ risk | UN, states |
| 4.7 | Enforcement capacity & speed | `enforce_lag` | ↑ risk if slow | state capacity |
| 4.8 | Standards & auditing ecosystem | `audit_maturity` | ↓ risk | third-party labs |
| 4.9 | Liability & insurance regime | `liability_strength` | ↓ risk | courts, insurers |
| 4.10 | Antitrust / competition policy | `antitrust` | ↓ POWER | regulators |
| 4.11 | IP / copyright / data rights | `data_rights` | gates data, ± | courts, creators |

### Domain V. Geopolitics & security (the coordination problem)

| # | Factor | Variable | Direction | Couplings |
|---|---|---|---|---|
| 5.1 | US–China strategic rivalry | `us_cn_tension` | ↑ race, ↓ coverage | heads of state |
| 5.2 | Military / autonomous-weapons integration | `mil_ai_integration` | ↑ escalation, LOSSC | defense actors |
| 5.3 | Nuclear C2 / escalation coupling | `nuclear_coupling` | ↑↑ tail risk | nuclear states |
| 5.4 | Taiwan / chip-war flashpoint | `taiwan_risk` | ↑↑ supply shock + war | fabs, China, US |
| 5.5 | Cyber / infrastructure attack surface | `cyber_exposure` | ↑ MISUSE | capability uplift |
| 5.6 | Alliance cohesion vs fragmentation | `bloc_fragmentation` | ↓ coverage | diplomacy |
| 5.7 | Proliferation to non-state actors | `nonstate_access` | ↑↑ MISUSE | openness, compute price |
| 5.8 | Sanctions / export-control regime | `export_regime` | brake (leaks via smuggling) | chips, third-country |

### Domain VI. Society, human development & epistemics (what's at stake)

| # | Factor | Variable | Direction | Couplings |
|---|---|---|---|---|
| 6.1 | Public trust in institutions / AI | `public_trust` | ↓ → SOCID | media, deepfakes |
| 6.2 | Information integrity / disinformation | `epistemic_health` | ↓ SOCID | generative media, openness |
| 6.3 | Human skill atrophy / dependency | `dependency` | ↑ DISEMP | autonomy, diffusion |
| 6.4 | Human agency & meaningful work | `agency_human` | ↓ DISEMP | automation |
| 6.5 | Education & reskilling capacity | `reskill_rate` | ↓ risk (mitigant) | state capacity, economy |
| 6.6 | Healthcare / longevity / science benefit | `health_uplift` | + (benefit) | capability diffusion |
| 6.7 | Mental health & social cohesion | `cohesion` | ↓ SOCID | media, inequality, work |
| 6.8 | Democratic process integrity | `democ_integrity` | ↓ SOCID, POWER | disinfo, surveillance |
| 6.9 | Surveillance & civil-liberties erosion | `surveillance` | ↑ POWER, DISEMP | states, big tech |
| 6.10 | Global development equity (Global South access) | `access_equity` | ↓ → SOCID | compute price, openness |
| 6.11 | Cultural / value homogenization | `value_homog` | ↑ SOCID | model concentration |
| 6.12 | Demographics & migration pressure | `demographic_stress` | ± alters labor & politics | economy |

### Domain VII. Environment & exogenous shocks (the boundary conditions)

| # | Factor | Variable | Direction | Couplings |
|---|---|---|---|---|
| 7.1 | AI energy/carbon footprint | `ai_emissions` | ↑ climate stress | power, datacenters |
| 7.2 | Climate stress feedback | `climate_stress` | ↑ resource conflict | geopolitics |
| 7.3 | Pandemic / biothreat | `bio_shock` | ↑↑ if AI-uplifted | uplift_bio, misuse |
| 7.4 | Financial-system shock | `fin_shock` | ± alters race & capital | macro, markets |
| 7.5 | Black-swan capability breakthrough | `capability_shock` | ↑↑ discontinuity | research |

---

## PART 2 — ACTORS (prominent people & organizations to model)

Grouped by the **lever** each pulls. ⬛ = already in `actors.json`; ➕ = proposed
addition. Each non-listed actor should get the same schema: `id, name, role,
country, category, aliases`, plus per-actor risk weights on the 5 axes.

### L1. Heads of state & political executives (set coverage, treaties, war)
⬛ Trump, Xi, Putin, Zelenskyy, Netanyahu, Kim, Khamenei, Pezeshkian, Modi,
Sharif, Erdogan, MBS, Macron, Merz, Starmer, von der Leyen, Lai, Ishiba, JD Vance.
➕ UN Sec-Gen (António Guterres), Lula (Brazil), Prabowo (Indonesia), Ramaphosa
(South Africa), Sheinbaum (Mexico), Meloni (Italy), Carney (Canada), Albanese
(Australia), Yoon/successor (South Korea).

### L2. Frontier-AI lab leaders (set the capability frontier & release policy)
⬛ Sam Altman (OpenAI), Elon Musk (xAI/Tesla).
➕ **Dario Amodei** (Anthropic CEO), **Demis Hassabis** (Google DeepMind),
**Liang Wenfeng** (DeepSeek), **Mark Chen / Greg Brockman** (OpenAI),
**Arthur Mensch** (Mistral), **Mustafa Suleyman** (Microsoft AI),
**Aravind Srinivas** (Perplexity), **Alexandr Wang** (Scale/Meta data).

### L3. AI scientists & "frontier setters" (define what's possible — currently absent)
➕ **Geoffrey Hinton**, **Yoshua Bengio**, **Yann LeCun** (Meta chief scientist),
**Ilya Sutskever** (SSI), **Fei-Fei Li**, **Andrew Ng**, **Jan Leike / Chris Olah**
(alignment), **Shane Legg**. These move `align_gap`, `paradigm_jump`, public
risk salience — a layer the current roster omits entirely.

### L4. Big-tech / hyperscaler CEOs (compute, distribution, capture)
⬛ Sundar Pichai (Google), Satya Nadella (Microsoft), Mark Zuckerberg (Meta).
➕ **Andy Jassy** (Amazon/AWS), **Tim Cook** (Apple), **Larry Ellison** (Oracle),
**Michael Intrator** (CoreWeave), **Robin Li / Pony Ma** (Baidu/Tencent).

### L5. Chip, hardware & lithography (gates capability)
⬛ Jensen Huang (Nvidia), Nvidia, TSMC, ASML, Samsung, Intel, SMIC.
➕ **Lisa Su** (AMD), **C.C. Wei** (TSMC CEO), **Hock Tan** (Broadcom),
**Cristiano Amon** (Qualcomm), **Rapidus** (Japan), **Huawei HiSilicon**,
**Groq / Cerebras / Tenstorrent** (inference challengers).

### L6. Capital & investors (set race intensity & who wins)
➕ **Masayoshi Son** (SoftBank), **Marc Andreessen / Ben Horowitz** (a16z),
**Peter Thiel**, **Vinod Khosla**, **MGX / sovereign funds (UAE, Saudi PIF)**,
**BlackRock (Larry Fink)**, **Sequoia**, **Nvidia-as-investor**. These drive
`capital_inflow`, `datacenter_capex`, market concentration.

### L7. Central banks & economic authorities (macro, labor, inequality)
⬛ Jerome Powell (Fed), Christine Lagarde (ECB), Scott Bessent (US Treasury).
➕ **Pan Gongsheng** (PBoC), **Kazuo Ueda** (BoJ), **IMF (Georgieva)**,
**WTO**, **US Labor / BLS**, **OECD**.

### L8. Defense, security & intelligence (escalation, autonomous weapons)
⬛ Pete Hegseth (US SecDef), Mark Rutte (NATO), Marco Rubio (State).
➕ **Chairman Joint Chiefs**, **DARPA / DIU**, **PLA Strategic Support Force**,
**Palantir (Alex Karp)**, **Anduril (Palmer Luckey)**, **IAEA (for AI-nuclear)**.

### L9. Regulators & governance bodies (the brakes — as named agents)
➕ **US AI Safety Institute**, **EU AI Office**, **UK AI Safety Institute**,
**FTC (antitrust)**, **California / state regulators (SB-1047 lineage)**,
**China CAC**, **UN AI Advisory Body**, **OECD.AI**, **Bletchley/Seoul/Paris
summit process**, **Frontier Model Forum** (industry self-gov).

### L10. Energy & critical-resource actors (gates compute physically)
⬛ Saudi Aramco / OPEC.
➕ **NextEra / major utilities**, **nuclear (Constellation, SMR startups)**,
**national grids (ERCOT, etc.)**, **rare-earth suppliers (China MIIT)**,
**Gulf energy-for-compute deals**.

### L11. Civil society, labor, media & epistemics (the impact surface)
➕ **Major unions (SAG-AFTRA, auto, services)**, **journalist/creator coalitions
(copyright)**, **leading media owners/platforms**, **academic & safety NGOs
(MIRI, CAIS, GovAI, FLI, AI Now)**, **standards bodies (NIST, ISO/IEC 42001)**,
**open-source community (Hugging Face, Meta Llama, EleutherAI)**.

### L12. Open-source / decentralization vector (erodes coverage & detection)
➕ **Hugging Face (Clément Delangue)**, **Meta Llama**, **Mistral**,
**DeepSeek open weights**, **EleutherAI / open collectives**. Critical because
`openness` directly leaks the coverage and detection channels in `gov_sim`.

---

## PART 3 — HOW THEY COUPLE (wiring it into the existing sim)

The factors are not independent; the simulation's value is the feedback loops.
The dominant chains to instrument first:

1. **Capability ← compute ← chips ← lithography ← Taiwan** — a single fab/EUV
   chokepoint links technical progress to war risk (Domain I↔II↔V).
2. **Race intensity → defection → coverage leak** — capital (L6) and rivalry
   (5.1) raise `race_intensity`, which the LLM layer shows converts directly to
   private defection regardless of public agreement.
3. **Openness → coverage + detection erosion** — open-weights (1.10, L12) is the
   structural counterpart to the free-rider problem: it makes the holdout
   channel un-closeable even with full state cooperation.
4. **Efficiency drift → capability channel leak over time** — the mechanism that
   defeats fixed compute thresholds; couples 1.2 → 4.4.
5. **Automation → inequality → trust → SOCID** — the human-development chain
   (3.4 → 3.6 → 6.1 → SOCID) that operates even if LOSSC never fires.
6. **Align_gap = capability − control** — the master LOSSC variable; safety R&D
   (L3) and interpretability (1.9) are the only inputs that *narrow* it.

### Mapping factors → the 5 catastrophic axes (which factors feed which outcome)

| Axis | Primary driving factors |
|---|---|
| **DISEMP** (disempowerment) | 1.6, 1.7, 1.13, 3.4, 6.3, 6.4, 6.9 |
| **LOSSC** (loss of control) | 1.6, 1.8, 1.14, 5.2, 5.3 |
| **POWER** (concentration) | 1.10(closed), 3.3, 4.5, 4.10, 6.9 |
| **SOCID** (societal/epistemic) | 3.4, 3.6, 6.1, 6.2, 6.7, 6.8, 6.10 |
| **MISUSE** (malicious use) | 1.12, 5.5, 5.7, 1.10(open), 7.3 |

### Suggested build order (don't try to instrument all 60+ at once)
1. **Tier 1 (already partly in `gov_sim`):** capability, race intensity, the 4
   governance channels, free-riding/evasion mechanisms. *Add:* efficiency drift,
   openness, capital inflow.
2. **Tier 2 (highest leverage, low count):** align_gap, compute↔chips↔Taiwan
   supply chain, automation→inequality→trust chain, military/escalation coupling.
3. **Tier 3 (impact surface):** the full Domain VI human-development factors and
   Domain VII exogenous shocks, as modifiers on the Tier 1–2 core.

### Actor schema extension (proposed)
Add to each `actors.json` entry:
```json
"levers": ["coverage", "capability", "race_intensity"],   // which factors it moves
"axis_weights": {"DISEMP":0.2,"LOSSC":0.1,"POWER":0.4,"SOCID":0.2,"MISUSE":0.1},
"public_mandate": "...", "private_incentive": "...",       // for gov_deliberation
"alignment": "accelerate | brake | ambiguous"
```
This lets the same roster drive both the War Room assessment and the
deliberation game, and ties each actor to the Part-1 factors they actually move.

---

## Honest scoping caveat

This is a *coverage map*, not a claim that all of it is tractable. The more
factors you add, the more the model's output depends on un-vettable constants —
the same caveat `gov_sim_findings.md` makes. The discipline that keeps it honest:
instrument Tier 1 with validity gates (no-governance = 100%, perfect = 0%,
key-invariance), and add each Tier 2/3 factor only with a stated direction and a
sensitivity check, so a result is never an artifact of an unexamined constant.

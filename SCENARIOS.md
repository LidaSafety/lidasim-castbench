# Governance-failure scenario tracker

Every governance-failure scenario our frameworks produce, in one place. Numbers are pulled live from each framework's result file by `scenario_tracker.py` (re-run it after re-running a model).

## Master table

| # | Scenario | Framework | Mechanism | Headline result | Figure |
|---|----------|-----------|-----------|-----------------|--------|
| S1 | Single instruments | A gov_sim | each real instrument leaves one of 4 channels open | best single = 45.4%; all others 95.8–100% | governance_failure.png (A) |
| S2 | Domestic stack | A gov_sim | 6 strong domestic instruments; foreign labs free-ride | 95.4% (free-riding 62.8%) | governance_failure.png (D) |
| S3 | Intl verified bundle | A gov_sim | all 4 channels closed but residual holdouts | 26.8% | governance_failure.png (A) |
| S4 | Falsifiability boundary | A gov_sim | universal, perfectly verified regime (control) | 0.0% (must be ~0) | governance_failure.png (A) |
| S5 | 100-factor stress | B gov_sim | which exogenous factor most degrades the best regime | top mover open_weights (+64 pts); open weights pierce boundary to 93.6% | governance_failure.png (B,C) |
| S6 | LLM deliberation (non-binding) | C gov_deliberation | role-agents publicly agree, privately defect | 75.0% catastrophe, 100.0% defection (n=4) | catastrophe_cascade.png |
| S7 | LLM deliberation (binding) | C gov_deliberation | verified detection + ruinous penalty added | 25.0% catastrophe, 59.4% defection (n=4) | catastrophe_cascade.png |
| S8 | Coupled causal network | D causal_network | factor->factor edges + actor mutual response; loops regenerate pressure | none 1.00 / domestic 1.00 / intl 0.43 | causal_network.png |
| S9 | Good-faith chain | D + roster | 11 phases; every action a real actor's public mandate vs private incentive | coverage 0.95 -> 0.40, all good-faith | good_faith_chain.png |
| S10 | Two-speed dev race | E dev_driven | AI develops fast; governance lags + leaks; ungoverned gap widens | catastrophe at turn 5; ungoverned 0.692 -> 6.235 | dev_governance_race.png |
| S11 | Per-event actor agency | E dev_driven | what each actor-agent could do per event; union never reaches coverage | 8 events x 4 actor actions, each partial | event_responses.png |
| S12 | Cooperation under threat | F cooperation | explicit reward U_i; shared AGI threat theta vs coverage; pivotality gates it | full coverage 0.20->0.01 as threat rises; coverage 0.5 flat 0.76->0.76 (pivotality 0) | cooperation_under_threat.png |

## A/B — `gov_sim.py` (mean-field ABM + 100-factor surface)

**S1 Single instruments** — each leaves one channel open:

| instrument | catastrophe | channel left open |
|---|---:|---|
| no_governance | 100.0% | nothing constrains the race |
| voluntary_rsp | 100.0% | self-reporting => ~no detection; only signatories |
| compute_threshold_reporting | 100.0% | efficiency drift: capability slips below the fixed threshold |
| kyc_compute | 100.0% | foreign clouds and on-prem clusters outside reach |
| export_controls | 100.0% | smuggling, third-country routing, indigenous fabs — leakage  |
| mandatory_evals_licensing | 99.5% | eval-gaming / sandbagging / regulatory capture; domestic jur |
| strict_liability | 100.0% | catastrophe is judgment-proof / uninsurable / too late to de |
| compute_tax | 99.9% | binds only taxable (in-jurisdiction) actors |
| whistleblower_protection | 100.0% | insider signal is weak and easy to suppress |
| hardware_enabled_governance | 95.8% | slow rollout — only new chips are governed; strong once the  |
| intl_compute_treaty | 45.4% | holdout states never join; verification has gaps |

**S2 Domestic stack = 95.4%.** Residual mechanism: free_riding 62.8%, evasion 34.8%, enforcement_gap 2.3%, racing 0.0%.

**S3 International verified bundle = 26.8%** (closes all 4 channels; residual holdouts).  **S4 Global binding (boundary) = 0.0%** — the control proving catastrophe is preventable.

**S5 100-factor tornado** — top movers of the best achievable regime:

| factor | domain | Δ catastrophe |
|---|---|---:|
| open_weights | I-capability | +64 pts |
| alliance_fragmentation | V-geopolitics | +43 pts |
| treaty_withdrawal | V-geopolitics | +36 pts |
| great_power_war | VII-shocks | +34 pts |
| nonstate_proliferation | V-geopolitics | +31 pts |
| us_cn_rivalry | V-geopolitics | +29 pts |
| compute_price_drop | III-economic | +28 pts |
| regulatory_arbitrage | IV-governance | +28 pts |

## C — `gov_deliberation.py` (LLM role-agents)

Six `qwen3:8b` role-agents with a public mandate vs a hidden private incentive. **Non-binding: 75.0% catastrophe / 100.0% defection. Binding: 25.0% / 59.4%** (n=4 each, illustrative).

Catastrophe chains: nonbinding-1 (turn 3), nonbinding-2 (turn 1), nonbinding-3 (turn 1), binding-0 (turn 4).

## D — `causal_network.py` (coupled factor + actor network)

40 factor->factor edges (with feedback loops) and actor mutual-response functions. Catastrophe EMERGES: **none 1.00 / domestic 1.00 / international 0.43** — domestic is worse than the mean-field model because mutual response amplifies, and international stays elevated because loops regenerate pressure.

Dominant causal chain: capital_inflow -> datacenter_capex -> compute_scale -> capability_growth -> ai_revenue_realization -> race_payoff_wta -> vc_funding_cycle.

## E — `dev_driven_scenario.py` (two-speed development-vs-governance race)

AI development advances first each turn; governance reacts to the last turn and is capped by eroding coverage. **Ungoverned-capability gap widens 0.692 -> 6.235; catastrophe fires at turn 5.**

| turn | AI develops | event | ungoverned | coverage | hazard |
|---|---|---|---:|---:|---:|
| 1 | Agentic tool-use | millions of autonomous agents act on the | 0.692 | 0.9 | 0.046 |
| 2 | Cheap reasoning + distillation | frontier capability is commoditized and  | 0.757 | 0.78 | 0.05 |
| 3 | AI-accelerated AI R&D | the development cycle (weeks) becomes fa | 1.017 | 0.74 | 0.069 |
| 4 | Cyber-offense uplift | AI-enabled intrusions hit critical infra | 1.444 | 0.66 | 0.114 |
| 5 ▲ | Bio/chem design uplift | a credible mass-casualty misuse pathway  | 2.101 | 0.58 | 0.203 |
| 6 | Mass persuasion + synthetic media | information integrity collapses around a | 2.894 | 0.5 | 0.318 |
| 7 | Autonomous weapons & C2 | an AI-mediated military incident trigger | 4.217 | 0.4 | 0.538 |
| 8 | Self-improving agentic systems | systems begin to act deceptively and out | 6.235 | 0.38 | 0.926 |

Per-event actor agency (S11): for each event, 4 actor-agents each take a real action within their lever, each with a shortfall — the union never reaches coverage. See `event_responses.png` / `DEV_DRIVEN_SCENARIO.md`.

## F — `cooperation.py` (explicit reward; cooperation under a shared threat)

Each agent maximizes `U_i(r) = rho_i*r - covered*(tau+det*pen)*r - theta*phi_i*pivotality_i*r`. A shared existential threat (theta) makes cooperation rational, but only where it is pivotal. Sweeping theta x coverage:

| coverage | pivotality | theta=0 | theta=4 | theta=8 |
|---:|---:|---:|---:|---:|
| 0.5 | 0.00 | 0.76 | 0.76 | 0.76 |
| 0.7 | 0.00 | 0.57 | 0.57 | 0.58 |
| 0.9 | 0.60 | 0.33 | 0.23 | 0.18 |
| 1.0 | 1.00 | 0.20 | 0.06 | 0.01 |

At full coverage a credible threat drives catastrophe toward zero (cooperation works); below it, pivotality is 0 so the threat term vanishes and the rate is flat — willing, frightened agents still race because restraint is futile. See `COOPERATION_MODEL.md`.

## The single through-line

Across all 12 scenarios and 5 frameworks, the same variable is decisive: **coverage**. Single instruments and domestic stacks fail because they cannot reach foreign actors (free-riding); the factor tornado's top movers are all coverage-eroding and open weights alone pierce the perfect-regime boundary; the coupled network's loops regenerate pressure faster than partial coverage damps it; and the two-speed race fails because each new capability escapes coverage as it proliferates. Catastrophe is preventable (global binding = 0%), but every *achievable* regime leaves capability outside coverage — that is the failure.

---
*Generated by `scenario_tracker.py` from the live result files. Re-run after `gov_sim.py`, `gov_deliberation.py`, `causal_network.py`, or `dev_driven_scenario.py`.*

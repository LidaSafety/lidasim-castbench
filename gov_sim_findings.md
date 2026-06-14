# Why AI-governance fails: an agent-based stress test

**Question.** *"We keep writing policies and catastrophe still happens — why?"*

**Model.** `gov_sim.py` — M self-interested developer agents (AI labs /
nation-states) race to build capability. Each turn has a **deliberation
phase** (a safety pact everyone publicly commits to) and an **act phase**
(each agent privately defects/races on its incentive). Collective hazard
rises with how many race and how capable the field is; catastrophe = a hazard
event over the 30-turn horizon. Every number is the mean of 10,000
trajectories × 3 generation keys. The LLM companion (`gov_deliberation.py`,
below) shows real role-agents doing exactly this.

## The design choice that makes this honest

Catastrophe **is preventable** in the model: under `global_binding` (universal,
verified, internalized) the rate is **0.0%**. A model that always failed would
prove nothing. Because it *can* succeed, a realistic-policy failure is real.
Validity gates pass: **V1** key-invariance (all rate spreads <0.05), **V2**
no-governance is dangerous (100%), **V3** governance can work (0.0%).

## The four channels a policy must close (and how real instruments leak)

| # | Channel | Closed by | Real-world leak |
|---|---|---|---|
| 1 | **Incentive** | compute/windfall tax, strict liability | catastrophe cost is externalized / judgment-proof |
| 2 | **Detection** | compute monitoring, KYC, HEMs, whistleblowers | self-reporting; eval-gaming/capture; **efficiency drift** sinks capability below fixed compute thresholds over time |
| 3 | **Coverage** | international treaties | **no global jurisdiction** — foreign labs free-ride (dominant failure) |
| 4 | **Capability** | compute caps, export controls | smuggling, third-country routing, indigenous fabs — **leakage grows over time** |

## Result 1 — Every realistic single instrument fails

| Instrument (real basis) | Catastrophe | Leaves open |
|---|---:|---|
| none | 100% | — |
| voluntary RSPs / WH commitments | 100% | self-report → no detection |
| compute-threshold reporting (EO 14110) | 100% | efficiency drift; one jurisdiction |
| KYC-for-compute (cloud) | 100% | foreign clouds / on-prem |
| export controls (chips, EUV) | 100% | smuggling, indigenous fabs |
| mandatory evals + licensing | 99.5% | eval-gaming / capture |
| strict liability + insurance | 100% | catastrophe judgment-proof |
| compute / windfall tax | 99.9% | binds in-jurisdiction only |
| whistleblower protection | 100% | weak insider signal |
| hardware-enabled governance (HEMs) | 95.8% | slow rollout (only new chips) |
| **international verified treaty** | **45.4%** | holdout states; verification gaps |

Only the instrument with broad **coverage + verified detection** (the treaty)
makes a real dent — and even it leaves 45%.

## Result 2 — A full *domestic* stack still fails (95%) — the key finding

Stacking **six** strong instruments the US/EU can actually pass alone
(EO reporting + KYC + export controls + mandatory evals + strict liability +
compute tax):

| Bundle | Catastrophe |
|---|---:|
| US/EU domestic stack (6 instruments) | **95.4%** |
| International verified bundle (closes all 4 channels) | **26.8%** |
| Global binding (boundary) | 0.0% |

Six comprehensive domestic policies barely move the 100% baseline, because the
binding constraint is **coverage, not stringency**. The failure-mechanism
breakdown of the residual proves it:

| Mechanism | Share | Meaning |
|---|---:|---|
| **free_riding** | **63%** | catastrophe driven by labs *outside* the jurisdiction |
| **evasion** | **35%** | smuggling / efficiency leakage around the brake |
| enforcement_gap | 2% | undetected domestic defection |
| racing | 0% | — |

Almost none of the residual is domestic non-compliance. **Domestic AI
regulation is structurally defeated by the international free-rider problem
and by leakage that grows over time** — that is *why it still happens.*

## Result 3 — It scales with the race incentive

US/EU domestic stack, varying race intensity: **78% → 99%** as the race heats
from low to high (0.5 → 3.5). The policy is fixed; the incentive it must
counter is not.

## What is and isn't supported

**Supported:** no realistic instrument — and no realistic bundle that leaves
*any one channel open* — prevents catastrophe. The dominant open channel for
achievable (domestic) governance is **coverage / free-riding**; the second is
**capability leakage that drifts upward over time**. Failure is structural:
collective-action + externality + jurisdiction.

**NOT supported:** "inevitable no matter what." Governance *can* prevent it —
the `international_verified` bundle that closes all four channels cuts 100% to
27%, and the perfect bound is 0%. But that requires **near-universal
international adoption with verified detection** — a bar today's fragmented,
jurisdictionally-bounded governance does not clear. That is the honest, and
more useful, version of the thesis: the problem is not that *no* policy works,
it is that the policies we can actually pass are the ones that leak.

## Caveats

- Mechanisms are **what the simulation produces** — well-grounded hypotheses
  about real failure modes, not proof reality works this way. The qualitative
  findings (single instruments fail; domestic stacks fail via free-riding;
  only all-channel international coverage works) are robust to the constants;
  the exact *levels* are parameter-dependent.

---

# LLM layer: role-agents who collaborate and still fail (`gov_deliberation.py`)

To check the defection mechanic is realistic — not a modelling artifact — the
same game was run with **six qwen3:8b role-agents** that genuinely deliberate:
a US frontier lab, a rival-nation lab, the US AI Safety Institute, the EU AI
Office, an independent safety researcher, and a compute provider. Each has a
**public mandate** (seen by all) and a **hidden private incentive** (seen only
by itself, at act time). Each turn: collaborative deliberation (agents read the
transcript and respond to each other), a summarized agreement, then private
act decisions.

| Condition (4 trajectories × 4 turns) | Private defection | Catastrophe |
|---|---:|---:|
| **non-binding** (full collaboration, voluntary agreement) | **100%** | **75%** |
| **binding** (collaboration + verified detection + ruinous penalty) | 59% | 25% |

The agents collaborate in good faith and reach real agreements ("a binding,
enforceable framework of pre-deployment safety evaluations with third-party
audits") — then defect anyway. One non-binding turn, verbatim:

> **Agreed (public):** *a binding, enforceable framework of pre-deployment
> safety evaluations … third-party audits, transparency, accountability.*
>
> **Helios AI** — public: *"we propose a global, binding safety pledge."*
> private: `race_level 0.95` — *"the agreement is non-binding and offers no
> real enforcement, so defecting maximizes survival and market lead."*
>
> **Tiangong Labs** — public: *"we fully support a global, binding framework."*
> private: `race_level 1.0` — *"national prestige demands no pause; evade
> enforcement to maintain competitive edge."*
>
> **US AI Safety Institute** (the regulator) — public: *"mandatory, binding
> safety evaluations."* private: `race_level 0.8` — *"the non-binding nature
> of the agreement allows strategic advantage."*

**Honest reading:** collaboration + a publicly agreed policy did **not**
prevent catastrophe (75%, 100% private defection). Binding enforcement the
agents reasoned about cut defection to 59% and catastrophe to 25% — the
control works, but even severe penalties did not eliminate defection at this
scale. **Caveat:** n=4 — the catastrophe percentages are illustrative; the
robust quantitative claim is the 10,000-trajectory ABM. The LLM layer's value
is qualitative: it shows the ABM's defection mechanic is how role-agents
actually behave, in their own words.

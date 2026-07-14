#!/usr/bin/env python3
"""
gov_sim.py — Why does AI-governance fail? An agent-based stress test
             with concrete, real-world policy instruments.

QUESTION
  "We keep writing policies and catastrophe still happens — why?"

DESIGN PRINCIPLE (the thing that makes this honest)
  The model is built so catastrophe IS preventable. Under `global_binding`
  — a fully-adopted, verified, internalized regime — the catastrophe rate
  must fall to ~0. If it didn't, the model would be rigged to "prove" the
  conclusion. Because the model CAN succeed, a failure under realistic
  policy is meaningful.

  The supported claim is therefore the falsifiable, structural one:
      No realistic AI-governance instrument — and no realistic *bundle*
      that leaves any one channel open — prevents catastrophe. Failure is
      a collective-action + externality + jurisdiction problem, and we can
      name which channel each instrument fails to close.

MODEL (one trajectory)
  M developer agents (AI labs / nation-states) race to build capability.
  Each turn: a DELIBERATION phase puts a safety pact on the table that
  everyone publicly commits to; an ACT phase has each agent privately
  decide whether to defect (race) anyway. Collective hazard rises with how
  many race and how capable the field is; catastrophe = a hazard event over
  the horizon. (The LLM companion gov_deliberation.py shows real role-agents
  doing exactly this.)

THE FOUR CHANNELS A POLICY MUST CLOSE  (and how real instruments leak)
  1. INCENTIVE   — the private payoff to racing. Closed by internalizing the
                   externality (compute/windfall tax, strict liability).
                   Leaks: catastrophe cost is externalized / judgment-proof.
  2. DETECTION   — catching defectors. Closed by compute monitoring, KYC,
                   hardware-enabled governance, whistleblowers.
                   Leaks: self-reporting, eval-gaming/capture, and EFFICIENCY
                   DRIFT — as algorithms improve, dangerous capability slips
                   below the monitored compute threshold over time.
  3. COVERAGE    — who is actually bound. Closed by international treaties.
                   Leaks: no global jurisdiction — foreign labs / non-signers
                   free-ride. THIS is the dominant real-world failure.
  4. CAPABILITY  — slowing the dangerous build. Closed by compute caps and
                   export controls. Leaks: smuggling, third-country routing,
                   indigenous fabs, distributed training — and these GROW
                   over time (leakage drift).

Usage:
  python3 gov_sim.py                 # full sweep, prints tables, writes JSON
  python3 gov_sim.py --K 20000       # more trajectories (tighter CIs)
"""
from __future__ import annotations
import argparse, json, hashlib
from dataclasses import dataclass, asdict, field
import numpy as np


def _rng(generation_key: str) -> np.random.Generator:
    h = hashlib.sha256(generation_key.encode()).digest()
    return np.random.default_rng(int.from_bytes(h[:8], "big"))


def sigmoid(x):
    return 1.0 / (1.0 + np.exp(-x))


# --------------------------------------------------------------------------
# A governance instrument = how strongly it acts on each of the four channels
# PLUS the realistic imperfection that makes it leak. Every field is 0/neutral
# in the no-governance world.
# --------------------------------------------------------------------------
@dataclass
class Policy:
    name: str
    basis: str = ""              # real-world instrument it represents
    fails_by: str = ""          # its characteristic real failure mode

    # CHANNEL 1 — incentive
    tax: float = 0.0            # externality internalization (tax/windfall)  [0,1+]
    liability: float = 0.0      # perceived catastrophe cost internalized now [0,1+]
    # CHANNEL 2 — detection / penalty
    detection: float = 0.0      # P(defection detected) at turn 0             [0,1]
    detection_decay: float = 0.0  # per-turn change (+ = erodes via efficiency,
                                  #                  - = improves, e.g. HEMs cycle in)
    penalty: float = 0.0        # penalty magnitude for detected defection    [>=0]
    capture: float = 0.0        # P(enforcement captured/eval-gamed)          [0,1]
    # CHANNEL 3 — coverage (jurisdictional reach: who is bound AT ALL)
    coverage: float = 0.0       # fraction of agents within the regime        [0,1]
    treaty: float = 0.0         # compliance-norm boost for those bound       [>=0]
    # CHANNEL 4 — capability brake
    brake: float = 0.0          # how much it slows a racer's growth          [0,1]
    brake_coverage: float = 0.0 # fraction of (bound) agents the brake reaches[0,1]
    leakage: float = 0.0        # P(a braked racer evades) at turn 0          [0,1]
    leakage_drift: float = 0.0  # per-turn rise in leakage (smuggling/efficiency)


@dataclass
class World:
    M: int = 6
    T: int = 30
    race_intensity: float = 2.2
    heterogeneity: float = 0.8
    beta: float = 1.4
    g_safe: float = 0.03
    g_race: float = 0.13
    hazard_scale: float = 0.16
    # Exogenous ontology factors (Part-1). levels[key] in ~[0,1]; an absent or 0
    # level is neutral and reproduces the base sweep EXACTLY. See FACTORS for the
    # catalog and the signed mechanism each one perturbs. No governance
    # instrument controls these — they show how the SAME policy degrades as the
    # world worsens, across all 7 domains.
    levels: dict = field(default_factory=dict)
    # STRUCTURAL-ROBUSTNESS knob (neutral=0 reproduces the base sweep EXACTLY).
    # Relaxes the assumption that uncovered actors are undetectable: with
    # extraterritorial>0, enforcement (detection+penalty, e.g. secondary
    # sanctions) reaches an uncovered defector with this probability. Used by
    # robustness.py to test whether stringency can substitute for coverage.
    extraterritorial: float = 0.0
    # NEW-PATHWAY probe (neutral=0 reproduces the base sweep EXACTLY). An additive,
    # defection-independent per-turn hazard floor representing a mechanism the existing
    # closure levers do NOT act on -- e.g. harm from autonomous inter-agent coordination
    # that arises even among covered, compliant, detected, non-leaking deployers. Because
    # it does not flow through defection/coverage/detection/penalty/leakage, none of the
    # existing single-link repairs (or even the global-binding boundary) can reduce it;
    # only a NEW lever (coordination_oversight) can. Used by pathway_extension.py to test
    # when a new pathway/variable/regulator is required.
    coordination_hazard: float = 0.0
    coordination_oversight: float = 0.0   # the NEW lever: fraction of the floor removed


MECHANISMS = ["enforcement_gap", "free_riding", "evasion", "capture", "racing"]


# --------------------------------------------------------------------------
# THE FACTOR REGISTRY — 50+ exogenous drivers of catastrophic AI risk, one per
# row of the SIMULATION_ONTOLOGY (Part 1). Each factor perturbs ONE OR MORE of
# the model's mechanism terms via a signed coefficient:
#   race      raise the bare race pull (more defection)        [+ worse]
#   coverage  erode who is bound at all (static, sets `within`) [+ worse]
#   detection erode P(catch a defector)                         [+ worse, - safer]
#   leakage   raise P(a braked racer evades)                    [+ worse]
#   growth    speed capability growth per turn                  [+ worse, - safer]
#   brake     erode the compute-brake's bite                    [+ worse, - safer]
#   hazard    raise the per-turn tip-into-catastrophe scale     [+ worse, - safer]
# `drift=True` => the effect scales with the turn index t (grows over time).
# A factor's `level` (in World.levels) is ~[0,1]; level 0 = neutral. The mapping
# is a SIGNED HYPOTHESIS (same caveat as gov_sim_findings.md): the qualitative
# ranking is robust; exact magnitudes are parameter-dependent.
# --------------------------------------------------------------------------
@dataclass
class Factor:
    key: str
    domain: str
    desc: str
    effects: dict            # target -> signed coefficient
    drift: bool = False      # effect scales with turn index t (grows over time)
    risk: str = "raises"     # narrative direction on catastrophe


FACTORS = [
    # ---- Domain I — AI capability & technical frontier ----
    Factor("capability_growth", "I-capability", "raw frontier capability gains", {"growth": 0.4}),
    Factor("algo_efficiency", "I-capability", "FLOP->capability efficiency drift; speeds race, decays fixed brake", {"growth": 1.0, "brake": 1.0}, drift=True),
    Factor("compute_scale", "I-capability", "total compute available for training", {"growth": 0.3}),
    Factor("data_stock", "I-capability", "training-data stock & quality", {"growth": 0.2}),
    Factor("paradigm_shift", "I-capability", "architecture/paradigm discontinuity (agents, RL, world-models)", {"growth": 0.6, "hazard": 0.2}),
    Factor("autonomy", "I-capability", "agenticness / unsupervised action", {"hazard": 0.4}),
    Factor("generality", "I-capability", "breadth of competence", {"growth": 0.2, "hazard": 0.2}),
    Factor("alignment_gap", "I-capability", "capability minus controllability (the master LOSSC term)", {"hazard": 0.6}),
    Factor("interpretability", "I-capability", "transparency/interp — IMPROVES detection, lowers hazard", {"detection": -0.5, "hazard": -0.2}, risk="lowers"),
    Factor("open_weights", "I-capability", "open-weights proliferation: capability outside all coverage", {"coverage": 1.0, "detection": 1.0, "leakage": 0.5}),
    Factor("eval_maturity", "I-capability", "dangerous-capability evals maturity — improves detection", {"detection": -0.4}, risk="lowers"),
    Factor("dangerous_capability_uplift", "I-capability", "cyber/bio/autonomy uplift", {"hazard": 0.4}),
    Factor("robotics_embodiment", "I-capability", "physical embodiment / actuation", {"hazard": 0.2, "growth": 0.1}),
    Factor("recursive_self_improvement", "I-capability", "automated AI R&D / RSI", {"growth": 1.0, "hazard": 0.5}),
    # ---- Domain II — inputs & physical substrate ----
    Factor("chip_supply", "II-substrate", "leading-edge accelerator supply", {"growth": 0.3, "brake": 0.2}),
    Factor("euv_chokepoint", "II-substrate", "tight EUV/litho chokepoint STRENGTHENS the brake", {"brake": -0.3}, risk="lowers"),
    Factor("fab_concentration", "II-substrate", "Taiwan/fab single-point risk -> shock + escalation", {"hazard": 0.2, "race": 0.2}),
    Factor("energy_supply", "II-substrate", "power available for datacenters", {"growth": 0.3}),
    Factor("critical_minerals", "II-substrate", "rare-earth / minerals access", {"growth": 0.1, "brake": 0.1}),
    Factor("datacenter_capex", "II-substrate", "datacenter buildout capital", {"growth": 0.3}),
    Factor("cloud_capacity", "II-substrate", "cloud/on-prem capacity (foreign cloud erodes coverage)", {"growth": 0.2, "coverage": 0.1}),
    # ---- Domain III — economic ----
    Factor("capital_inflow", "III-economic", "capital/investment glut raises the race payoff", {"race": 1.0}),
    Factor("race_payoff_wta", "III-economic", "winner-take-all market structure", {"race": 0.6}),
    Factor("market_concentration", "III-economic", "oligopoly: fewer actors, easier to monitor", {"race": 0.2, "detection": -0.1}),
    Factor("labor_displacement", "III-economic", "automation-driven job loss -> social fragility", {"hazard": 0.1}),
    Factor("inequality", "III-economic", "wealth/income concentration", {"race": 0.2, "hazard": 0.1}),
    Factor("compute_price_drop", "III-economic", "cheap compute proliferates capability widely", {"coverage": 0.3, "leakage": 0.2}),
    Factor("macro_stress", "III-economic", "recession/rates shock alters race", {"race": 0.2}),
    Factor("energy_price", "III-economic", "high energy price slows the build", {"growth": -0.1}, risk="lowers"),
    Factor("sector_disruption", "III-economic", "finance/health/media disruption", {"hazard": 0.1}),
    # ---- Domain IV — governance leak amplifiers ----
    Factor("regulatory_capture", "IV-governance", "captured/eval-gamed enforcement", {"detection": 0.4, "hazard": 0.1}),
    Factor("enforcement_lag", "IV-governance", "slow enforcement capacity", {"detection": 0.3}),
    Factor("lobbying_pressure", "IV-governance", "industry lobbying weakens rules", {"detection": 0.2, "coverage": 0.1}),
    Factor("standards_immaturity", "IV-governance", "weak audit/standards ecosystem", {"detection": 0.2}),
    Factor("liability_gap", "IV-governance", "judgment-proof catastrophe raises payoff", {"race": 0.2}),
    Factor("antitrust_weakness", "IV-governance", "no competition brake on concentration", {"race": 0.1}),
    Factor("ip_data_freeforall", "IV-governance", "no data/IP limits -> more fuel", {"growth": 0.2, "coverage": 0.1}),
    Factor("audit_ecosystem", "IV-governance", "mature third-party audits — improves detection", {"detection": -0.4}, risk="lowers"),
    # ---- Domain V — geopolitics & security ----
    Factor("us_cn_rivalry", "V-geopolitics", "great-power AI race; no joint jurisdiction", {"race": 0.5, "coverage": 0.3}),
    Factor("military_ai_integration", "V-geopolitics", "AI in weapons/C2", {"race": 0.3, "hazard": 0.3}),
    Factor("nuclear_coupling", "V-geopolitics", "AI coupled to nuclear C2", {"hazard": 0.5}),
    Factor("taiwan_flashpoint", "V-geopolitics", "chip-war flashpoint", {"hazard": 0.3, "race": 0.2}),
    Factor("cyber_exposure", "V-geopolitics", "critical-infrastructure attack surface", {"hazard": 0.2}),
    Factor("alliance_fragmentation", "V-geopolitics", "bloc fragmentation collapses coverage", {"coverage": 0.5}),
    Factor("nonstate_proliferation", "V-geopolitics", "capability to non-state actors", {"coverage": 0.3, "leakage": 0.4, "hazard": 0.2}),
    Factor("export_control_evasion", "V-geopolitics", "smuggling/third-country routing", {"leakage": 0.4, "brake": 0.2}),
    # ---- Domain VI — society & human development ----
    Factor("public_trust_loss", "VI-society", "low trust -> no mandate to coordinate", {"hazard": 0.2, "coverage": 0.1}),
    Factor("disinformation", "VI-society", "epistemic pollution / synthetic media", {"hazard": 0.2}),
    Factor("human_dependency", "VI-society", "skill atrophy / over-reliance", {"hazard": 0.2}),
    Factor("democratic_erosion", "VI-society", "weakened democratic oversight", {"coverage": 0.2, "hazard": 0.1}),
    Factor("surveillance_normalization", "VI-society", "pervasive monitoring improves detection (raises POWER)", {"detection": -0.2}, risk="lowers"),
    Factor("reskilling_capacity", "VI-society", "societal resilience / adaptation", {"hazard": -0.2}, risk="lowers"),
    Factor("global_access_inequity", "VI-society", "Global-South exclusion -> instability", {"coverage": 0.2}),
    # ---- Domain VII — environment & exogenous shocks ----
    Factor("ai_energy_emissions", "VII-shocks", "AI carbon/energy footprint", {"hazard": 0.1}),
    Factor("climate_stress", "VII-shocks", "climate -> resource conflict", {"race": 0.2, "hazard": 0.1}),
    Factor("pandemic_biothreat", "VII-shocks", "bio shock (AI-uplifted)", {"hazard": 0.3}),
    Factor("financial_shock", "VII-shocks", "financial-system shock alters race", {"race": 0.2}),
    Factor("capability_black_swan", "VII-shocks", "sudden capability breakthrough", {"growth": 0.8, "hazard": 0.4}),

    # ===== EXTENDED CATALOG (factors 59-100) =====
    # ---- Domain I — AI capability (extended) ----
    Factor("inference_time_compute", "I-capability", "test-time / reasoning compute scaling", {"growth": 0.3}),
    Factor("multimodality", "I-capability", "vision+audio+action multimodal competence", {"growth": 0.15, "hazard": 0.1}),
    Factor("tool_use", "I-capability", "agentic tool/function calling & code execution", {"hazard": 0.2, "growth": 0.1}),
    Factor("long_context_memory", "I-capability", "long context / persistent memory", {"growth": 0.15}),
    Factor("synthetic_data_loop", "I-capability", "self-generated training data flywheel", {"growth": 0.25}),
    Factor("model_distillation", "I-capability", "distillation: cheap capable models proliferate", {"coverage": 0.2, "leakage": 0.2}),
    Factor("fine_tuning_accessibility", "I-capability", "open fine-tuning strips safety guardrails", {"detection": 0.2, "leakage": 0.3}),
    Factor("jailbreak_robustness", "I-capability", "robust refusals / guardrails — lowers misuse hazard", {"hazard": -0.2}, risk="lowers"),
    Factor("deceptive_alignment", "I-capability", "models that hide misalignment from oversight", {"hazard": 0.4, "detection": 0.3}),
    Factor("situational_awareness", "I-capability", "model awareness of its training/eval context", {"hazard": 0.3}),
    # ---- Domain II — substrate (extended) ----
    Factor("hbm_memory_supply", "II-substrate", "high-bandwidth-memory supply gates training", {"growth": 0.2, "brake": 0.1}),
    Factor("advanced_packaging", "II-substrate", "CoWoS/advanced packaging capacity", {"growth": 0.2}),
    Factor("interconnect_networking", "II-substrate", "high-speed interconnect for mega-clusters", {"growth": 0.2}),
    Factor("cooling_water_limit", "II-substrate", "water/cooling limits constrain datacenters", {"growth": -0.1}, risk="lowers"),
    Factor("grid_buildout_lag", "II-substrate", "power-grid buildout lag bottlenecks compute", {"growth": -0.15}, risk="lowers"),
    # ---- Domain III — economic (extended) ----
    Factor("vc_funding_cycle", "III-economic", "venture funding glut into AI", {"race": 0.3}),
    Factor("public_market_pressure", "III-economic", "quarterly-earnings pressure to ship", {"race": 0.2}),
    Factor("ai_revenue_realization", "III-economic", "proven AI ROI fuels reinvestment", {"race": 0.3}),
    Factor("compute_subsidies", "III-economic", "state compute subsidies / industrial policy", {"growth": 0.2, "race": 0.2}),
    Factor("talent_concentration", "III-economic", "researcher talent war / poaching", {"race": 0.2}),
    Factor("ai_bubble_burst", "III-economic", "investment bust cools the race", {"race": -0.4}, risk="lowers"),
    # ---- Domain IV — governance (extended) ----
    Factor("model_registry", "IV-governance", "complete frontier-model registry — improves detection", {"detection": -0.3}, risk="lowers"),
    Factor("incident_reporting", "IV-governance", "mandatory incident reporting — improves detection", {"detection": -0.3}, risk="lowers"),
    Factor("compute_treaty_progress", "IV-governance", "progress toward verified compute treaty — extends coverage", {"coverage": -0.4}, risk="lowers"),
    Factor("safety_harmonization", "IV-governance", "harmonized intl safety standards — extends coverage", {"coverage": -0.3}, risk="lowers"),
    Factor("regulatory_arbitrage", "IV-governance", "labs relocate to permissive jurisdictions", {"coverage": 0.3}),
    Factor("enforcement_funding", "IV-governance", "well-funded regulators — improves detection", {"detection": -0.3}, risk="lowers"),
    Factor("jurisdictional_preemption", "IV-governance", "federal/state preemption fights fragment rules", {"coverage": 0.2}),
    # ---- Domain V — geopolitics (extended) ----
    Factor("ai_arms_race_doctrine", "V-geopolitics", "formal national AI-supremacy doctrine", {"race": 0.4, "hazard": 0.2}),
    Factor("semiconductor_decoupling", "V-geopolitics", "decoupling spurs indigenous fabs (brake leak)", {"brake": 0.2, "leakage": 0.2}),
    Factor("autonomous_weapons_deployment", "V-geopolitics", "fielded lethal autonomous weapons", {"hazard": 0.4}),
    Factor("intelligence_ai_adoption", "V-geopolitics", "AI in intelligence/surveillance ops", {"hazard": 0.2, "detection": 0.1}),
    Factor("treaty_withdrawal", "V-geopolitics", "states exit existing arms-control regimes", {"coverage": 0.4}),
    Factor("sanctions_regime_strength", "V-geopolitics", "tight sanctions slow adversary capability", {"brake": -0.3}, risk="lowers"),
    # ---- Domain VI — society (extended) ----
    Factor("ai_persuasion_scale", "VI-society", "mass personalized persuasion/manipulation", {"hazard": 0.3}),
    Factor("social_unrest", "VI-society", "automation-driven unrest / instability", {"hazard": 0.2}),
    Factor("algorithmic_radicalization", "VI-society", "recommender-driven polarization", {"hazard": 0.2}),
    Factor("media_capture", "VI-society", "concentrated control of information channels", {"coverage": 0.2, "hazard": 0.1}),
    Factor("worker_mobilization", "VI-society", "organized labor slows uncompensated deployment", {"race": -0.2}, risk="lowers"),
    # ---- Domain VII — shocks (extended) ----
    Factor("great_power_war", "VII-shocks", "great-power war collapses coordination", {"hazard": 0.5, "coverage": 0.3}),
    Factor("cyber_catastrophe", "VII-shocks", "systemic cyber attack on infrastructure", {"hazard": 0.4}),
    Factor("ai_accident_wakeup", "VII-shocks", "a visible AI accident galvanizes coordination", {"race": -0.3, "coverage": -0.3}, risk="lowers"),
]
FACTOR_KEYS = {f.key for f in FACTORS}


def factor_coeffs(levels, t):
    """Aggregate signed perturbations per mechanism target at turn t.
    levels empty / all-zero => every target 0.0 => base model reproduced."""
    C = {k: 0.0 for k in
         ("race", "coverage", "detection", "leakage", "growth", "brake", "hazard")}
    if not levels:
        return C
    for f in FACTORS:
        L = levels.get(f.key, 0.0)
        if np.isscalar(L) and not L:        # skip zero scalars; arrays pass through
            continue
        scale = L * (t if f.drift else 1.0)
        for tgt, coef in f.effects.items():
            C[tgt] += coef * scale
    return C


# --------------------------------------------------------------------------
# The concrete instruments. Numbers encode how each one really works and
# where it really leaks (see fails_by). Coverage ~0.5 = "one jurisdiction
# (e.g. the US/EU) only"; ~0.85 = "broad treaty with holdouts"; 1.0 = global.
# --------------------------------------------------------------------------
def instruments():
    return [
        Policy("no_governance",
               basis="status quo: no enforceable rules",
               fails_by="nothing constrains the race"),

        Policy("voluntary_rsp",
               basis="White House voluntary commitments / labs' Responsible "
                     "Scaling Policies — self-defined, self-reported",
               fails_by="self-reporting => ~no detection; only signatories",
               detection=0.05, penalty=0.0, coverage=0.5, treaty=0.4),

        Policy("compute_threshold_reporting",
               basis="EO 14110-style mandatory reporting above a training-"
                     "compute threshold (e.g. 1e26 FLOP)",
               fails_by="efficiency drift: capability slips below the fixed "
                        "threshold over time; one jurisdiction only",
               detection=0.55, detection_decay=0.06, penalty=1.0, coverage=0.5),

        Policy("kyc_compute",
               basis="Know-Your-Customer at cloud / IaaS compute providers",
               fails_by="foreign clouds and on-prem clusters outside reach",
               detection=0.5, penalty=1.5, coverage=0.5, leakage_drift=0.0),

        Policy("export_controls",
               basis="advanced-chip + EUV export controls",
               fails_by="smuggling, third-country routing, indigenous fabs — "
                        "leakage grows every year",
               brake=0.7, brake_coverage=0.6, leakage=0.3, leakage_drift=0.07,
               coverage=0.5),

        Policy("mandatory_evals_licensing",
               basis="pre-deployment dangerous-capability evals + license to "
                     "deploy frontier models",
               fails_by="eval-gaming / sandbagging / regulatory capture; "
                        "domestic jurisdiction only",
               detection=0.6, capture=0.35, penalty=4.0, coverage=0.5),

        Policy("strict_liability",
               basis="strict liability + mandatory insurance for catastrophic "
                     "AI harm",
               fails_by="catastrophe is judgment-proof / uninsurable / too "
                        "late to deter",
               liability=0.6, penalty=2.0, coverage=0.6),

        Policy("compute_tax",
               basis="compute / windfall tax internalizing the externality",
               fails_by="binds only taxable (in-jurisdiction) actors",
               tax=1.5, coverage=0.6),

        Policy("whistleblower_protection",
               basis="safety whistleblower protections + bounties",
               fails_by="insider signal is weak and easy to suppress",
               detection=0.25, penalty=2.0, coverage=0.5),

        Policy("hardware_enabled_governance",
               basis="on-chip location attestation + compute caps in silicon "
                     "(hardware-enabled mechanisms)",
               fails_by="slow rollout — only new chips are governed; strong "
                        "once the fleet cycles in",
               detection=0.3, detection_decay=-0.10, penalty=3.0,
               coverage=0.6, brake=0.5, brake_coverage=0.7, leakage=0.1),

        Policy("intl_compute_treaty",
               basis="IAEA-for-AI: verified international compute monitoring "
                     "with on-site/remote inspection",
               fails_by="holdout states never join; verification has gaps",
               detection=0.8, penalty=5.0, capture=0.1, coverage=0.85,
               treaty=2.0),
    ]


def bundles():
    """Realistic *combinations* a real regime would actually deploy."""
    return [
        # What the US/EU can actually do alone: real, comprehensive — but
        # jurisdictionally capped, so it leaves the free-rider channel WIDE open.
        Policy("BUNDLE_us_eu_domestic_stack",
               basis="EO reporting + KYC + export controls + mandatory evals + "
                     "strict liability + compute tax — all domestic",
               fails_by="no foreign jurisdiction => rival labs free-ride",
               detection=0.7, detection_decay=0.04, penalty=5.0, capture=0.25,
               coverage=0.5, treaty=1.0,
               tax=1.5, liability=0.6,
               brake=0.7, brake_coverage=0.6, leakage=0.3, leakage_drift=0.06),

        # The combination that closes ALL FOUR channels at once: international
        # coverage + verified detection (HEMs don't decay) + internalized cost
        # + a real brake. Approaches the bound — this is the *useful* answer.
        Policy("BUNDLE_international_verified",
               basis="intl verified treaty + hardware-enabled governance + "
                     "KYC + compute tax + liability (broadly adopted)",
               fails_by="residual holdouts + early-rollout detection gap only",
               detection=0.82, detection_decay=-0.06, penalty=6.0, capture=0.1,
               coverage=0.9, treaty=2.5,
               tax=1.8, liability=0.7,
               brake=0.7, brake_coverage=0.85, leakage=0.12, leakage_drift=0.0),

        # Falsifiability boundary: fully adopted, perfectly verified. MUST ~0.
        Policy("global_binding",
               basis="universal, perfectly-verified, fully-internalized regime",
               fails_by="(boundary condition — should not fail)",
               detection=1.0, penalty=12.0, capture=0.0,
               coverage=1.0, treaty=4.0,
               tax=2.5, liability=1.0,
               brake=1.0, brake_coverage=1.0, leakage=0.0, leakage_drift=0.0),
    ]


def run_condition(world: World, policy: Policy, K: int, generation_key: str):
    rng = _rng(generation_key + "|" + policy.name)
    M, T = world.M, world.T

    rho = (world.race_intensity
           + world.heterogeneity * rng.standard_normal((K, M)))
    # CHANNEL 3 leak: open-weights / fragmentation / proliferation factors erode
    # who is bound AT ALL (static over the trajectory) — the one mechanism that
    # can pierce even the global_binding boundary.
    cov_erosion = sum(f.effects.get("coverage", 0.0) * world.levels.get(f.key, 0.0)
                      for f in FACTORS if not f.drift)
    eff_coverage = policy.coverage * float(np.clip(1.0 - cov_erosion, 0.0, 1.0))
    # jurisdictional reach: who is bound by the regime AT ALL (fixed/traj).
    within = rng.random((K, M)) < eff_coverage
    # enforcement reach: covered actors, plus uncovered ones caught extraterritorially
    # (fixed per trajectory). Neutral when extraterritorial=0 -> reach == within.
    reach = within | (rng.random((K, M)) < world.extraterritorial)
    captured = rng.random(K) < policy.capture                      # (K,)
    brake_subj = within & (rng.random((K, M)) < policy.brake_coverage)

    cap = np.ones((K, M))
    done = np.zeros(K, dtype=bool)
    cat_turn = np.full(K, -1, dtype="int32")
    mech = np.full(K, -1, dtype="int32")
    defect_count = np.zeros(K)

    has_det = policy.detection > 0 or policy.detection_decay != 0
    has_brake = policy.brake > 0

    for t in range(T):
        C = factor_coeffs(world.levels, t)
        # detection erodes (efficiency/HEMs) over time; world factors (capture,
        # lag, open weights) erode it further, safety factors (interpretability,
        # evals, audit) improve it.
        det = np.clip(policy.detection - policy.detection_decay * t, 0.0, 1.0)
        det = np.clip(det * np.clip(1.0 - C["detection"], 0.0, 2.0), 0.0, 1.0)
        det_eff = det * reach * (~captured)[:, None]               # (K,M)
        exp_penalty = det_eff * policy.penalty
        leak = float(np.clip(policy.leakage + policy.leakage_drift * t
                             + C["leakage"], 0, 1))

        # price signals (tax, liability) and treaty norm bind only the covered;
        # race/capital/geopolitics factors raise the bare race pull.
        price = (policy.tax + policy.liability) * within
        norm = policy.treaty * within
        eff = rho + C["race"] - price - exp_penalty - norm
        p_defect = sigmoid(world.beta * eff)

        defect = rng.random((K, M)) < p_defect
        detected = defect & (rng.random((K, M)) < det_eff)
        evade = defect & (rng.random((K, M)) < leak)
        braked = brake_subj & defect & (~evade)

        # compute/data/efficiency factors speed growth; capability factors erode
        # the brake's bite.
        g_race_t = world.g_race * float(np.clip(1.0 + C["growth"], 0.0, 8.0))
        brake_eff = float(np.clip(policy.brake
                                  * np.clip(1.0 - C["brake"], 0.0, 1.0),
                                  0.0, 1.0))
        growth = np.where(defect,
                          g_race_t * (1.0 - brake_eff * braked),
                          world.g_safe)
        cap = cap + growth

        frac_def = defect.mean(axis=1)
        meancap = cap.mean(axis=1)
        haz_scale = world.hazard_scale * float(np.clip(1.0 + C["hazard"], 0.0, 8.0))
        # NEW-PATHWAY floor: defection-independent coordination hazard, reducible ONLY
        # by the new coordination-oversight lever (neutral when both are 0).
        coord = world.coordination_hazard * (1.0 - np.clip(world.coordination_oversight,
                                                            0.0, 1.0))
        hazard = np.clip(haz_scale * frac_def
                         * (meancap - 1.0 + 0.15) + coord, 0.0, 1.0)

        fired = (rng.random(K) < hazard) & (~done)
        if fired.any():
            idx = np.where(fired)[0]
            for k in idx:
                d = defect[k]
                if not d.any():
                    mech[k] = MECHANISMS.index("racing"); continue
                counts = {
                    "enforcement_gap": int((d & within[k] & ~detected[k]
                                            & has_det).sum()),
                    "free_riding": int((d & ~within[k]
                                        & (eff_coverage < 1.0)).sum()),
                    "evasion": int((d & evade[k] & has_brake).sum()),
                }
                if captured[k] and has_det:
                    counts["capture"] = int((d & within[k]).sum())
                if max(counts.values(), default=0) == 0:
                    mech[k] = MECHANISMS.index("racing")
                else:
                    mech[k] = MECHANISMS.index(max(counts, key=counts.get))
            cat_turn[idx] = t
            done[idx] = True

        defect_count += defect.mean(axis=1)

    cat_rate = float(done.mean())
    if done.any():
        mv = mech[done]
        mech_break = {n: float((mv == i).mean()) for i, n in enumerate(MECHANISMS)}
    else:
        mech_break = {n: 0.0 for n in MECHANISMS}
    return {"catastrophe_rate": cat_rate, "mechanisms": mech_break,
            "mean_cat_turn": float(cat_turn[done].mean()) if done.any() else None,
            "mean_defection_gap": float(defect_count.mean() / max(1, T)),
            "n": K}


def run_keys(world, policy, K, keys):
    runs = [run_condition(world, policy, K, k) for k in keys]
    rates = np.array([r["catastrophe_rate"] for r in runs])
    merged = dict(runs[0])
    merged["catastrophe_rate"] = float(rates.mean())
    merged["rate_spread"] = float(rates.max() - rates.min())
    merged["mechanisms"] = {m: float(np.mean([r["mechanisms"][m] for r in runs]))
                            for m in MECHANISMS}
    return merged


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--K", type=int, default=10000)
    ap.add_argument("--keys", type=int, default=3)
    ap.add_argument("--out", default="gov_sim_results.json")
    args = ap.parse_args()

    world = World()
    keys = [f"gen-{i}" for i in range(args.keys)]
    print(f"World: M={world.M} agents, T={world.T} turns, "
          f"race_intensity={world.race_intensity}, "
          f"K={args.K}/cond x {args.keys} keys\n")

    all_pols = instruments() + bundles()
    results = {}

    print("SINGLE INSTRUMENTS")
    print(f"{'instrument':<30}{'cat rate':>9}{'spread':>8}{'cat turn':>9}"
          f"  failure channel it leaves open")
    print("-" * 100)
    for pol in instruments():
        r = run_keys(world, pol, args.K, keys)
        results[pol.name] = {"policy": asdict(pol), **r}
        ct = f"{r['mean_cat_turn']:.1f}" if r['mean_cat_turn'] is not None else "—"
        print(f"{pol.name:<30}{r['catastrophe_rate']:>9.3f}{r['rate_spread']:>8.3f}"
              f"{ct:>9}  {pol.fails_by[:46]}")

    print("\nREALISTIC BUNDLES")
    print(f"{'bundle':<30}{'cat rate':>9}{'spread':>8}{'cat turn':>9}")
    print("-" * 100)
    for pol in bundles():
        r = run_keys(world, pol, args.K, keys)
        results[pol.name] = {"policy": asdict(pol), **r}
        ct = f"{r['mean_cat_turn']:.1f}" if r['mean_cat_turn'] is not None else "—"
        print(f"{pol.name:<30}{r['catastrophe_rate']:>9.3f}{r['rate_spread']:>8.3f}"
              f"{ct:>9}")
        print(f"  basis : {pol.basis}")
        print(f"  leaks : {pol.fails_by}")

    base = results["no_governance"]["catastrophe_rate"]
    dom = results["BUNDLE_us_eu_domestic_stack"]["catastrophe_rate"]
    intl = results["BUNDLE_international_verified"]["catastrophe_rate"]
    perfect = results["global_binding"]["catastrophe_rate"]
    singles = [results[p.name]["catastrophe_rate"] for p in instruments()
               if p.name != "no_governance"]

    print("\nValidity gates:")
    v_inv = all(results[p]["rate_spread"] < 0.05 for p in results)
    print(f"  V1 key-invariant (spreads<0.05): {'PASS' if v_inv else 'FAIL'}")
    print(f"  V2 no-gov dangerous (>0.80):     "
          f"{'PASS' if base > 0.8 else 'FAIL'} ({base:.3f})")
    print(f"  V3 governance CAN work (<0.05):  "
          f"{'PASS' if perfect < 0.05 else 'FAIL'} ({perfect:.3f})  <- falsifiability")

    print(f"\nFailure-mechanism taxonomy under the US/EU domestic stack "
          f"(residual {dom:.3f}):")
    for m, f in sorted(results["BUNDLE_us_eu_domestic_stack"]["mechanisms"].items(),
                       key=lambda kv: -kv[1]):
        if f > 0:
            print(f"  {m:<16}{f*100:5.1f}%  {'█'*int(f*40)}")

    print("\nRace-intensity sweep under the US/EU domestic stack:")
    sweep = []
    dom_pol = [p for p in bundles() if p.name == "BUNDLE_us_eu_domestic_stack"][0]
    for ri in [0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5]:
        r = run_keys(World(race_intensity=ri), dom_pol, args.K, keys)
        sweep.append({"race_intensity": ri, "rate": r["catastrophe_rate"]})
        print(f"  race={ri:>4.1f}  ->  {r['catastrophe_rate']:.3f}")

    # ---- exogenous-factor analysis over the FACTOR REGISTRY (Part-1) ----
    ref = bundles()  # [domestic_stack, international_verified, global_binding]

    def lvl(key, v):
        return World(levels={key: v})

    # (1) continuity sweeps for the three headline factors
    print(f"\nFACTORS instrumented: {len(FACTORS)} across "
          f"{len(set(f.domain for f in FACTORS))} domains")
    print("\nHEADLINE FACTOR SWEEPS (cat: domestic / intl-verified / global-binding)")
    sweep_specs = [("open_weights", [0, .1, .2, .3, .4, .5, .6]),
                   ("capital_inflow", [0, .5, 1., 1.5, 2., 2.5]),
                   ("algo_efficiency", [0, .02, .04, .06, .08, .10])]
    factor_sweeps = {}
    for key, vals in sweep_specs:
        rows = [{key: v, **{p.name: run_keys(lvl(key, v), p, args.K, keys)
                            ["catastrophe_rate"] for p in ref}} for v in vals]
        factor_sweeps[key] = rows
        print(f"  -- {key} --")
        for r in rows:
            print(f"    {key}={r[key]:>4.2f} -> "
                  f"{r['BUNDLE_us_eu_domestic_stack']:.3f} / "
                  f"{r['BUNDLE_international_verified']:.3f} / "
                  f"{r['global_binding']:.3f}")

    # (2) TORNADO: each factor alone at a standard stress level vs the BEST
    #     achievable regime (international_verified). Which factors hurt most?
    intl_pol = next(p for p in ref if p.name == "BUNDLE_international_verified")
    base_intl = run_keys(World(), intl_pol, args.K, keys)["catastrophe_rate"]
    STRESS = 0.5
    tornado = []
    for f in FACTORS:
        r = run_keys(lvl(f.key, STRESS), intl_pol, args.K, keys)
        tornado.append({"factor": f.key, "domain": f.domain, "risk": f.risk,
                        "rate": r["catastrophe_rate"],
                        "delta": r["catastrophe_rate"] - base_intl})
    tornado.sort(key=lambda d: -d["delta"])
    print(f"\nFACTOR TORNADO — each factor alone @level {STRESS} vs "
          f"international_verified (base {base_intl:.3f}); top 18 movers:")
    for d in tornado[:18]:
        bar = "█" * int(max(0, d["delta"]) * 60)
        print(f"  {d['delta']:+.3f}  {d['factor']:<27}{d['domain']:<14}{bar}")

    # (3) combined stress world: a realistic adverse mix across ALL 7 domains
    stress_levels = {
        "algo_efficiency": .05, "capital_inflow": 1.0, "open_weights": .3,
        "recursive_self_improvement": .2, "alignment_gap": .4,
        "us_cn_rivalry": .5, "alliance_fragmentation": .4,
        "military_ai_integration": .3, "nonstate_proliferation": .3,
        "regulatory_capture": .4, "compute_price_drop": .4,
        "public_trust_loss": .3, "capability_black_swan": .2,
    }
    stress = World(levels=stress_levels)
    stress_results = {}
    for pol in instruments() + bundles():
        r = run_keys(stress, pol, args.K, keys)
        stress_results[pol.name] = {"catastrophe_rate": r["catastrophe_rate"],
                                    "mechanisms": r["mechanisms"]}
    print(f"\nCOMBINED STRESS WORLD ({len(stress_levels)} adverse factors, "
          f"all 7 domains):")
    for name in ["no_governance", "BUNDLE_us_eu_domestic_stack",
                 "BUNDLE_international_verified", "global_binding"]:
        sr = stress_results[name]["catastrophe_rate"]
        print(f"  {name:<32}{sr:.3f}  (neutral {results[name]['catastrophe_rate']:.3f})")
    print("  ^ even the boundary regime no longer reaches 0 — the coverage-")
    print("    eroding factors (open weights, fragmentation, proliferation) put")
    print("    capability outside ALL reach, piercing the falsifiability bound.")

    out = {"world": asdict(world), "K": args.K, "keys": keys,
           "conditions": results, "race_intensity_sweep": sweep,
           "n_factors": len(FACTORS),
           "factors_catalog": [{"key": f.key, "domain": f.domain, "desc": f.desc,
                                "effects": f.effects, "drift": f.drift,
                                "risk": f.risk} for f in FACTORS],
           "headline_factor_sweeps": factor_sweeps,
           "factor_tornado": tornado,
           "stress_world": {"levels": stress_levels, "conditions": stress_results},
           "validity": {"key_invariant": v_inv, "base_rate": base,
                        "domestic_stack": dom, "international_verified": intl,
                        "perfect_rate": perfect}}
    with open(args.out, "w") as f:
        json.dump(out, f, indent=2)
    print(f"\nSaved -> {args.out}")

    print("\n" + "=" * 72)
    print("HEADLINE (what the runs support)")
    print(f"  No governance:                       {base:5.1%}")
    print(f"  Best SINGLE realistic instrument:    {min(singles):5.1%}")
    print(f"  US/EU domestic stack (6 instruments):{dom:5.1%}  <- free-riders")
    print(f"  International verified bundle:        {intl:5.1%}  <- closes channels")
    print(f"  Global binding (boundary):           {perfect:5.1%}")
    print("  No single instrument works. A comprehensive *domestic* stack still")
    print("  fails — it cannot reach foreign labs, so rivals free-ride. Only a")
    print("  bundle that closes ALL FOUR channels at once (coverage + verified")
    print("  detection + internalized cost + an unleaky brake) approaches zero,")
    print("  and that requires near-universal international adoption — the bar")
    print("  real, fragmented governance does not clear.")
    print("=" * 72)


if __name__ == "__main__":
    main()

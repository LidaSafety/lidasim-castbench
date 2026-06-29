# Cast annotation codebook

Assign exactly one allowed value per field unless a field says 'one or more'. Code from the provided text only; do not look up the author labels. When uncertain, pick the closest value and add a note.

## Actor subsets (one or more)

A1 frontier lab; A2 compute/cloud; A3 chips/supply-chain; A4 regulator; A5 evaluator/safety-institute; A6 model hub/platform; A7 open-source/open-weight; A8 foreign state/lab; A9 downstream deployer; A10 critical-infrastructure/affected-public

## measure_category (one)
- capability_evaluation
- licensing_certification
- monitoring_auditing
- incident_reporting
- compute_governance
- release_access_control
- model_weight_security
- containment_tooluse
- international_coordination
- liability_penalties
- transparency_documentation
- resilience_fallback

## catastrophe_family (one)

- misuse = deliberate harmful use
- loss_of_control = model escapes oversight
- systemic = cascading societal/infrastructure failure
- geopolitical = interstate conflict

## intended_pathway (one or more)

- foreign_free_riding = decisive actor outside jurisdiction
- enforcement_gap = rule exists but violations unobserved/unpunished
- capability_leakage = capability moves from covered to uncovered actor
- open_proliferation = weights released/copied beyond revocable control
- governance_lag = rules calibrated to old capability; new capability outruns them
- rivalry_acceleration = distrust makes restraint non-credible; actors race

## binding_level (one)
- voluntary
- standard
- regulation
- treaty
- company_policy

## closure_link / cast_variable (the single link the measure most depends on; one)

- coverage = who is bound at all
- verification = detecting violations
- enforcement = consequences/penalty/liability
- timeliness = keeping pace over time
- containment = stopping capability/weights from spreading
- rivalry = race pressure
- resilience = human/system fallback

## variable_update direction (for the action benchmark)

For each variable that the action changes, give +1 (increases), -1 (decreases), or 0 (unchanged): coverage, verification, enforcement, timeliness, containment, leakage, rivalry, resilience.

## evidence_strength / uncertainty
- high / medium / low

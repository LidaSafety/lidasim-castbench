# Pathway prediction — codebook for human accuracy check

For each row, read the event summary + source excerpt, decide whether the `predicted_pathway` is correct (Y/N). If N, give the correct pathway. Judge from the event and these definitions only; do not consult author labels.

- **foreign_free_riding**: the decisive actor operates outside the regulating jurisdiction, so a domestic rule cannot bind it.
- **enforcement_gap**: a violation is observable but no actor holds authority to impose consequences.
- **capability_leakage**: a capability held by a covered actor is transferred to an uncovered actor and cannot be recalled.
- **open_proliferation**: a capability is released publicly and copied/mirrored so revocation cannot reach the copies.
- **governance_lag**: the hazard changes faster than the evaluate-and-respond cycle, so the response is too late.
- **rivalry_acceleration**: actors cannot verify reciprocal restraint, so each accelerates and cooperation collapses.
- **systemic_dependency**: many actors depend on one shared provider/component with no fallback, so a fault cascades.

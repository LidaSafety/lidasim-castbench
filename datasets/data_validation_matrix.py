#!/usr/bin/env python3
"""data_validation_matrix.py -- the released data-to-agent validation registry for
GPSBench. Machine-readable spec: for each system component, the real-data source it
draws on, what it predicts, the independent validator it is scored against, the
temporal split, the evidence tier, and its status. This is a SPECIFICATION, not
results: 'pilot' rows are validated on real data in the GPS pilot; 'target' rows
are specified with their data source and released as the benchmark (not yet run).
No fabricated numbers. Emits data_validation_matrix.json.
"""
import os, json

HERE = os.path.dirname(os.path.abspath(__file__))

# tier 1 (gold) ... tier 6 (never gold)
TIERS = {
 1: "official vote / law / regulation / inquiry / enforcement / admin statistics",
 2: "government survey / patent / trade / labor / incident database",
 3: "independent academic dataset with documented coding",
 4: "company filing / lobbying report / testimony",
 5: "reputable media report",
 6: "LLM-generated label (never gold; candidate needing external validation)",
}

# component: (derived_from, predicts, validated_against, split, tier, status)
MATRIX = {
 "actor_extraction":      ("bills, hearings, filings, incidents", "named actors + role class", "explicit source mentions", "document holdout", 1, "pilot"),
 "adoption_outcome":      ("pre-cutoff political/public state", "pass/fail/stage", "Congress.gov status; 48 real decisions", "policy-family/temporal", 1, "pilot"),
 "public_agent":          ("polls (Pew, AIPI), incidents", "policy support/concern", "later polling", "temporal", 1, "pilot_partial"),
 "failure_pathway":       ("proposal + actor responses + incidents", "governance mechanism", "official inquiries; AIID", "domain/temporal", 1, "pilot"),
 "bottleneck":            ("full causal chain", "coverage/verification/enforcement/...", "inquiry/audit finding", "case holdout", 1, "pilot_contested"),
 "world_state_transition":("actor actions + current state", "next-period jobs/opinion", "observed 2022-25 history", "hindcast", 2, "pilot"),
 "stakeholder_retrieval": ("proposal + economic graph", "who gains/loses", "inquiries; impact analyses", "policy-stakeholder", 1, "pilot"),
 "legislator_agent":      ("sponsorship, votes, district", "cosponsor/support/vote", "actual roll-call action", "temporal bill-family", 1, "target"),
 "committee_agent":       ("committee histories", "hearing/report/delay", "committee timeline + dates", "temporal committee", 1, "target"),
 "executive_agent":       ("administration state, statements", "sign/veto/oppose/order", "actual executive action", "administration/time", 1, "target"),
 "regulator_agent":       ("Federal Register, authority, incidents", "rulemaking/inspect/enforce", "Fed. Register + enforcement records", "temporal agency", 1, "target"),
 "company_agent":         ("SEC EDGAR, LDA lobbying", "support/comply/relocate/redesign", "later filings + lobbying + operations", "company-policy holdout", 4, "target"),
 "business_adopter":      ("Census BTOS", "AI adoption, workflow change", "later BTOS periods", "future period/industry", 2, "target"),
 "worker_agent":          ("occupation, wage, exposure (OEWS/O*NET)", "employment/mobility/retraining", "QCEW; QWI/J2J", "region-industry-time", 2, "target"),
 "foreign_government":    ("trade, capability, alliances, policy", "cooperate/evade/retaliate/subsidize", "later trade + policy actions", "country-policy holdout", 2, "target"),
 "adversarial_actor":     ("historical incidents, vulnerabilities", "attack/theft/evasion/target", "later incident records (VERIS, KEV)", "incident-family", 2, "target"),
 "supply_chain_model":    ("BEA/OECD input-output, trade networks", "affected industries + countries", "observed trade/output effects", "shock/industry", 2, "target"),
 "employment_transition": ("AI adoption + policy shock", "jobs/wages", "QCEW; QWI (event study)", "event-study", 2, "target"),
 "productivity_transition":("AI use + investment", "output/hour, MFP", "BLS/BEA/OECD/EU-KLEMS", "industry-year", 2, "target"),
 "innovation_transition": ("policy, R&D, compute", "patents/publications", "USPTO PatentsView/AIPD; OpenAlex", "technology-time", 2, "target"),
 "price_transition":      ("input exposure + policy shock", "consumer/producer prices", "BLS CPI/PPI; BEA I-O", "sector-time", 2, "target"),
 "safety_transition":     ("deployment + controls", "incident probability/severity", "AIID/OECD AIM/NHTSA/FDA", "incident-time", 2, "target"),
 "repair_ranking":        ("bottleneck + candidate revisions", "best targeted repair", "successful amendment / official recommendation", "policy-family", 1, "target"),
 "end_to_end_simulator":  ("initial state + proposal", "adoption/implementation/consequences", "full historical episode", "held-out episode", 1, "target"),
}


def main():
    rows = []
    for comp, (src, pred, val, split, tier, status) in MATRIX.items():
        rows.append({"component": comp, "derived_from": src, "predicts": pred,
                     "validated_against": val, "split": split, "tier": tier, "status": status})
    pilot = [r for r in rows if r["status"].startswith("pilot")]
    out = {"principle": "every agent has a real-data source + an independent validator; "
           "every world-state variable an observed historical target; every proposal a real "
           "database entry; every failure a documented event",
           "tiers": TIERS, "n_components": len(rows),
           "n_pilot_validated": len(pilot), "n_benchmark_target": len(rows) - len(pilot),
           "note": "specification, not results; pilot=validated on real data now, target=released benchmark",
           "matrix": rows}
    json.dump(out, open(os.path.join(HERE, "data_validation_matrix.json"), "w"), indent=2)
    print(f"components: {len(rows)}  pilot-validated: {len(pilot)}  benchmark-target: {len(rows)-len(pilot)}")
    for r in rows:
        print(f"  [{r['status']:15s}] tier{r['tier']} {r['component']:24s} <- {r['validated_against']}")
    print("Saved -> data_validation_matrix.json")


if __name__ == "__main__":
    main()

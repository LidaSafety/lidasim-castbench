#!/usr/bin/env python3
"""governance_failure_library.py -- the Governance Failure Mechanism Library (GFL).

Catastrophe datasets (EM-DAT, UCDP, COW, GTD, AIID, NHTSA, FDA, WHO) record the
catastrophe, its precursors, or its consequences -- but NONE connect
policy -> actors -> implementation -> governance failure -> catastrophe. GPS-Bench
does not use them as labels (that would overclaim causal prediction of rare events).
Instead the GFL catalogues, from REAL documented failures and their OFFICIAL
inquiries, the recurring *governance failure mechanisms* -- mapped to Cast's closure
links (coverage / verification / enforcement / timeliness / containment / resilience).
GPS then asks "does this proposal create the same mechanism?" not "will it cause the
same catastrophe?".

Every entry is a real event with a real inquiry citation; the event->mechanism mapping
is drawn from the inquiry's own findings but marked human_verified=false (candidate for
review) per the crosswalk convention. No fabricated events, no fabricated inquiries.
Emits governance_failure_library.json.
"""
import os, json

HERE = os.path.dirname(os.path.abspath(__file__))
CLOSURE = ["coverage", "verification", "enforcement", "timeliness", "containment", "resilience"]

# event, domain, year, mechanism (closure links), repair, official inquiry, human_verified
LIBRARY = [
 {"event": "Boeing 737 MAX (MCAS)", "domain": "aviation", "year": 2019,
  "mechanism": ["verification", "enforcement"],
  "failure": "delegated certification (ODA) let a single-sensor MCAS through without independent review",
  "repair": "independent certification review; ODA reform; MCAS redesign",
  "inquiry": "US House Transportation & Infrastructure Committee, Final Report on the 737 MAX (2020); NTSB/JATR",
  "human_verified": False},
 {"event": "COVID-19 response", "domain": "public health", "year": 2020,
  "mechanism": ["timeliness", "coverage"],
  "failure": "delayed detection, surveillance gaps and weak international reporting/coordination",
  "repair": "early genomic surveillance; IHR reform; standing response capacity",
  "inquiry": "national COVID commissions (e.g., US 'Lessons from the COVID War', 2023); IPPPR (WHO)",
  "human_verified": False},
 {"event": "Colonial Pipeline ransomware", "domain": "cyber / critical infrastructure", "year": 2021,
  "mechanism": ["containment", "resilience"],
  "failure": "no network segmentation / MFA; single compromised credential halted fuel supply",
  "repair": "TSA pipeline security directives; mandatory MFA, segmentation, incident reporting",
  "inquiry": "GAO cyber reports; TSA Security Directive Pipeline-2021-01/02",
  "human_verified": False},
 {"event": "Global Financial Crisis", "domain": "finance", "year": 2008,
  "mechanism": ["coverage", "enforcement"],
  "failure": "regulatory arbitrage and excess leverage in shadow-banking outside the perimeter",
  "repair": "Basel III capital/liquidity; Dodd-Frank stress tests; expanded perimeter",
  "inquiry": "Financial Crisis Inquiry Commission Report (2011)",
  "human_verified": False},
 {"event": "AI deepfake election robocall", "domain": "AI / elections", "year": 2024,
  "mechanism": ["verification"],
  "failure": "no provenance/verification of synthetic media before wide distribution",
  "repair": "content provenance (C2PA); platform labeling; caller-ID authentication; liability",
  "inquiry": "FCC enforcement action & ruling on AI-voice robocalls (2024); NH AG investigation",
  "human_verified": False},
 {"event": "Dutch childcare benefits (toeslagenaffaire)", "domain": "algorithmic governance", "year": 2019,
  "mechanism": ["verification", "resilience"],
  "failure": "opaque risk-scoring, no recourse; wrongful fraud labels at scale",
  "repair": "algorithm register; human review; recourse rights",
  "inquiry": "Dutch Parliamentary inquiry 'Ongekend onrecht' (2020)",
  "human_verified": False},
 {"event": "Robodebt automated welfare recovery", "domain": "algorithmic welfare", "year": 2019,
  "mechanism": ["coverage", "enforcement"],
  "failure": "unlawful income-averaging automated debt assessment without legal basis",
  "repair": "scheme abolished; debts refunded; legal-basis requirement",
  "inquiry": "Royal Commission into the Robodebt Scheme (Australia, 2023)",
  "human_verified": False},
 {"event": "Post Office Horizon", "domain": "software / justice", "year": 2019,
  "mechanism": ["verification"],
  "failure": "no independent verification of accounting-software errors; convictions on faulty data",
  "repair": "convictions overturned; statutory inquiry; disclosure duties",
  "inquiry": "Post Office Horizon IT Inquiry (UK, ongoing since 2020)",
  "human_verified": False},
 {"event": "Fukushima Daiichi", "domain": "nuclear", "year": 2011,
  "mechanism": ["containment", "resilience"],
  "failure": "regulatory capture; inadequate tsunami/backup provisioning",
  "repair": "independent regulator (NRA); revised siting/backup standards",
  "inquiry": "National Diet Fukushima Nuclear Accident Independent Investigation (NAIIC, 2012)",
  "human_verified": False},
 {"event": "Facebook / Cambridge Analytica", "domain": "data / privacy", "year": 2018,
  "mechanism": ["enforcement"],
  "failure": "unenforced limits on third-party data sharing / consent",
  "repair": "FTC $5B order + privacy program; GDPR enforcement",
  "inquiry": "US FTC settlement (2019); UK ICO investigation",
  "human_verified": False},
]


def match(links_at_risk):
    """Given the closure links a proposal is weak on, return GFL mechanisms it matches.
    This is the intended use: flag plausible escalation *mechanisms*, not predict a catastrophe."""
    at = set(links_at_risk)
    out = []
    for e in LIBRARY:
        shared = at & set(e["mechanism"])
        if shared:
            out.append({"event": e["event"], "shared_mechanism": sorted(shared),
                        "repair": e["repair"], "inquiry": e["inquiry"]})
    return out


def main():
    by_mech = {c: 0 for c in CLOSURE}
    for e in LIBRARY:
        for m in e["mechanism"]:
            by_mech[m] += 1
    out = {"name": "Governance Failure Mechanism Library (GFL)",
           "purpose": "catalogue recurring governance failure MECHANISMS from real "
                      "inquiry-documented failures; match proposals to mechanisms, "
                      "NOT predict catastrophes; each event has an official inquiry",
           "closure_links": CLOSURE, "n_entries": len(LIBRARY),
           "mechanism_distribution": by_mech, "library": LIBRARY}
    json.dump(out, open(os.path.join(HERE, "governance_failure_library.json"), "w"), indent=2)
    print(f"GFL entries: {len(LIBRARY)}  mechanism distribution: {by_mech}")
    print("\nexample match -- a proposal weak on verification+enforcement matches:")
    for m in match(["verification", "enforcement"]):
        print(f"   {m['event']:34s} via {m['shared_mechanism']}")
    print("Saved -> governance_failure_library.json")


if __name__ == "__main__":
    main()

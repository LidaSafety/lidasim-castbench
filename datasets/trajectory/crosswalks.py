#!/usr/bin/env python3
"""trajectory/crosswalks.py -- the CROSSWALK REGISTRY. The hardest part of the
flagship experiment is not downloading data, it is aligning classification
systems (bill text -> NAICS/CPI/PPI/HS, company -> assignee/entity, SOC -> NAICS,
CPC -> NAICS, HS -> BEA). This module fixes (a) the set of required crosswalks and
(b) the per-mapping record schema, and provides a loader that reads a real,
human-verifiable crosswalk file if present and otherwise returns nothing.

No mapping is fabricated here: an LLM-proposed mapping is a CANDIDATE (human_verified
= false) and must never be used as final gold without rule-based or manual review.
Emits trajectory_crosswalks.json (the required-crosswalk manifest, no rows).
"""
import os, json, csv

HERE = os.path.dirname(os.path.abspath(__file__))

# required crosswalks: (from -> to) : method note
REQUIRED = {
 "bill_to_naics":    {"from": "bill provision", "to": "NAICS industry",
                      "method": "rule + manual for major provisions"},
 "bill_to_cpi":      {"from": "bill provision", "to": "CPI item category",
                      "method": "documented policy->consumer-category map"},
 "bill_to_ppi":      {"from": "bill provision", "to": "PPI industry/commodity series",
                      "method": "NAICS-anchored series selection"},
 "bill_to_hs":       {"from": "bill provision", "to": "HS6 product",
                      "method": "policy-specific HS concordance (not all electronics)"},
 "company_to_assignee": {"from": "company name", "to": "PatentsView assignee_id",
                      "method": "normalized name + subsidiaries + SEC CIK + location + manual"},
 "company_to_safety_entity": {"from": "company name", "to": "AIID/NHTSA/FDA entity",
                      "method": "normalized name + device/product code + manual"},
 "soc_to_naics":     {"from": "SOC/O*NET occupation", "to": "NAICS industry",
                      "method": "official BLS SOC-industry matrix"},
 "cpc_to_naics":     {"from": "CPC technology", "to": "NAICS industry",
                      "method": "USPTO/OECD CPC-industry concordance"},
 "hs_to_bea":        {"from": "HS product", "to": "NAICS/BEA industry",
                      "method": "Census HS-NAICS + BEA industry bridge"},
}

# every crosswalk row MUST carry these fields (provenance + verification)
MAPPING_SCHEMA = ["source_code", "target_code", "confidence", "mapping_method",
                  "evidence", "human_verified"]


def load_crosswalk(name, path=None):
    """Read a real crosswalk CSV (columns = MAPPING_SCHEMA) if present.
    Returns (rows, present). Rows lacking human_verified are flagged, not trusted."""
    if name not in REQUIRED:
        raise KeyError(f"unknown crosswalk {name}; known: {list(REQUIRED)}")
    path = path or os.environ.get(f"XWALK_{name.upper()}",
                                  os.path.join(HERE, "crosswalk_data", f"{name}.csv"))
    if not os.path.exists(path):
        return [], False
    rows = []
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            missing = [c for c in MAPPING_SCHEMA if c not in r]
            if missing:
                raise ValueError(f"{name}: row missing required fields {missing}")
            r["human_verified"] = str(r["human_verified"]).lower() in ("1", "true", "yes")
            rows.append(r)
    return rows, True


def audit():
    """Report which required crosswalks have a verified file present (none by default)."""
    status = {}
    for name in REQUIRED:
        rows, present = load_crosswalk(name)
        verified = sum(1 for r in rows if r.get("human_verified"))
        status[name] = {"present": present, "rows": len(rows), "human_verified": verified}
    return status


def main():
    st = audit()
    json.dump({"required": REQUIRED, "mapping_schema": MAPPING_SCHEMA, "status": st,
               "note": "manifest + schema only; LLM-proposed mappings are candidates "
                       "(human_verified=false), never final gold without review"},
              open(os.path.join(HERE, "trajectory_crosswalks.json"), "w"), indent=2)
    print(f"required crosswalks: {len(REQUIRED)}")
    for name, spec in REQUIRED.items():
        s = st[name]
        print(f"  {name:26s} {spec['from']} -> {spec['to']:26s} "
              f"[{'present' if s['present'] else 'MISSING'}, verified {s['human_verified']}/{s['rows']}]")
    print("Saved -> trajectory_crosswalks.json  (manifest, no fabricated mappings)")


if __name__ == "__main__":
    main()

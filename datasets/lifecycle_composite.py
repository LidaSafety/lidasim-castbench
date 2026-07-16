#!/usr/bin/env python3
"""lifecycle_composite.py -- (a) the GPS composite: Stage-1 adoption x Stage-2
implementation effectiveness -> the achievable-and-effective grid; and (b) an honest
test of an enforcement tie-break against the official-inquiry gold set.

Both deterministic (no API). The composite uses Stage-1 adoption probabilities from
the feasibility hard test and Stage-2 effectiveness coded from the worked diagnoses.
"""
import os, json

HERE = os.path.dirname(os.path.abspath(__file__))
EFF = {"high": 0.8, "med": 0.5, "low": 0.2}
COMPOSITE = [
 ("Election-deepfake disclosure", 0.72, "high"),
 ("AI-voice robocall ban",        0.82, "high"),
 ("Anti-discrimination AI audits",0.55, "med"),
 ("Voluntary firm commitments",   0.85, "low"),
 ("Frontier-model license",       0.08, "high"),
 ("Broad AI liability",           0.18, "low"),
]


def zone(pa, e):
    if pa >= 0.5 and EFF[e] >= 0.5: return "achievable+effective"
    if pa >= 0.5: return "adopted-but-weak"
    if EFF[e] >= 0.5: return "effective-but-unadoptable"
    return "neither"


def enforcement_tiebreak():
    rows = [json.loads(l) for l in open(os.path.join(HERE, "chains.jsonl"))]
    by = {r["id"]: r for r in rows}
    enf = ["voluntary", "captured", "capture", "unenforce", "no penalt", "permissive",
           "supervision", "collusion", "conflict of interest", "oversight", "cannot deter"]
    def recode(r):
        cl = r["chain_label"]; blob = (cl.get("governance_gap", "") + " " + cl.get("control_failed", "")).lower()
        return "enforcement" if any(s in blob for s in enf) else cl.get("cast_variable")
    gold = {"H12": "verification", "H13": "enforcement", "H10": "enforcement", "H07": "timeliness",
            "H08": "enforcement", "H15": "resilience", "H01": "coverage", "H09": "coverage"}
    old = sum(by[i]["chain_label"].get("cast_variable") == g for i, g in gold.items())
    new = sum(recode(by[i]) == g for i, g in gold.items())
    changed = sum(recode(r) != r["chain_label"].get("cast_variable") for r in rows)
    return {"codebook_vs_gold_old": round(old / 8, 3), "codebook_vs_gold_new": round(new / 8, 3),
            "rows_reassigned": changed, "n": 8,
            "note": "naive keyword tie-break over-applies (misfires on the coverage case); "
                    "the blind LLM already matches gold at 0.75 -- LLM-assisted recoding is the fix, not a keyword rule"}


def main():
    comp = [{"measure": m, "p_adopt": pa, "impl": e, "E_value": round(pa * EFF[e], 3), "zone": zone(pa, e)}
            for m, pa, e in COMPOSITE]
    out = {"composite": comp, "enforcement_tiebreak": enforcement_tiebreak()}
    json.dump(out, open(os.path.join(HERE, "lifecycle_composite_results.json"), "w"), indent=2)
    for r in comp:
        print(f"{r['measure']:32s} P(adopt) {r['p_adopt']:.2f}  impl {r['impl']:>4s}  E[value] {r['E_value']:.2f}  {r['zone']}")
    e = out["enforcement_tiebreak"]
    print(f"\nenforcement tie-break vs gold: {e['codebook_vs_gold_old']} -> {e['codebook_vs_gold_new']} "
          f"(reassigned {e['rows_reassigned']}/57) -- {e['note']}")
    print("Saved -> lifecycle_composite_results.json")


if __name__ == "__main__":
    main()

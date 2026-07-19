#!/usr/bin/env python3
"""stage3_backtest.py -- SCAFFOLD for the Stage-3 societal-outcome backtest
(GPS-Bench Phase 4). This is the evaluation HARNESS only: it defines the case
schema and the scoring metrics for comparing GPS's predicted societal
consequences against OBSERVED historical changes. It ships with NO real cases and
produces NO backtest result---the real cases must be built from the external
outcome datasets (BTOS, QCEW, BLS/OECD productivity, USPTO AIPD, BLS/BEA prices,
VERIS/NHTSA/MAUDE incidents; see paper/gpsbench_outline.md). The example cases
below are clearly-labelled SCHEMA DEMONSTRATIONS with placeholder values, used
only to exercise the metric code---never cite them as results.

Design (per the recommended empirical protocol):
  observed AI adoption / policy shock -> observed outcome change (via DiD / event
  study / synthetic control on a real dataset) -> compare with GPS's predicted
  direction, affected stakeholder, time horizon, and ordinal magnitude.
"""
import os, json

HERE = os.path.dirname(os.path.abspath(__file__))
MAG = ["negligible", "small", "moderate", "large"]      # ordinal magnitude bins
DIR = ["-", "0", "+"]                                    # outcome direction
CASES_FILE = os.environ.get("STAGE3_CASES", os.path.join(HERE, "stage3_backtest_cases.json"))

# ---- case schema (one dict per historical consequence case) ----
# {
#   "unit": "state-industry-quarter", "intervention": "...", "date": "YYYYQn",
#   "pre_quarters": 8, "post_quarters": 8, "comparison": "matched low-adoption units",
#   "identification": "difference-in-differences",   # or event-study / synthetic-control
#   "gps": {"outcome": "employment", "direction": "-", "stakeholder": "entry-level workers",
#           "horizon": "1-2y", "magnitude": "small"},
#   "observed": {"outcome": "employment", "direction": "-", "stakeholders": ["entry-level workers"],
#                "magnitude": "small", "source": "QCEW", "estimate": "-2.1% (DiD, p<0.05)"}
# }

# SCHEMA DEMONSTRATION ONLY -- placeholder values, NOT a real backtest.
DEMO_CASES = [
 {"unit": "us-industry-quarter", "intervention": "AI adoption (customer service)", "date": "DEMO",
  "identification": "difference-in-differences",
  "gps": {"outcome": "employment", "direction": "-", "stakeholder": "entry-level workers",
          "horizon": "1-2y", "magnitude": "small"},
  "observed": {"outcome": "employment", "direction": "-", "stakeholders": ["entry-level workers"],
               "magnitude": "small", "source": "PLACEHOLDER", "estimate": "PLACEHOLDER"}},
 {"unit": "us-industry-year", "intervention": "compute/chip export controls", "date": "DEMO",
  "identification": "event-study",
  "gps": {"outcome": "AI patents", "direction": "+", "stakeholder": "domestic labs",
          "horizon": "2-4y", "magnitude": "moderate"},
  "observed": {"outcome": "AI patents", "direction": "0", "stakeholders": ["domestic labs"],
               "magnitude": "negligible", "source": "PLACEHOLDER", "estimate": "PLACEHOLDER"}},
]


def load_cases():
    if os.path.exists(CASES_FILE):
        return json.load(open(CASES_FILE)), False
    return DEMO_CASES, True


def score(cases):
    n = len(cases)
    dir_hit = out_hit = stake_num = stake_den = 0
    mag_err = 0
    e2e_hit = 0
    for c in cases:
        g, o = c["gps"], c["observed"]
        d_ok = (g["direction"] == o["direction"])
        o_ok = (g["outcome"].lower() == o["outcome"].lower())
        # stakeholder recall: is GPS's predicted stakeholder in the observed set?
        obs_st = [s.lower() for s in o.get("stakeholders", [])]
        s_ok = any(g.get("stakeholder", "").lower() in s or s in g.get("stakeholder", "").lower() for s in obs_st)
        stake_num += int(s_ok); stake_den += 1
        # ordinal magnitude error (|bins apart|)
        me = abs(MAG.index(g["magnitude"]) - MAG.index(o["magnitude"])) if g.get("magnitude") in MAG and o.get("magnitude") in MAG else None
        if me is not None:
            mag_err += me
        dir_hit += int(d_ok); out_hit += int(o_ok)
        e2e_hit += int(d_ok and o_ok and s_ok and (me == 0))
    return {
        "n": n,
        "direction_accuracy": round(dir_hit / n, 3) if n else None,
        "outcome_match": round(out_hit / n, 3) if n else None,
        "stakeholder_recall": round(stake_num / stake_den, 3) if stake_den else None,
        "mean_magnitude_bins_off": round(mag_err / n, 3) if n else None,
        "end_to_end_case_accuracy": round(e2e_hit / n, 3) if n else None,
        # NOTE: also report macro-F1 over outcome categories and Spearman rank
        # correlation for impact ranking once >1 case per outcome exists.
    }


def main():
    cases, is_demo = load_cases()
    res = score(cases)
    print("=" * 66)
    if is_demo:
        print("  SCHEMA DEMONSTRATION -- placeholder cases, NOT a real backtest.")
        print("  Populate stage3_backtest_cases.json from the outcome datasets")
        print("  (BTOS/QCEW/productivity/AIPD/prices/VERIS/NHTSA/MAUDE).")
    print("=" * 66)
    for k, v in res.items():
        print(f"  {k}: {v}")
    out_path = os.path.join(HERE, "stage3_backtest_results.json")
    json.dump({"is_demo": is_demo, "metrics": res,
               "note": "harness only; demo=placeholder schema, not results"}, open(out_path, "w"), indent=2)
    print(f"Saved -> {os.path.basename(out_path)} (demo={is_demo})")


if __name__ == "__main__":
    main()

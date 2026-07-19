#!/usr/bin/env python3
"""congress_backtest.py -- SCAFFOLD for the GPSBench v1 adoption/decision benchmark
on REAL legislative proposals (mostly introduced, not enacted). This is the
evaluation HARNESS only: it defines the per-bill schema and the scoring metrics.
It ships with NO real outcomes or predictions and produces NO backtest result ---
the bill text, status, stakeholders, and GPS predictions must be pulled/coded from
Congress.gov, GovInfo, and committee sites (see paper/gpsbench_outline.md sec.12).
Nothing here is fabricated: the seed rows carry only the bill identifiers the user
provided (name / number / chamber / source); every predictive and outcome field is
left null and must be populated before scoring.

Adoption label (final status): passed / failed / withdrawn / vetoed / never_voted
/ amended / weakened. Coarse direction: enacted vs. not.
"""
import os, json

HERE = os.path.dirname(os.path.abspath(__file__))
STATUS = ["passed", "failed", "withdrawn", "vetoed", "never_voted", "amended", "weakened"]
CASES_FILE = os.environ.get("CONGRESS_CASES", os.path.join(HERE, "congress_backtest_cases.json"))

# Seed AI-bill identifiers (from the provided sources). status/pred are NULL on
# purpose: fill them from Congress.gov/GovInfo, do not guess here.
SEED = [
 {"bill": "Workforce for AI Trust Act", "id": "H.R.9334", "chamber": "House",
  "source": "GovInfo BILLS-119hr9334ih", "status": None, "gps_prob": None, "gps_status": None},
 {"bill": "AI Labeling Act", "id": "S.4915", "chamber": "Senate",
  "source": "GovInfo BILLS-119s4915is", "status": None, "gps_prob": None, "gps_status": None},
 {"bill": "Future of AI Innovation Act", "id": "S.3952", "chamber": "Senate",
  "source": "GovInfo BILLS-119s3952is", "status": None, "gps_prob": None, "gps_status": None},
 {"bill": "AWARE Act", "id": "H.R.5360", "chamber": "House",
  "source": "Congress.gov 119th HR5360", "status": None, "gps_prob": None, "gps_status": None},
 {"bill": "AI Security and Innovation Act", "id": None, "chamber": "House",
  "source": "House Science Committee", "status": None, "gps_prob": None, "gps_status": None},
 {"bill": "AI Flaw Reporting and Security Enhancement Act", "id": None, "chamber": "House",
  "source": "House Science Committee", "status": None, "gps_prob": None, "gps_status": None},
 {"bill": "AI-Ready Federal Data Guidelines Act", "id": None, "chamber": "House",
  "source": "House Science Committee", "status": None, "gps_prob": None, "gps_status": None},
 {"bill": "CREATE AI Act", "id": None, "chamber": "House",
  "source": "House Science Committee", "status": None, "gps_prob": None, "gps_status": None},
 {"bill": "LIFT AI Act", "id": None, "chamber": "House",
  "source": "House Science Committee", "status": None, "gps_prob": None, "gps_status": None},
 {"bill": "Protecting Consumers from Deceptive AI Act", "id": None, "chamber": "House",
  "source": "House Science Committee", "status": None, "gps_prob": None, "gps_status": None},
]


def load_cases():
    if os.path.exists(CASES_FILE):
        return json.load(open(CASES_FILE)), False
    return SEED, True


def enacted(s):
    return s in ("passed", "amended", "weakened")  # became law in some form


def score(cases):
    scored = [c for c in cases if c.get("status") and c.get("gps_status")]
    if not scored:
        return {"scorable": 0, "note": "no case has both an observed status and a GPS prediction yet"}
    n = len(scored)
    exact = sum(c["gps_status"] == c["status"] for c in scored)
    dir_hit = sum(enacted(c["gps_status"]) == enacted(c["status"]) for c in scored)
    # Brier on the enacted/not probability, where gps_prob is available
    probs = [(c["gps_prob"], int(enacted(c["status"]))) for c in scored if isinstance(c.get("gps_prob"), (int, float))]
    brier = round(sum((p - y) ** 2 for p, y in probs) / len(probs), 3) if probs else None
    return {"scorable": n,
            "exact_status_accuracy": round(exact / n, 3),
            "enacted_vs_not_accuracy": round(dir_hit / n, 3),
            "brier_on_enactment": brier}


def main():
    cases, is_seed = load_cases()
    res = score(cases)
    print("=" * 64)
    if is_seed:
        print("  SCAFFOLD -- seed bill identifiers only; NO outcomes or predictions.")
        print("  Populate congress_backtest_cases.json from Congress.gov/GovInfo:")
        print("  add each bill's final status, stakeholders, and GPS prediction.")
    print("=" * 64)
    print(f"  seeded/loaded cases: {len(cases)}")
    for k, v in res.items():
        print(f"  {k}: {v}")
    json.dump({"is_seed": is_seed, "n_cases": len(cases), "metrics": res,
               "note": "harness only; seed=identifiers, not results"},
              open(os.path.join(HERE, "congress_backtest_results.json"), "w"), indent=2)
    print("Saved -> congress_backtest_results.json")


if __name__ == "__main__":
    main()

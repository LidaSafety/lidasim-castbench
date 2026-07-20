#!/usr/bin/env python3
"""congress_backtest.py -- the GPSBench v1 adoption/decision benchmark on REAL
legislative proposals. The proposal set + real outcomes are now built from the
Congress.gov API by `congress_fetch.py` and stored in `gtb_proposal_register.json`
(97 real AI-governance bills across the 118th-119th Congresses, with each bill's
real latest-action status). This harness loads that register, maps status to an
adoption label, and scores GPS's adoption predictions against the real outcomes.

Real now: the proposals and their outcomes. Still to attach: GPS's per-bill
prediction (`gps_prob`, `gps_status`) -- 0 bills are scored until predictions are
generated. Nothing is fabricated: no prediction is invented, and the earlier
placeholder seed bill-IDs (which were wrong -- e.g. H.R.9334/118 is the Steel
Modernization Act, not an AI bill) have been removed in favor of verified bills.
"""
import os, json

HERE = os.path.dirname(os.path.abspath(__file__))
REGISTER = os.environ.get("GTB_REGISTER", os.path.join(HERE, "gtb_proposal_register.json"))
PREDICTIONS = os.environ.get("CONGRESS_PREDICTIONS", os.path.join(HERE, "congress_predictions.json"))

# Congress latest-action status -> coarse enacted/not adoption label
ENACTED_STATUSES = {"enacted"}


def load_register():
    if not os.path.exists(REGISTER):
        return [], {}
    d = json.load(open(REGISTER))
    return d.get("bills", []), d.get("status_distribution", {})


def load_predictions():
    """Optional {bill_key: {gps_prob, gps_status}} where bill_key = 'congress-type-number'."""
    if os.path.exists(PREDICTIONS):
        return json.load(open(PREDICTIONS))
    return {}


def bill_key(b):
    return f"{b['congress']}-{b['type']}-{b['number']}"


def enacted(status):
    return status in ENACTED_STATUSES


def score(bills, preds):
    scored = []
    for b in bills:
        p = preds.get(bill_key(b))
        if p and p.get("gps_status"):
            scored.append((b, p))
    if not scored:
        return {"scorable": 0,
                "note": f"register has {len(bills)} real bills with real status; "
                        "attach GPS predictions (congress_predictions.json) to score"}
    n = len(scored)
    dir_hit = sum(enacted(p["gps_status"]) == enacted(b["status"]) for b, p in scored)
    probs = [(p["gps_prob"], int(enacted(b["status"]))) for b, p in scored
             if isinstance(p.get("gps_prob"), (int, float))]
    brier = round(sum((pr - y) ** 2 for pr, y in probs) / len(probs), 3) if probs else None
    return {"scorable": n,
            "enacted_vs_not_accuracy": round(dir_hit / n, 3),
            "brier_on_enactment": brier}


def main():
    bills, dist = load_register()
    preds = load_predictions()
    res = score(bills, preds)
    print("=" * 66)
    if not bills:
        print("  NO REGISTER -- run `python congress_fetch.py` (needs the API key).")
    elif res["scorable"] == 0:
        print("  REAL REGISTER LOADED, predictions pending.")
        print(f"  {len(bills)} real AI bills; status: {dist}")
        print("  Attach GPS predictions -> congress_predictions.json to score.")
    print("=" * 66)
    print(f"  real bills: {len(bills)}  status distribution: {dist}")
    for k, v in res.items():
        print(f"  {k}: {v}")
    json.dump({"n_real_bills": len(bills), "status_distribution": dist,
               "n_predictions": len(preds), "metrics": res,
               "note": "proposals + outcomes are real (Congress.gov); GPS predictions "
                       "attached separately; no fabricated predictions"},
              open(os.path.join(HERE, "congress_backtest_results.json"), "w"), indent=2)
    print("Saved -> congress_backtest_results.json")


if __name__ == "__main__":
    main()

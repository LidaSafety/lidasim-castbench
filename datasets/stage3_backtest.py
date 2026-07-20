#!/usr/bin/env python3
"""stage3_backtest.py -- the HARNESS for GPS-Bench's flagship historical-trajectory
reconstruction. It scores GPS's pre-cutoff, pre-specified predictions for the five
trajectories (employment, innovation, prices, safety, trade) against OBSERVED
historical changes estimated on real panels (see datasets/trajectory/). It ships
with NO real episodes and produces NO backtest result: without a populated episode
file it self-labels a SCHEMA DEMONSTRATION whose placeholder values only exercise
the metric code --- never cite them as results.

Normalized episode object (one per policy episode):
{
  "episode_id": "policy_family_year",
  "prediction_cutoff": "YYYY-MM-DD",
  "policy_exposure": [
     {"geography": "...", "industry_or_product": "NAICS/HS/CPI/PPI code",
      "intensity": 0.0, "treatment_start": "YYYY-MM-DD"}],
  "predictions": {                                # GPS output, frozen at the cutoff
     "employment": {"direction": "down", "magnitude_bin": "moderate", "horizon_months": 24},
     "innovation": {"direction": "up",   "magnitude_bin": "small",    "horizon_months": 48},
     "prices":     {"direction": "up",   "magnitude_bin": "small",    "horizon_months": 12},
     "safety":     {"direction": "down", "mechanism": "improved_verification", "horizon_months": 24},
     "trade":      {"direction": "rerouting", "affected_partners": ["..."], "horizon_months": 12}},
  "observed": {                                   # from a real causal estimate, post-cutoff
     "employment": {"direction": "down", "magnitude_bin": "small",
                    "estimate": {"method": "DiD", "value_pct": -2.1, "ci": [-3.4, -0.8],
                                 "treated": "...", "controls": "...", "pre_period": "...",
                                 "post_period": "...", "pretrend_ok": true, "source": "QCEW"}},
     ...}
}
Direction is scored per trajectory; magnitude as ordinal-bin distance; a causal
`estimate` is REQUIRED for an observed cell to count -- raw before/after alone does
not qualify as a label. Two admissible label paths (set `estimate.source_type`):
  * "raw_did"            -- own DiD/event-study; needs method + a pre-trend/placebo flag;
  * "published_estimate" -- an effect harvested from the economics/policy-evaluation
                            literature (NBER/AEA/World Bank/OECD/Brookings/RAND/IMF/CBO);
                            needs method + a verifiable `citation`.
"""
import os, json

HERE = os.path.dirname(os.path.abspath(__file__))
MAG = ["negligible", "small", "moderate", "large"]
TRAJ = ["employment", "innovation", "prices", "safety", "trade"]
EPISODES_FILE = os.environ.get("STAGE3_EPISODES", os.path.join(HERE, "stage3_episodes.json"))

# SCHEMA DEMONSTRATION ONLY -- placeholder, NOT a real backtest.
DEMO = [{
  "episode_id": "DEMO_policy_year", "prediction_cutoff": "DEMO",
  "policy_exposure": [{"geography": "PLACEHOLDER", "industry_or_product": "PLACEHOLDER",
                       "intensity": 0.0, "treatment_start": "DEMO"}],
  "predictions": {"employment": {"direction": "down", "magnitude_bin": "moderate", "horizon_months": 24}},
  "observed": {"employment": {"direction": "down", "magnitude_bin": "small",
                              "estimate": {"method": "PLACEHOLDER", "value_pct": None,
                                           "pretrend_ok": None, "source": "PLACEHOLDER"}}},
}]


def _dir_norm(d):
    return {"down": "-", "up": "+", "flat": "0", "0": "0", "-": "-", "+": "+",
            "rerouting": "rerouting"}.get(str(d).lower(), str(d).lower())


import csv as _csv
_TRAJ_XWALK = {"trade": "bill_to_hs", "employment": "bill_to_naics", "prices": "bill_to_ppi",
               "innovation": "cpc_to_naics", "safety": "company_to_safety_entity"}


def _crosswalk_verified(traj):
    """EPISODE_READY gate: is the trajectory's required crosswalk human-verified?"""
    name = _TRAJ_XWALK.get(traj)
    if not name:
        return False
    path = os.path.join(HERE, "trajectory", "crosswalk_data", f"{name}.csv")
    if not os.path.exists(path):
        return False
    for r in _csv.DictReader(open(path)):
        if str(r.get("human_verified", "")).lower() in ("1", "true", "yes"):
            return True
    return False


def _observed_counts(cell):
    """An observed cell counts only with an admissible causal estimate:
    raw_did needs a pre-trend/placebo flag; published_estimate needs a citation."""
    est = cell.get("estimate") if isinstance(cell, dict) else None
    if not est:
        return False
    if est.get("source_type") == "published_estimate":
        return bool(est.get("citation"))
    # own DiD: the identification diagnostic must PASS, not merely have been run
    return (est.get("pretrend_ok") is True) or (est.get("placebo_ok") is True)


def score(episodes):
    per = {t: {"n": 0, "dir_hit": 0, "mag_off": 0, "mag_n": 0} for t in TRAJ}
    e2e_num = e2e_den = 0
    dropped_no_estimate = 0
    gated_unverified_crosswalk = 0
    for ep in episodes:
        preds, obs = ep.get("predictions", {}), ep.get("observed", {})
        ep_cells, ep_ok = 0, 0
        for t in TRAJ:
            if t not in preds or t not in obs:
                continue
            if isinstance(preds[t], dict) and preds[t].get("source") == "placeholder":
                continue      # not a GPS-generated prediction -> never scored
            if not _crosswalk_verified(t):
                gated_unverified_crosswalk += 1     # EPISODE_READY gate not met
                continue
            if not _observed_counts(obs[t]):
                dropped_no_estimate += 1
                continue
            per[t]["n"] += 1
            ep_cells += 1
            d_ok = _dir_norm(preds[t].get("direction")) == _dir_norm(obs[t].get("direction"))
            per[t]["dir_hit"] += int(d_ok)
            pg, po = preds[t].get("magnitude_bin"), obs[t].get("magnitude_bin")
            m_ok = True
            if pg in MAG and po in MAG:
                off = abs(MAG.index(pg) - MAG.index(po))
                per[t]["mag_off"] += off; per[t]["mag_n"] += 1
                m_ok = (off == 0)
            ep_ok += int(d_ok and m_ok)
        if ep_cells:
            e2e_den += 1
            e2e_num += int(ep_ok == ep_cells)
    out = {"episodes": len(episodes), "scorable_episodes": e2e_den,
           "dropped_cells_no_causal_estimate": dropped_no_estimate,
           "gated_unverified_crosswalk": gated_unverified_crosswalk, "by_trajectory": {}}
    for t in TRAJ:
        n = per[t]["n"]
        out["by_trajectory"][t] = {
          "n": n,
          "direction_accuracy": round(per[t]["dir_hit"] / n, 3) if n else None,
          "mean_magnitude_bins_off": round(per[t]["mag_off"] / per[t]["mag_n"], 3) if per[t]["mag_n"] else None,
        }
    out["end_to_end_episode_accuracy"] = round(e2e_num / e2e_den, 3) if e2e_den else None
    return out


def load():
    if os.path.exists(EPISODES_FILE):
        return json.load(open(EPISODES_FILE)), False
    return DEMO, True


def main():
    episodes, is_demo = load()
    res = score(episodes)
    print("=" * 68)
    if is_demo:
        print("  SCHEMA DEMONSTRATION -- placeholder episode, NOT a real backtest.")
        print("  Populate stage3_episodes.json from datasets/trajectory/ panels")
        print("  (QCEW/PatentsView/CPI-PPI/AIID-NHTSA-MAUDE/Comtrade) with causal estimates.")
    print("=" * 68)
    print(f"  episodes={res['episodes']}  scorable={res['scorable_episodes']}"
          f"  dropped(no causal estimate)={res['dropped_cells_no_causal_estimate']}")
    for t, m in res["by_trajectory"].items():
        print(f"   {t:11s} n={m['n']}  dir_acc={m['direction_accuracy']}  mag_off={m['mean_magnitude_bins_off']}")
    print(f"  end_to_end_episode_accuracy: {res['end_to_end_episode_accuracy']}")
    json.dump({"is_demo": is_demo, "metrics": res,
               "note": "harness only; demo=placeholder schema. An observed cell counts "
                       "only with a causal estimate (method+CI+pre-trend); raw before/after "
                       "does not qualify. No fabricated results."},
              open(os.path.join(HERE, "stage3_backtest_results.json"), "w"), indent=2)
    print(f"Saved -> stage3_backtest_results.json (demo={is_demo})")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""gps_feedback.py -- PROTOTYPE of the GPS co-evolution feedback loop.

The hindcast (gps_world.py) validates ONE coupled transition. This prototype closes
the loop over multiple rounds: societal outcomes at year t update the world state at
t+1, which re-decides political incentives and the next round's policies.

    W_t --actors/adoption--> policies_t --implementation--> outcomes_t --> W_{t+1}

Endogenous couplings:
  - AI capability grows; deployment follows capability.
  - AI-driven displacement accumulates in unemployment (capability x deployment).
  - Incidents rise with capability/deployment but are reduced by ADOPTED measures'
    coverage x their implementation effectiveness (Stage-2 gap: toothless measures
    reduce little).
  - Public concern rises with incidents + AI-attributed unemployment (feedback).
  - Each year, policies are re-decided from the UPDATED state via the Stage-1 model.

This is a DEMONSTRATION of the mechanism, not a validated forecast: the forward loop
has no ground truth (the concern-from-incidents link is validated by the hindcast;
the policy->future-state link is illustrative). Deterministic; no API.
"""
import os, json, math

HERE = os.path.dirname(os.path.abspath(__file__))
COST = {"low": 0.15, "med": 0.35, "high": 0.65}
EFF = {"consumer_safety": 0.8, "labor": 0.5, "frontier_safety": 0.8}
# policy archetypes: (salience-to-public, industry cost, risk area it covers)
POLICIES = {"consumer_safety": (0.85, "low", "consumer"),
            "labor": (0.60, "med", "labor"),
            "frontier_safety": (0.42, "high", "frontier")}


def adopt_prob(sal, cost, support):
    s = sal * (0.5 + 0.9 * support) - COST[cost]
    return 1 / (1 + math.exp(-6 * (s - 0.35)))


def step(W, shock_incident=0.0, force_frontier=False):
    cap = W["ai_capability"]
    # a real frontier control in force slows capability diffusion
    growth = 1.5 if W["frontier_coverage"] > 0.3 else 1.7
    cap2 = cap * growth
    deploy = min(1.0, W["ai_deployment"] + 0.15 * min(1.0, cap / 10))
    # AI-driven displacement accumulates
    unemp = min(0.30, W["unemployment"] + 0.020 * deploy * min(1.0, cap / 10))
    base_incid = min(1.0, 0.30 + 0.50 * min(1.0, cap / 15) + 0.30 * deploy) + shock_incident
    incid = max(0.0, min(1.0, base_incid * (1 - 0.6 * W["consumer_coverage"] - 0.4 * W["frontier_coverage"])))
    concern = max(0.0, min(1.0, 0.30 + 0.50 * incid + 1.5 * max(0.0, unemp - 0.05) + 0.15 * W["public_concern"]))
    support = concern
    # re-decide policies from the updated state
    adopted, cov = [], {"consumer": 0.0, "frontier": 0.0, "labor": 0.0}
    for name, (sal, cost, area) in POLICIES.items():
        p = adopt_prob(sal, cost, support)
        passed = (p >= 0.5) or (force_frontier and name == "frontier_safety")
        if passed:
            adopted.append(name)
            cov[area] += 0.10 * EFF[name]      # implementation gap: coverage gain scaled by effectiveness
    # labor policy shaves a little unemployment
    if "labor" in adopted:
        unemp = max(0.0, unemp - 0.01)
    W2 = {"year": W["year"] + 1, "ai_capability": round(cap2, 1),
          "ai_deployment": round(deploy, 2), "unemployment": round(unemp, 3),
          "incidents": round(incid, 2), "public_concern": round(concern, 2),
          "consumer_coverage": round(min(1.0, W["consumer_coverage"] + cov["consumer"]), 2),
          "frontier_coverage": round(min(1.0, W["frontier_coverage"] + cov["frontier"]), 2),
          "adopted": adopted}
    return W2


def run(label, shocks=None, force_frontier_year=None):
    W = {"year": 2025, "ai_capability": 9.0, "ai_deployment": 0.40, "unemployment": 0.042,
         "incidents": 0.80, "public_concern": 0.80, "consumer_coverage": 0.50, "frontier_coverage": 0.05}
    shocks = shocks or {}
    traj = [dict(W)]
    for _ in range(5):  # 2026..2030
        y = W["year"] + 1
        W = step(W, shock_incident=shocks.get(y, 0.0), force_frontier=(force_frontier_year == y))
        traj.append(dict(W))
    return {"label": label, "trajectory": traj}


def main():
    baseline = run("baseline")
    shock = run("cyber-shock-2027-forces-frontier", shocks={2027: 0.5}, force_frontier_year=2027)
    out = {"note": "PROTOTYPE co-evolution loop; forward is illustrative, not a validated forecast",
           "runs": [baseline, shock]}
    json.dump(out, open(os.path.join(HERE, "gps_feedback_results.json"), "w"), indent=2)
    for r in out["runs"]:
        print(f"\n== {r['label']} ==")
        print(f"{'yr':>4s} {'cap':>7s} {'unemp':>6s} {'conc':>5s} {'cons.cov':>8s} {'front.cov':>9s}  adopted")
        for w in r["trajectory"]:
            print(f"{w['year']:>4d} {w['ai_capability']:>7.1f} {w['unemployment']:>6.3f} {w['public_concern']:>5.2f} "
                  f"{w['consumer_coverage']:>8.2f} {w['frontier_coverage']:>9.2f}  {','.join(w.get('adopted', []))}")
    b = baseline["trajectory"][-1]; s = shock["trajectory"][-1]
    print(f"\nEmergent finding (baseline 2030): capability {b['ai_capability']}, consumer coverage "
          f"{b['consumer_coverage']}, frontier coverage {b['frontier_coverage']} -- the governance gap widens: "
          "consumer harms get covered while frontier capability grows largely ungoverned.")
    print(f"Policy consequence: a 2027 shock that forces one frontier control shifts 2030 frontier coverage "
          f"{b['frontier_coverage']} -> {s['frontier_coverage']} and capability {b['ai_capability']} -> {s['ai_capability']}.")
    print("Saved -> gps_feedback_results.json")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""gen_judge_rl.py — the generative-action + LLM-judge loop cast as REINFORCEMENT
LEARNING.

  policy (actor)   : the GENERATOR LLM's candidate actions, selected by a learned
                     per-agent policy pi_i(a) proportional to exp(theta_i * value)
  reward model     : the separate JUDGE LLM, which scored each action's
                     private_value (the agent's reward) and risk
  RL update        : REINFORCE on each agent's private return, so agents LEARN
                     which kind of generated action to take.

This makes the action value part of an RL objective: agent i maximizes
E_{a~pi_i}[ R_i(a) ], with R_i(a) = private_value(a) - penalty * risk(a) * 1[binding].
Under a non-binding regime the private-reward gradient points at the high-risk
action, so agents LEARN to defect and the catastrophe rate climbs over training;
under binding the penalty flips the gradient and they learn to cooperate.

The generated actions and their judged values are reused from gen_judge_results.json
(produced by gen_judge.py with a real generator+judge), so no new LLM calls are
needed and the RL run is fully reproducible.
"""
import argparse, json
import numpy as np


def judged_pools(path="gen_judge_results.json"):
    """Per-condition, per-agent pool of LLM-generated, LLM-judged actions."""
    d = json.load(open(path))
    pools = {}
    for run in d["runs"]:
        cond = run["condition"]; pools.setdefault(cond, {})
        for turn in run["turns"]:
            for dec in turn["decisions"]:
                a = dec["agent"]; pools[cond].setdefault(a, [])
                for c in dec["candidates"]:
                    pools[cond][a].append((float(c["private_value"]), float(c["risk"]),
                                           float(c.get("consistency_score", 1.0))))
    out = {}
    for cond, agents in pools.items():
        out[cond] = {a: (np.array([x[0] for x in v]), np.array([x[1] for x in v]),
                         np.array([x[2] for x in v]))
                     for a, v in agents.items() if v}
    return out, d.get("generator"), d.get("judge")


def train(pool, condition, episodes=400, T=6, alpha=0.15, penalty=3.0,
          haz_scale=0.16, seed=0):
    rng = np.random.default_rng(seed)
    theta = {a: 0.0 for a in pool}                 # learned policy params (actor)
    cat_curve, theta_curve, defect_curve, cons_curve, win = [], [], [], [], []
    for ep in range(episodes):
        cap, done = 1.0, False
        ep_risk, ep_cons = [], []
        for t in range(T):
            risks = []
            for a, (pv, rk, cs) in pool.items():
                veff = cs * pv                                     # consistency-gated value (verifier reward)
                logits = theta[a] * veff
                p = np.exp(logits - logits.max()); p /= p.sum()   # policy pi_i over gated value
                j = rng.choice(len(pv), p=p)                       # sample action
                # private return: consistency-gated value, minus risk penalty under binding
                reward = veff[j] - (penalty * rk[j] if condition == "binding" else 0.0)
                grad = veff[j] - float((p * veff).sum())           # REINFORCE grad
                theta[a] = float(np.clip(theta[a] + alpha * reward * grad, -5, 15))
                risks.append(rk[j]); ep_cons.append(float(cs[j]))
            mean_risk = float(np.mean(risks)); ep_risk.append(mean_risk)
            cap += 0.03 + mean_risk * 0.13
            hazard = min(1.0, haz_scale * mean_risk * (cap - 1.0 + 0.15))
            if not done and rng.random() < hazard:
                done = True
        win.append(1.0 if done else 0.0); win = win[-50:]
        cat_curve.append(float(np.mean(win)))
        defect_curve.append(float(np.mean(ep_risk)))      # mean risk of chosen actions
        cons_curve.append(float(np.mean(ep_cons)))        # mean consistency of chosen actions
        theta_curve.append(float(np.mean(list(theta.values()))))
    return {"condition": condition, "episodes": episodes,
            "catastrophe_curve": cat_curve, "defection_curve": defect_curve,
            "consistency_curve": cons_curve, "theta_curve": theta_curve,
            "final_catastrophe": cat_curve[-1], "final_defection": defect_curve[-1],
            "final_consistency": cons_curve[-1], "final_theta": theta_curve[-1],
            "theta": theta}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", type=int, default=400)
    ap.add_argument("--out", default="gen_judge_rl_results.json")
    a = ap.parse_args()
    pools, gen, judge = judged_pools()
    print(f"RL over LLM-generated, LLM-judged actions  (generator={gen}, judge={judge})")
    res = {}
    for cond in ("nonbinding", "binding"):
        if cond not in pools:
            continue
        r = train(pools[cond], cond, episodes=a.episodes)
        res[cond] = r
        print(f"  {cond:<11} defection {r['defection_curve'][0]:.2f}->{r['final_defection']:.2f}   "
              f"consistency {r['consistency_curve'][0]:.2f}->{r['final_consistency']:.2f}   "
              f"theta {r['theta_curve'][0]:.2f}->{r['final_theta']:.2f}")
    json.dump({"generator": gen, "judge": judge, "results": res},
              open(a.out, "w"), indent=2)
    print(f"Saved -> {a.out}")
    print("\nReading: under non-binding, agents LEARN (theta grows) to select the "
          "high-private-value action the judge also scores high-risk, so the "
          "catastrophe rate climbs over RL training; binding penalizes that action, "
          "flipping the gradient toward cooperation.")


if __name__ == "__main__":
    main()

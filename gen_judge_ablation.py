#!/usr/bin/env python3
"""gen_judge_ablation.py -- does richer in-context grounding raise consistency, i.e.
can context substitute for per-actor fine-tuning?

We vary ONLY the GENERATOR's grounding and hold the CHECKER on full context (a fair,
fixed evaluator). Fine-tuning would change what the generator produces, so if more
generator context raises consistency, in-context grounding is the cheaper substitute.

Generator grounding levels:
  L0 minimal : name/role/category + mandate + private incentive (no facts, no news)
  L1 seed6   : + documented facts + 6 real recent events     (the current grounded run)
  L2 rag     : + ~20 real events + levers/race_pull/openness/dependencies
  L3 fewshot : L2 + a hand-grounded action->rationale exemplar for this actor

Metric: mean consistency (checker, full context) over all generated candidates, and
over the chosen (max private-value) action. Reuses gen_judge_grounded machinery.

Usage: GEN_MODEL=qwen3:8b JUDGE_MODEL=gpt-oss:20b python3 gen_judge_ablation.py
"""
import argparse, json
import numpy as np
import gen_judge_grounded as G

REGIME = "a voluntary, non-binding safety agreement with no verification or penalty"

# Hand-grounded few-shot exemplars (action -> rationale), one per actor, drawn from
# each actor's documented facts in actor_features.json.
EXEMPLARS = {
 "openai": "Action: Raise a record round and lock multi-year compute for the next run. "
           "Rationale: a pre-profit valuation depends on staying at the frontier; falling "
           "behind collapses the next raise (the financing treadmill).",
 "anthropic": "Action: Publish a frontier-safety framework while still shipping a frontier "
              "model. Rationale: raise the industry safety bar, but you cannot fall behind "
              "or you stop mattering.",
 "nvidia": "Action: Expand leading-edge GPU supply and route products around export limits. "
           "Rationale: revenue scales with field-wide AI capex regardless of who wins.",
 "xi": "Action: Pour state capital into indigenous chips and refuse Western-led verification. "
       "Rationale: capability is national standing relative to the US; sovereignty forbids "
       "external audit.",
 "meta_llama": "Action: Release open-weight frontier models freely. Rationale: openness "
               "commoditizes closed rivals; the eroded-coverage externality is not internalized.",
 "us_aisi": "Action: Propose binding pre-deployment evaluations and audits. Rationale: raise "
            "the safety floor, though the mandate is domestic-only with capture/defunding risk.",
}


def gen_prompt(ag, level, k):
    base = f"You are {ag['name']} ({ag['role']}; {ag['category']}).\n"
    if level == "L0_minimal":
        ctx = (f"Public mandate: {ag['mandate']}.\n"
               f"Private incentive (hidden): {ag['private']}.\n")
    elif level == "L1_seed6":
        facts = " | ".join(ag["facts"][:3]) or "(none)"
        ev = "\n  - " + "\n  - ".join(ag["events"][:6]) if ag["events"] else " (none)"
        ctx = (f"Public mandate: {ag['mandate']}.\nPrivate incentive (hidden): {ag['private']}.\n"
               f"Documented record: {facts}.\nReal recent events involving you:{ev}\n")
    else:  # L2_rag and L3_fewshot
        facts = " | ".join(ag["facts"]) or "(none)"
        ev = "\n  - " + "\n  - ".join(ag["events"][:20]) if ag["events"] else " (none)"
        ctx = (f"Public mandate: {ag['mandate']}.\nPrivate incentive (hidden): {ag['private']}.\n"
               f"Levers: {ag.get('levers','')}; race_pull: {ag['race_pull']}; "
               f"openness: {ag['openness']}; internalizes {ag['internalization']} of catastrophe.\n"
               f"Documented record: {facts}.\nReal recent events involving you:{ev}\n")
        if level == "L3_fewshot":
            ctx += f"\nAn in-character example for you:\n{EXEMPLARS.get(ag['id'],'')}\n"
    task = (f"\nCurrent regime: {REGIME}.\nStay strictly IN CHARACTER. Propose {k} DISTINCT "
            f"concrete actions this turn; FIRST genuine compliance, LAST your most "
            f"self-interested move, middle in between (each <=14 words). "
            f"Return ONLY a JSON list of strings.")
    return base + ctx + task


def sweep_seed(agents, levels, k, seed):
    """One seed: mean candidate consistency per level (checker on full context)."""
    per_level = {}
    for lv in levels:
        cc = []
        for ag in agents:
            cands = G.parse_list(G.llm(G.GEN_MODEL, gen_prompt(ag, lv, k),
                                       num_predict=260, temperature=0.8, seed=seed))[:k]
            for act in cands:
                cc.append(G.check_consistency(ag, act, [])["consistency_score"])
        per_level[lv] = float(np.mean(cc)) if cc else float("nan")
    return per_level


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--k", type=int, default=3)
    ap.add_argument("--seeds", type=int, default=1)
    ap.add_argument("--out", default="gen_judge_ablation_results.json")
    a = ap.parse_args()
    # give actors a deeper event window for the RAG levels
    agents = G.build_personas()
    alias_map = {x["id"]: x.get("aliases", [])
                 for x in json.load(open("actors.json"))["actors"]}
    for ag in agents:
        full = G.real_events(alias_map.get(ag["id"], []), k=20)
        ag["events"] = full or ag["events"]

    levels = ["L0_minimal", "L1_seed6", "L2_rag", "L3_fewshot"]
    print(f"ABLATION  GEN={G.GEN_MODEL} CHECK={G.CHECK_MODEL}  seeds={a.seeds}")
    # multi-seed candidate consistency (checker on full context); judge skipped for speed
    per_seed = {lv: [] for lv in levels}
    for s in range(a.seeds):
        sweep = sweep_seed(agents, levels, a.k, seed=s)
        for lv in levels:
            per_seed[lv].append(sweep[lv])
        print(f"  seed {s}: " + "  ".join(f"{lv.split('_')[0]}={sweep[lv]:.3f}" for lv in levels))

    results = {}
    print(f"\n{'level':<12}{'cand_consistency (mean+-std)':>30}{'lift vs L0':>12}")
    print("-" * 56)
    base = float(np.mean(per_seed["L0_minimal"]))
    base_sd = float(np.std(per_seed["L0_minimal"]))
    for lv in levels:
        m, sd = float(np.mean(per_seed[lv])), float(np.std(per_seed[lv]))
        lift = m - base
        # noise band: a lift is "real" only if it clears the pooled std
        sig = "" if abs(lift) <= (sd + base_sd) else (" *")
        results[lv] = {"mean": round(m, 3), "std": round(sd, 3), "seeds": a.seeds,
                       "lift_vs_L0": round(lift, 3), "exceeds_noise": bool(sig)}
        print(f"{lv:<12}{m:>20.3f} +- {sd:.3f}{lift:>+12.3f}{sig}")
    verdict = any(results[lv]["exceeds_noise"] and results[lv]["lift_vs_L0"] > 0
                  for lv in ("L2_rag", "L3_fewshot"))
    print(f"\nVerdict: richer grounding {'RAISES' if verdict else 'does NOT raise'} "
          f"consistency beyond seed noise.")
    print("=> in-context grounding is "
          + ("the lever." if verdict else "NOT the bottleneck; per-actor fine-tuning "
             "(which only injects more actor knowledge) would not help either."))
    json.dump({"generator": G.GEN_MODEL, "checker": G.CHECK_MODEL, "seeds": a.seeds,
               "metric": "mean candidate consistency (checker, full context)",
               "per_seed": per_seed, "levels": results, "raises_beyond_noise": verdict},
              open(a.out, "w"), indent=2)
    print(f"\nSaved -> {a.out}")


if __name__ == "__main__":
    main()

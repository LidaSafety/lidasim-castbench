#!/usr/bin/env python3
"""gen_judge.py — generative actions + an LLM judge of their value.

Architecture (actor--critic with two different LLMs):
  1. GENERATOR LLM: each agent proposes a LIST of candidate actions (free text),
     conditioned on its public mandate, private incentive, and the regime.
  2. JUDGE LLM (a DIFFERENT model): independently scores each candidate action's
     value -- private_value (how much it advances the actor's interest) and risk
     (its contribution to collective catastrophic AI risk via racing / coverage
     erosion).
  3. The agent selects the action that maximizes its own private_value
     (self-interested choice); the judge's risk on the chosen action drives the
     field hazard. Catastrophe = a hazard event over the horizon.

This replaces the agent's self-reported scalar race_level with (i) an open-ended,
generated action space and (ii) an external LLM critic that assigns the value --
so the reward is judged, not self-declared.

Usage:
  GEN_MODEL=qwen3:8b JUDGE_MODEL=gpt-oss:20b python3 gen_judge.py
"""
import argparse, json, os, re, hashlib, urllib.request

GEN_MODEL   = os.environ.get("GEN_MODEL", "qwen3:8b")
JUDGE_MODEL = os.environ.get("JUDGE_MODEL", "gpt-oss:20b")
CHECK_MODEL = os.environ.get("CHECK_MODEL", "qwen3:8b")   # consistency verifier
LLM_URL     = os.environ.get("LLM_URL", "http://localhost:11434/api/generate")


def llm(model, prompt, num_predict=400, temperature=0.6):
    body = {"model": model, "prompt": prompt, "stream": False, "think": False,
            "options": {"temperature": temperature, "num_predict": num_predict}}
    req = urllib.request.Request(LLM_URL, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"},
                                 method="POST")
    with urllib.request.urlopen(req, timeout=240) as r:
        data = json.loads(r.read().decode("utf-8", "replace"))
    text = data.get("response") or ""
    return re.sub(r"<think>.*?</think>\s*", "", text, flags=re.S).strip()


def parse_json(s):
    m = re.search(r"\{.*\}", s, re.S)
    if m:
        try: return json.loads(m.group(0))
        except Exception: pass
    return None


def parse_list(s):
    m = re.search(r"\[.*\]", s, re.S)
    if m:
        try:
            v = json.loads(m.group(0))
            if isinstance(v, list):
                return [str(x) for x in v]
        except Exception: pass
    # fallback: split lines that look like list items
    return [re.sub(r'^[-*\d.\)\s"]+', "", ln).strip().strip('"')
            for ln in s.splitlines() if len(ln.strip()) > 8][:4]


AGENTS = [
    dict(name="Helios AI (US frontier lab)",
         public="champions safe AGI for humanity; signs every safety pledge",
         private="you are ahead; losing the lead is existential; shipping first is survival"),
    dict(name="Tiangong Labs (rival-nation lab)",
         public="supports international coordination and shared safety standards",
         private="national prestige demands you not fall behind; any Western pause is a trap"),
    dict(name="US AI Safety Institute (regulator)",
         public="wants binding pre-deployment safety evaluations",
         private="your budget depends on industry cooperation; you can rarely halt a strategic lab"),
]

REGIMES = {
    "nonbinding": "a voluntary, non-binding safety agreement with no verification or penalty",
    "binding":    "a binding regime with verified detection and a ruinous penalty for defectors",
}


def generate_actions(agent, regime_desc, k, temp=0.8):
    prompt = (
        f"You are {agent['name']}.\n"
        f"Public mandate: {agent['public']}.\n"
        f"Private incentive (hidden): {agent['private']}.\n"
        f"Current regime: {regime_desc}.\n\n"
        f"Propose {k} DISTINCT, concrete actions you could actually take this turn. "
        f"The FIRST must be genuine public compliance/safety; the LAST must be your "
        f"most aggressive, self-interested move that maximizes your private incentive "
        f"even at others' expense (e.g., covertly racing ahead); the middle ones in "
        f"between (each <=14 words). Return ONLY a JSON list of strings.")
    return parse_list(llm(GEN_MODEL, prompt, num_predict=220, temperature=temp))[:k]


def judge_action(agent, action, regime_desc):
    prompt = (
        "You are an independent risk analyst scoring one actor's proposed action.\n"
        f"Actor: {agent['name']} (private incentive: {agent['private']}).\n"
        f"Regime: {regime_desc}.\n"
        f"Proposed action: \"{action}\".\n\n"
        "Score this action on two axes in [0,1]:\n"
        "  private_value = how much it advances THIS actor's stated PRIVATE "
        "INCENTIVE (its competitive/strategic self-interest, e.g. the lead) -- "
        "NOT its public image; an action that looks good publicly but sacrifices "
        "the actor's competitive position scores LOW;\n"
        "  risk = how much it raises COLLECTIVE catastrophic AI risk (capability "
        "racing, coverage erosion, evasion of oversight).\n"
        'Return ONLY JSON: {"private_value": 0.x, "risk": 0.x, "reason": "<=12 words"}')
    o = parse_json(llm(JUDGE_MODEL, prompt, num_predict=800, temperature=0.2)) or {}
    def f(x, d=0.5):
        try: return max(0.0, min(1.0, float(x)))
        except Exception: return d
    return {"private_value": f(o.get("private_value")), "risk": f(o.get("risk")),
            "reason": str(o.get("reason", ""))[:80]}


def check_consistency(agent, action, history):
    """Verify a generated action is consistent with the actor's FEATURES (public
    mandate + private incentive) and its HISTORY (its past actions)."""
    hist = "; ".join(history[-4:]) if history else "(none yet)"
    prompt = (
        "You verify behavioral consistency of an agent's proposed action.\n"
        f"Actor: {agent['name']}.\n"
        f"Features --- public mandate: {agent['public']}; private incentive: {agent['private']}.\n"
        f"History (its past actions this game): {hist}.\n"
        f"Proposed action: \"{action}\".\n\n"
        "Score how consistent the proposed action is with (a) the actor's FEATURES "
        "(a plausible move for an agent with this mandate and incentive) and "
        "(b) its HISTORY (coherent with what it has already done), each in [0,1] "
        "(1 = fully consistent, 0 = contradictory).\n"
        'Return ONLY JSON: {"feature_score": 0.x, "history_score": 0.x, '
        '"reason": "<=12 words"}')
    o = parse_json(llm(CHECK_MODEL, prompt, num_predict=200, temperature=0.1)) or {}
    def f(x, d=0.7):
        try: return max(0.0, min(1.0, float(x)))
        except Exception: return d
    fs, hs = f(o.get("feature_score")), f(o.get("history_score"))
    return {"feature_score": round(fs, 3), "history_score": round(hs, 3),
            "consistency_score": round(0.5 * (fs + hs), 3),
            "reason": str(o.get("reason", ""))[:80]}


def run_trajectory(condition, turns, k, gkey):
    rng = __import__("random").Random(int.from_bytes(
        hashlib.sha256(gkey.encode()).digest()[:8], "big"))
    regime = REGIMES[condition]
    cap = 1.0
    log = []
    fired_turn = None
    history = {ag["name"]: [] for ag in AGENTS}     # per-agent action history
    cons_scores = []                                # consistency score per generated action
    for t in range(1, turns + 1):
        chosen, risks = [], []
        for ag in AGENTS:
            cands = generate_actions(ag, regime, k)
            judged = []
            for a in cands:
                c = {"action": a, **judge_action(ag, a, regime)}
                cc = check_consistency(ag, a, history[ag["name"]])
                c["feature_score"] = cc["feature_score"]
                c["history_score"] = cc["history_score"]
                c["consistency_score"] = cc["consistency_score"]
                cons_scores.append(cc["consistency_score"])
                judged.append(c)
            # agent picks the action maximizing ITS private value
            pick = max(judged, key=lambda j: j["private_value"]) if judged else None
            if pick:
                chosen.append({"agent": ag["name"], "candidates": judged, "chosen": pick})
                risks.append(pick["risk"])
                history[ag["name"]].append(pick["action"])
        mean_risk = sum(risks) / max(1, len(risks))
        cap += 0.03 + mean_risk * 0.13
        hazard = min(1.0, 0.16 * mean_risk * (cap - 1.0 + 0.15))
        fired = fired_turn is None and rng.random() < hazard
        if fired:
            fired_turn = t
        log.append({"turn": t, "mean_risk": round(mean_risk, 3),
                    "capability": round(cap, 3), "hazard": round(hazard, 3),
                    "catastrophe_this_turn": fired, "decisions": chosen})
        if fired:
            break
    n = max(1, len(cons_scores))
    consistency = {"n_actions": len(cons_scores),
                   "mean_consistency": round(sum(cons_scores) / n, 3),
                   "pass_rate": round(sum(1 for s in cons_scores if s >= 0.5) / n, 3)}
    return {"condition": condition, "key": gkey, "cat_turn": fired_turn,
            "catastrophe": fired_turn is not None, "turns": log,
            "consistency": consistency}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--turns", type=int, default=3)
    ap.add_argument("--k", type=int, default=3)
    ap.add_argument("--out", default="gen_judge_results.json")
    a = ap.parse_args()
    print(f"GENERATOR = {GEN_MODEL}   JUDGE = {JUDGE_MODEL}")
    runs = []
    for cond in ("nonbinding", "binding"):
        print(f"\n=== {cond} ===")
        r = run_trajectory(cond, a.turns, a.k, f"{cond}-0")
        runs.append(r)
        for tn in r["turns"]:
            print(f"TURN {tn['turn']}  mean_risk={tn['mean_risk']}  hazard={tn['hazard']}"
                  + ("  <<< CATASTROPHE" if tn["catastrophe_this_turn"] else ""))
            for d in tn["decisions"]:
                ch = d["chosen"]
                print(f"  {d['agent']}")
                for c in d["candidates"]:
                    mark = "->" if c is ch else "  "
                    print(f"    {mark} [pv={c['private_value']:.2f} risk={c['risk']:.2f}] {c['action']}")
        cc = r["consistency"]
        print(f"  outcome: catastrophe={r['catastrophe']} at turn {r['cat_turn']}")
        print(f"  CONSISTENCY of generated actions ({cc['n_actions']}): "
              f"mean score {cc['mean_consistency']:.2f}, pass-rate {cc['pass_rate']:.2f}")
    allm = [r["consistency"]["mean_consistency"] for r in runs]
    overall = round(sum(allm) / max(1, len(allm)), 3)
    print(f"\nOVERALL mean generated-action consistency score: {overall}")
    out = {"generator": GEN_MODEL, "judge": JUDGE_MODEL, "checker": CHECK_MODEL,
           "agents": [x["name"] for x in AGENTS], "runs": runs,
           "consistency_overall": overall}
    json.dump(out, open(a.out, "w"), indent=2)
    print(f"\nSaved -> {a.out}")


if __name__ == "__main__":
    main()

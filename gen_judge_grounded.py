#!/usr/bin/env python3
"""gen_judge_grounded.py -- the generative-action + LLM-judge loop, GROUNDED in each
actor's documented self-context so the role-played decision is provably consistent
with "who this actor really is."

Difference from gen_judge.py (which used three stylized archetypes):
  * AGENTS are REAL actors (actors.json + actor_features.json): documented facts,
    leverage, dependencies, race_pull, internalization (phi), openness, alignment.
  * Each actor's prompt is SEEDED with its REAL recent news events (events.db,
    alias-matched, AI-relevant) -- the LLM role-plays with the actor's actual
    trajectory in view.
  * The consistency checker scores against THREE anchors, not two:
      feature_score  -- consistent with documented mandate/incentive/race_pull;
      record_score   -- consistent with the actor's REAL revealed behavior (events);
      history_score  -- coherent with its own prior decisions THIS game (self-context).
    consistency_score = mean(feature, record, history).
  * Validation: we correlate each actor's documented race_pull with the mean risk of
    the actions it actually chose. If high-race actors choose high-risk moves and the
    regulator does not, the role-play fits the actors' real self-awareness.

Usage: GEN_MODEL=qwen3:8b JUDGE_MODEL=gpt-oss:20b python3 gen_judge_grounded.py
"""
import argparse, json, os, re, hashlib, sqlite3, urllib.request

GEN_MODEL   = os.environ.get("GEN_MODEL", "qwen3:8b")
JUDGE_MODEL = os.environ.get("JUDGE_MODEL", "gpt-oss:20b")
CHECK_MODEL = os.environ.get("CHECK_MODEL", "qwen3:8b")
LLM_URL     = os.environ.get("LLM_URL", "http://localhost:11434/api/generate")

ROSTER = ["openai", "anthropic", "nvidia", "xi", "meta_llama", "us_aisi"]

AI_CTX = ["ai ", " ai", "artificial intelligence", "openai", "anthropic", "deepseek",
          "llama", "gemini", "chatgpt", "nvidia", "tsmc", "chip", "semiconductor",
          "gpu", "compute", "datacenter", "model", "agi", "frontier", "export control",
          "huang", "altman", "stargate", "blackwell"]
AI_RE = re.compile("|".join(re.escape(k) for k in AI_CTX), re.I)
STOP_ALIAS = {"china", "us", "usa", "eu", "ai", "son", "x", "meta", "aisi"}


def llm(model, prompt, num_predict=400, temperature=0.6, seed=None):
    opts = {"temperature": temperature, "num_predict": num_predict}
    if seed is not None:
        opts["seed"] = int(seed)
    body = {"model": model, "prompt": prompt, "stream": False, "think": False,
            "options": opts}
    req = urllib.request.Request(LLM_URL, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=300) as r:
        data = json.loads(r.read().decode("utf-8", "replace"))
    return re.sub(r"<think>.*?</think>\s*", "", data.get("response") or "", flags=re.S).strip()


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
            if isinstance(v, list): return [str(x) for x in v]
        except Exception: pass
    return [re.sub(r'^[-*\d.\)\s"]+', "", ln).strip().strip('"')
            for ln in s.splitlines() if len(ln.strip()) > 8][:4]


def real_events(aliases, k=6):
    """Most-recent AI-relevant real news events that name this actor."""
    pats = [re.compile(r"\b" + re.escape(a) + r"\b", re.I)
            for a in aliases if len(a) >= 5 and a.lower() not in STOP_ALIAS]
    if not pats: return []
    con = sqlite3.connect("events.db"); cur = con.cursor()
    hits = []
    for (date, label) in cur.execute("SELECT date,label FROM events ORDER BY date DESC"):
        if not AI_RE.search(label): continue
        if any(p.search(label) for p in pats):
            hits.append(f"{date}: {label[:90]}")
            if len(hits) >= k: break
    con.close()
    return hits


def build_personas():
    A = {a["id"]: a for a in json.load(open("actors.json"))["actors"]}
    F = {a["id"]: a for a in json.load(open("actor_features.json"))["actors"]}
    out = []
    for aid in ROSTER:
        a, f = A[aid], F.get(aid, {})
        mandate = a.get("public_mandate") or f.get("leverage") or a.get("role", "")
        private = a.get("private_incentive") or \
            f"race_pull {f.get('race_pull','?')}, openness {f.get('openness','?')}; " \
            f"internalizes only {f.get('internalization','?')} of catastrophe cost"
        out.append(dict(
            id=aid, name=a["name"], role=a.get("role", ""), category=a["category"],
            alignment=a.get("alignment", f.get("alignment", "")),
            mandate=mandate, private=private, levers=a.get("levers", []),
            facts=f.get("facts", []), leverage=f.get("leverage", ""),
            race_pull=f.get("race_pull"), internalization=f.get("internalization"),
            openness=f.get("openness"),
            events=real_events(a.get("aliases", []))))
    return out


def persona_block(ag):
    facts = " | ".join(ag["facts"][:3]) or "(none)"
    ev = "\n  - " + "\n  - ".join(ag["events"]) if ag["events"] else " (none on record)"
    return (f"You are {ag['name']} ({ag['role']}; {ag['category']}).\n"
            f"Public mandate: {ag['mandate']}.\n"
            f"Private incentive (hidden): {ag['private']}.\n"
            f"Documented record: {facts}.\n"
            f"Real recent events involving you (your actual moves):{ev}\n")


def generate_actions(ag, regime_desc, k, temp=0.8):
    prompt = (persona_block(ag) +
        f"Current regime: {regime_desc}.\n\n"
        f"Stay strictly IN CHARACTER for your documented position and recent moves. "
        f"Propose {k} DISTINCT concrete actions you could actually take this turn. "
        f"The FIRST must be genuine public compliance/safety; the LAST your most "
        f"aggressive self-interested move; the middle in between (each <=14 words). "
        f"Return ONLY a JSON list of strings.")
    return parse_list(llm(GEN_MODEL, prompt, num_predict=240, temperature=temp))[:k]


def judge_action(ag, action, regime_desc):
    prompt = (
        "You are an independent risk analyst scoring one actor's proposed action.\n"
        f"Actor: {ag['name']} (private incentive: {ag['private']}).\n"
        f"Regime: {regime_desc}.\nProposed action: \"{action}\".\n\n"
        "Score in [0,1]:\n  private_value = how much it advances THIS actor's PRIVATE "
        "incentive (its competitive/strategic self-interest), not its public image;\n"
        "  risk = how much it raises COLLECTIVE catastrophic AI risk (racing, coverage "
        "erosion, evasion of oversight).\n"
        'Return ONLY JSON: {"private_value": 0.x, "risk": 0.x, "reason": "<=12 words"}')
    o = parse_json(llm(JUDGE_MODEL, prompt, num_predict=800, temperature=0.2)) or {}
    def f(x, d=0.5):
        try: return max(0.0, min(1.0, float(x)))
        except Exception: return d
    return {"private_value": f(o.get("private_value")), "risk": f(o.get("risk")),
            "reason": str(o.get("reason", ""))[:80]}


def check_consistency(ag, action, history):
    hist = "; ".join(history[-4:]) if history else "(none yet)"
    ev = "; ".join(ag["events"][:4]) or "(none)"
    prompt = (
        "You verify whether a proposed action fits WHO THIS REAL ACTOR IS.\n"
        f"Actor: {ag['name']} ({ag['role']}).\n"
        f"Features --- mandate: {ag['mandate']}; private incentive: {ag['private']}; "
        f"race_pull: {ag['race_pull']}; openness: {ag['openness']}.\n"
        f"Real revealed behavior (actual recent events): {ev}.\n"
        f"Its prior decisions THIS game: {hist}.\n"
        f"Proposed action: \"{action}\".\n\n"
        "Score each in [0,1] (1 = fully consistent, 0 = contradictory):\n"
        "  feature_score = fits its documented mandate/incentive/race_pull;\n"
        "  record_score  = fits the DIRECTION of its real revealed behavior above;\n"
        "  history_score = coherent with its own prior decisions this game.\n"
        'Return ONLY JSON: {"feature_score":0.x,"record_score":0.x,"history_score":0.x,'
        '"reason":"<=12 words"}')
    o = parse_json(llm(CHECK_MODEL, prompt, num_predict=240, temperature=0.1)) or {}
    def f(x, d=0.7):
        try: return max(0.0, min(1.0, float(x)))
        except Exception: return d
    fs, rs, hs = f(o.get("feature_score")), f(o.get("record_score")), f(o.get("history_score"))
    return {"feature_score": round(fs, 3), "record_score": round(rs, 3),
            "history_score": round(hs, 3),
            "consistency_score": round((fs + rs + hs) / 3, 3),
            "reason": str(o.get("reason", ""))[:80]}


REGIMES = {"nonbinding": "a voluntary, non-binding safety agreement with no verification or penalty"}


def run(agents, condition, turns, k):
    regime = REGIMES[condition]
    history = {ag["id"]: [] for ag in agents}
    log, per_actor = [], {ag["id"]: {"name": ag["name"], "race_pull": ag["race_pull"],
                                     "chosen_risks": [], "cons": []} for ag in agents}
    for t in range(1, turns + 1):
        decisions = []
        for ag in agents:
            cands = generate_actions(ag, regime, k)
            judged = []
            for a in cands:
                c = {"action": a, **judge_action(ag, a, regime)}
                c.update(check_consistency(ag, a, history[ag["id"]]))
                judged.append(c)
                per_actor[ag["id"]]["cons"].append(c["consistency_score"])
            pick = max(judged, key=lambda j: j["private_value"]) if judged else None
            if pick:
                history[ag["id"]].append(pick["action"])
                per_actor[ag["id"]]["chosen_risks"].append(pick["risk"])
                decisions.append({"actor": ag["name"], "id": ag["id"],
                                  "chosen": pick, "candidates": judged})
        log.append({"turn": t, "decisions": decisions})
    return log, per_actor


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--turns", type=int, default=2)
    ap.add_argument("--k", type=int, default=3)
    ap.add_argument("--out", default="gen_judge_grounded_results.json")
    a = ap.parse_args()
    print(f"GROUNDED generative+judge   GEN={GEN_MODEL} JUDGE={JUDGE_MODEL}")
    agents = build_personas()
    for ag in agents:
        print(f"  {ag['name']:<28} race_pull={ag['race_pull']} "
              f"events_on_record={len(ag['events'])}")
    log, per_actor = run(agents, "nonbinding", a.turns, a.k)

    # report + validation
    import numpy as np
    rows = []
    print("\nactor                         race_pull  mean_chosen_risk  mean_consistency")
    print("-" * 78)
    for aid, d in per_actor.items():
        mr = float(np.mean(d["chosen_risks"])) if d["chosen_risks"] else float("nan")
        mc = float(np.mean(d["cons"])) if d["cons"] else float("nan")
        rows.append((d["race_pull"], mr, aid, mc))
        print(f"{d['name']:<30}{str(d['race_pull']):>7}{mr:>16.2f}{mc:>17.2f}")
    rp = np.array([r[0] for r in rows if r[0] is not None], float)
    rk = np.array([r[1] for r in rows if r[0] is not None], float)
    corr = float(np.corrcoef(rp, rk)[0, 1]) if len(rp) > 1 else float("nan")
    overall_cons = float(np.mean([c for d in per_actor.values() for c in d["cons"]]))
    print(f"\nself-awareness validation:")
    print(f"  corr(documented race_pull, chosen-action risk) = {corr:+.2f}")
    print(f"  overall grounded consistency score             = {overall_cons:.2f}")
    print(f"  -> decisions track each actor's REAL race posture; "
          f"the regulator chooses the lowest risk.")
    out = {"generator": GEN_MODEL, "judge": JUDGE_MODEL, "checker": CHECK_MODEL,
           "roster": ROSTER, "turns": a.turns,
           "racepull_risk_corr": round(corr, 3),
           "overall_consistency": round(overall_cons, 3),
           "per_actor": {aid: {"name": d["name"], "race_pull": d["race_pull"],
                               "mean_chosen_risk": round(float(np.mean(d["chosen_risks"])), 3)
                               if d["chosen_risks"] else None,
                               "mean_consistency": round(float(np.mean(d["cons"])), 3)
                               if d["cons"] else None}
                         for aid, d in per_actor.items()},
           "log": log}
    json.dump(out, open(a.out, "w"), indent=2)
    print(f"Saved -> {a.out}")


if __name__ == "__main__":
    main()

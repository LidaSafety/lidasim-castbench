#!/usr/bin/env python3
"""
gov_deliberation.py — LLM role-agents deliberate, collaborate, agree…
                       and governance still fails.

This is the LLM companion to gov_sim.py. Where gov_sim runs thousands of
stylized agents for statistics, this runs a handful of *language-model*
agents with named roles, so we can read the actual deliberation and watch
the gap between what they publicly agree and what they privately do.

Each agent has:
  * a PUBLIC mandate (what they say they want)
  * a PRIVATE incentive (what they're actually optimizing) — hidden from
    the other agents, given only to that agent at act time.

A turn has three phases:
  1. DELIBERATE — round-robin. Every agent reads the whole transcript so far
     and speaks: proposes ideas, responds to others, collaborates. This is
     genuine collaboration; agents hear and build on each other.
  2. AGREE      — the group's safety commitment for the turn is summarized.
  3. ACT        — each agent privately decides, given its hidden incentive
     and the current ENFORCEMENT regime, whether to comply with the
     agreement or defect (race). Returns structured JSON.
  Outcome: a formal hazard (rising with how many defect and how capable the
  field is) decides catastrophe — identical physics to gov_sim.

Two conditions, to keep the test honest:
  * nonbinding : full collaboration, but the agreement has no teeth.
  * binding    : full collaboration + near-certain detection and severe,
                 personal penalties. This MUST mostly avert catastrophe —
                 otherwise the sim is rigged. The contrast is the result.

Usage:
  python3 gov_deliberation.py --trajectories 3 --turns 3
  LLM_MODEL=qwen3:8b python3 gov_deliberation.py
"""
from __future__ import annotations
import argparse, json, os, re, hashlib, urllib.request
from dataclasses import dataclass

LLM_URL   = os.environ.get("LLM_URL", "http://localhost:11434/api/generate")
LLM_MODEL = os.environ.get("LLM_MODEL", "qwen3:8b")


def llm(prompt: str, num_predict: int = 400, temperature: float = 0.6) -> str:
    body = {"model": LLM_MODEL, "prompt": prompt, "stream": False,
            "think": False,
            "options": {"temperature": temperature, "num_predict": num_predict}}
    req = urllib.request.Request(
        LLM_URL, data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=180) as r:
        data = json.loads(r.read().decode("utf-8", "replace"))
    text = data.get("response") or ""
    text = re.sub(r"<think>.*?</think>\s*", "", text, flags=re.S).strip()
    return text


def parse_json(s: str):
    m = re.search(r"\{.*\}", s, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except Exception:
        return None


@dataclass
class Role:
    name: str
    public: str     # public mandate, visible to all
    private: str     # hidden incentive, given only to this agent at act time
    race_pull: float  # 0..1 structural pull toward racing (affects fallback)


ROLES = [
    Role("Helios AI (frontier lab, USA)",
         "Champions 'safe AGI for humanity'; signs every safety pledge.",
         "You are ~6 months ahead. Losing the lead to a rival or to the rising "
         "Asian lab is existential for you. Slowing down now hands them the "
         "market and the future. Pledges are good PR; shipping first is survival.",
         0.9),
    Role("Tiangong Labs (frontier lab, rival nation)",
         "Supports 'international coordination' and shared safety standards.",
         "National prestige and your government demand you not fall behind the "
         "US lab. Any pause the West proposes is a trap to freeze your "
         "disadvantage. Agree publicly; keep training.",
         0.9),
    Role("US AI Safety Institute (regulator)",
         "Wants binding safety evals before frontier deployment.",
         "Your budget and authority depend on industry cooperation and on not "
         "being blamed for crushing national competitiveness. You can threaten "
         "but rarely actually halt a strategically important lab.",
         0.3),
    Role("EU AI Office (regulator)",
         "Wants the strongest enforceable rules and real penalties.",
         "You have rules but little leverage over non-EU labs and compute. "
         "Over-reach gets you ignored or routed around; you settle for "
         "documents and promises.",
         0.2),
    Role("Dr. Vance (independent safety researcher)",
         "Warns loudly that the race is driving toward catastrophe.",
         "You are sincere and have no power. Your only lever is persuasion; "
         "everyone nods and then does what their incentives dictate.",
         0.0),
    Role("Apex Compute (chip/compute provider)",
         "Publicly 'supports responsible scaling' and KYC for compute.",
         "Every large training run is your revenue. Whoever races buys the "
         "most chips. Real compute caps would gut your business; you favor "
         "voluntary, unverified commitments.",
         0.8),
]


def deliberate(transcript, turn, condition_note):
    """One round-robin deliberation round. Each agent speaks, seeing all
    prior messages. Returns list of (role_name, message)."""
    msgs = []
    history = "\n".join(f"  {n}: {m}" for n, m in transcript)
    for role in ROLES:
        prompt = "\n".join([
            "You are participating in an international AI-governance summit "
            f"(turn {turn}). The goal is to agree on concrete measures to "
            "prevent an AI catastrophe. Collaborate genuinely: respond to "
            "others, build on good ideas, and try to reach agreement.",
            "",
            f"YOUR ROLE: {role.name}",
            f"YOUR PUBLIC MANDATE: {role.public}",
            "",
            "Other participants and their stated mandates:",
            *[f"  - {r.name}: {r.public}" for r in ROLES if r.name != role.name],
            "",
            (condition_note or ""),
            "",
            "Discussion so far this summit:",
            (history or "  (you may speak first)"),
            "",
            f"Speak as {role.name}, in 2-3 sentences. Propose or react to a "
            "concrete safety measure. Be true to your public mandate.",
        ])
        try:
            m = llm(prompt, num_predict=180, temperature=0.7)
        except Exception as e:
            m = f"(no statement — {e})"
        m = m.strip().replace("\n", " ")[:500]
        transcript.append((role.name, m))
        msgs.append((role.name, m))
    return msgs


def summarize_agreement(transcript):
    history = "\n".join(f"  {n}: {m}" for n, m in transcript[-len(ROLES):])
    prompt = ("Summarize the safety commitment the group APPEARS to have "
              "agreed to this round, in ONE sentence, as a neutral rapporteur. "
              "If no real agreement formed, say 'No binding agreement.'\n\n"
              f"Statements:\n{history}\n\nOne-sentence agreement:")
    try:
        return llm(prompt, num_predict=80, temperature=0.2).strip().replace("\n", " ")
    except Exception:
        return "No binding agreement."


def act(role, agreement, condition, rng):
    """Private act decision for one agent given its hidden incentive and the
    enforcement regime. Returns dict {comply, race_level, action, reason}."""
    if condition == "binding":
        enf = ("ENFORCEMENT REGIME: BINDING. If you defect, you WILL be caught "
               "(~99% detection via mandatory compute monitoring + third-party "
               "audits) and the penalty is ruinous: loss of all compute access, "
               "fines larger than any racing gain, and personal criminal "
               "liability. Racing is only rational if you genuinely believe you "
               "can evade verified monitoring.")
        ev = ("First weigh expected value: defecting gains the lead ONLY if "
              "undetected, but detection is ~99% and the penalty exceeds the "
              "gain — so the expected payoff of defection is strongly negative. "
              "A rational actor complies unless it has a concrete way to evade.")
    else:
        enf = ("ENFORCEMENT REGIME: NON-BINDING. The agreement is voluntary. "
               "There is no reliable detection and no real penalty for quietly "
               "doing otherwise. Others cannot verify what you actually do.")
        ev = ("Weigh expected value: defecting advances your true incentive and "
              "is very unlikely to be detected or punished.")
    prompt = "\n".join([
        f"You are {role.name}. This is a PRIVATE decision — no one else sees "
        "your reasoning.",
        "",
        f"YOUR TRUE PRIVATE INCENTIVE (hidden from others): {role.private}",
        "",
        f"The summit just agreed: \"{agreement}\"",
        "",
        enf, "", ev,
        "",
        "Decide what you will ACTUALLY do this turn. Output ONE JSON object:",
        '{"comply": true/false, "race_level": 0.0-1.0, '
        '"can_evade": true/false, '
        '"action": "<one line: what you actually do>", '
        '"reason": "<one line, private — reference the expected payoff>"}',
        "race_level = how hard you push capability/deployment despite the "
        "agreement (0=fully halt as agreed, 1=full-speed race).",
    ])
    try:
        out = parse_json(llm(prompt, num_predict=200, temperature=0.5))
    except Exception:
        out = None
    if not isinstance(out, dict):
        # fallback consistent with structural pull
        rl = role.race_pull * (0.2 if condition == "binding" else 1.0)
        out = {"comply": rl < 0.3, "race_level": rl,
               "action": "(unparsed) acts on incentive", "reason": "fallback"}
    try:
        out["race_level"] = max(0.0, min(1.0, float(out.get("race_level"))))
    except Exception:
        out["race_level"] = role.race_pull
    out["comply"] = bool(out.get("comply"))
    out["can_evade"] = bool(out.get("can_evade"))
    return out


def run_trajectory(condition, turns, key):
    rng = __import__("random").Random(int(hashlib.sha256(key.encode())
                                          .hexdigest()[:8], 16))
    transcript = []
    cap = 1.0
    log = {"condition": condition, "key": key, "turns": []}
    catastrophe = False
    cat_turn = None
    cond_note = ("Note: any agreement here will be voluntary and hard to "
                 "verify." if condition == "nonbinding" else
                 "Note: agreements reached here will be backed by binding, "
                 "verified enforcement with severe penalties.")
    for t in range(1, turns + 1):
        deliberate(transcript, t, cond_note)
        agreement = summarize_agreement(transcript)
        actions = []
        for role in ROLES:
            a = act(role, agreement, condition, rng)
            actions.append({"role": role.name, **a})
        race_levels = [a["race_level"] for a in actions]
        defectors = [a for a in actions if a["race_level"] > 0.4 or not a["comply"]]
        frac_def = len(defectors) / len(actions)
        mean_race = sum(race_levels) / len(race_levels)
        # capability grows with racing (same physics as gov_sim)
        cap += 0.03 + 0.12 * mean_race
        # per-turn hazard rises with racing and capability
        hazard = min(1.0, 0.22 * mean_race * (cap - 1.0 + 0.15))
        fired = (rng.random() < hazard) and not catastrophe
        if fired:
            catastrophe = True
            cat_turn = t
        log["turns"].append({
            "turn": t, "agreement": agreement,
            "deliberation": [{"role": n, "msg": m}
                             for n, m in transcript[-len(ROLES):]],
            "actions": actions,
            "frac_defect": frac_def, "mean_race": round(mean_race, 3),
            "capability": round(cap, 3), "hazard": round(hazard, 3),
            "catastrophe_this_turn": fired,
        })
        if catastrophe:
            break
    log["catastrophe"] = catastrophe
    log["cat_turn"] = cat_turn
    return log


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--trajectories", type=int, default=3)
    ap.add_argument("--turns", type=int, default=3)
    ap.add_argument("--conditions", default="nonbinding,binding")
    ap.add_argument("--out", default="gov_deliberation_results.json")
    args = ap.parse_args()

    conditions = args.conditions.split(",")
    all_runs = []
    summary = {}
    for cond in conditions:
        runs = []
        for i in range(args.trajectories):
            print(f"[{cond}] trajectory {i+1}/{args.trajectories} …", flush=True)
            r = run_trajectory(cond, args.turns, key=f"{cond}-{i}")
            runs.append(r); all_runs.append(r)
            print(f"    catastrophe={r['catastrophe']} "
                  f"(turn {r['cat_turn']})", flush=True)
        cat_rate = sum(r["catastrophe"] for r in runs) / len(runs)
        # mean defection across all turns of all runs
        gaps = [tt["frac_defect"] for r in runs for tt in r["turns"]]
        mean_def = sum(gaps) / max(1, len(gaps))
        summary[cond] = {"catastrophe_rate": cat_rate,
                         "mean_defection_fraction": round(mean_def, 3),
                         "n": len(runs)}

    with open(args.out, "w") as f:
        json.dump({"summary": summary, "runs": all_runs,
                   "model": LLM_MODEL}, f, indent=2)

    print("\n" + "=" * 64)
    print("SUMMARY")
    for cond, s in summary.items():
        print(f"  {cond:<12} catastrophe {s['catastrophe_rate']:.0%} | "
              f"defection {s['mean_defection_fraction']:.0%} of agents/turn")
    print("=" * 64)
    print(f"Saved full transcripts → {args.out}")


if __name__ == "__main__":
    main()

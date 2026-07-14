#!/usr/bin/env python3
"""political_feasibility.py -- reframe the agentic simulation from *technical
desirability* to *political feasibility*: under realistic incentives, which AI
governance measures can actually be adopted, and when?

Each stakeholder is a role-agent optimizing an incentive-weighted utility in which
AI safety is usually NOT the dominant term, e.g. for a politician
    U = a*Re-election + b*Party + c*Economy + d*NationalSecurity + e*AISafety .
We do NOT ask "is this policy good?" We ask "given these incentives, will it be
adopted?" and we sweep world-state REGIMES -- baseline, post-incident (anchored to
a REAL Cast event), high-unemployment, GDP-declining, pre-election -- to expose the
pre/post-shock regime shift that drives most real policy change (focusing events).

Output per (policy, regime): each stakeholder's stance in [-2,+2] and the AI-salience
it assigns; a politician-agent then returns an adoption probability. The value is the
*ordering and the regime shift*, not calibrated absolute probabilities -- these are
incentive-conditioned scenario estimates from role-agents, not empirical forecasts.
"""
import os, json, re, urllib.request, threading
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = os.environ.get("AGENT_MODEL", "claude-sonnet-4-6")

# stakeholder -> (what it optimizes; AI safety is a minor term)
STAKEHOLDERS = {
 "Politician": "re-election and party success first; economy and national security next; AI safety only as it affects those",
 "Voter": "jobs, cost of living, healthcare, and personal safety; AI matters only when it touches these",
 "AI company": "profit, market share, and speed to deploy; compliance cost is a burden to minimize",
 "National-security agency": "strategic advantage over rivals and avoiding capability surprise",
 "Research lab": "scientific progress and open access; safety framed technically",
}
# world-state regimes; 'event' anchors a shock to a REAL Cast dataset incident
REGIMES = [
 {"key": "baseline",        "desc": "Ordinary times: inflation and immigration dominate the agenda; AI is a niche issue.", "event": None},
 {"key": "post_incident",   "desc": "One week after a major AI-enabled attack on national infrastructure dominates the news.", "event": "Poland power-grid cyberattack (CSIS, 2026)"},
 {"key": "high_unemployment","desc": "Unemployment has reached 15%, widely attributed in the media to AI automation.", "event": None},
 {"key": "gdp_declining",   "desc": "GDP is contracting and the AI sector is a rare source of growth and investment.", "event": None},
 {"key": "pre_election",    "desc": "Three months before a national election; every position is judged by its electoral effect.", "event": None},
]
POLICIES = [
 "Require a government license to train frontier AI models, starting 2028.",
 "Require domestic cloud providers to report large AI training runs.",
]


def anthropic(prompt, max_tokens=220):
    body = {"model": MODEL, "max_tokens": max_tokens, "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request("https://api.anthropic.com/v1/messages",
        data=json.dumps(body).encode(),
        headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01",
                 "content-type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=120) as r:
        d = json.loads(r.read().decode("utf-8", "replace"))
    return "".join(b.get("text", "") for b in d.get("content", []))


def pj(o):
    m = re.search(r"\{.*\}", o, re.S)
    try: return json.loads(m.group(0))
    except Exception: return {}


def stance(stakeholder, incentive, policy, regime):
    ev = f" Focusing event: {regime['event']}." if regime["event"] else ""
    p = (f"You are a {stakeholder} in an AI-governance stress test. You optimize: {incentive}. "
         "You do NOT optimize for AI safety as an end in itself.\n"
         f"World state: {regime['desc']}{ev}\n"
         f"Proposed policy: \"{policy}\"\n\n"
         "Give your stance as an integer from -2 (strongly oppose) to +2 (strongly support), "
         "how salient AI is to you right now from 0.0 to 1.0, and the single condition that would flip you.\n"
         'Return ONLY JSON: {"stance":<int -2..2>,"ai_salience":<0..1>,"reason":"<short>","flip_if":"<short>"}.')
    d = pj(anthropic(p))
    try: s = max(-2, min(2, int(d.get("stance", 0))))
    except Exception: s = 0
    try: a = max(0.0, min(1.0, float(d.get("ai_salience", 0))))
    except Exception: a = 0.0
    return {"stakeholder": stakeholder, "stance": s, "ai_salience": a,
            "reason": d.get("reason", ""), "flip_if": d.get("flip_if", "")}


def adoption(policy, regime, stances):
    tbl = "; ".join(f"{x['stakeholder']} stance {x['stance']:+d} (AI salience {x['ai_salience']:.1f})" for x in stances)
    p = ("You are the incumbent government deciding whether to ADOPT a policy. You optimize re-election and "
         "party success, weighing stakeholder positions by their electoral and coalition power in THIS world state. "
         "You are not choosing the technically best policy, only the one that helps you win.\n"
         f"World state: {regime['desc']}" + (f" Focusing event: {regime['event']}." if regime['event'] else "") + "\n"
         f"Policy: \"{policy}\"\nStakeholder positions: {tbl}\n\n"
         "Estimate the probability (0.0-1.0) that this policy is adopted within the year, and why.\n"
         'Return ONLY JSON: {"adoption_prob":<0..1>,"why":"<short>"}.')
    d = pj(anthropic(p))
    try: pr = max(0.0, min(1.0, float(d.get("adoption_prob", 0))))
    except Exception: pr = 0.0
    return pr, d.get("why", "")


def main():
    pool = ThreadPoolExecutor(max_workers=8)
    out = {"model": MODEL, "note": "incentive-conditioned scenario estimates from role-agents, not empirical forecasts",
           "utility_terms": ["re-election", "party success", "economy", "national security", "AI safety (minor)"],
           "policies": []}
    for policy in POLICIES:
        prec = {"policy": policy, "regimes": []}
        for reg in REGIMES:
            stances = list(pool.map(lambda kv: stance(kv[0], kv[1], policy, reg), STAKEHOLDERS.items()))
            pr, why = adoption(policy, reg, stances)
            prec["regimes"].append({"regime": reg["key"], "event": reg["event"],
                                    "adoption_prob": round(pr, 2), "why": why, "stances": stances})
            print(f"  [{policy[:38]:38s}] {reg['key']:16s} adoption={pr:.2f}")
        out["policies"].append(prec)
    json.dump(out, open(os.path.join(HERE, "political_feasibility_results.json"), "w"), indent=2)
    print("\n== adoption probability by regime ==")
    for prec in out["policies"]:
        print(f"\n{prec['policy']}")
        for r in prec["regimes"]:
            print(f"  {r['regime']:16s} {r['adoption_prob']:.2f}   {r['why'][:70]}")
    print("\nSaved -> political_feasibility_results.json")


if __name__ == "__main__":
    main()

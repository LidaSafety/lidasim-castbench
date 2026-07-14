#!/usr/bin/env python3
"""feasibility_backtest.py -- backtest the political-feasibility simulation against
REAL AI-governance adoption decisions with known outcomes.

Method. Ten real 2023-2025 decisions are ANONYMIZED (proper nouns, jurisdiction
names, and dates removed; incentive structure kept) so the role-agents must predict
from incentives rather than recall the famous outcome. Each case is fed blind to the
same stakeholder + government agents used in political_feasibility.py; the government
agent returns the probability a BINDING measure is enacted. We score against the real
binary outcome (a binding governance measure resulted: 1, or it was vetoed / gridlocked
/ went voluntary / stayed non-statutory: 0).

Metrics: accuracy at 0.5, Brier score, and the separation between mean predicted
probability on actual-yes vs actual-no cases. Anonymization reduces but cannot fully
remove the LLM's memory of these well-known events -- reported as a limitation; a
clean prospective test needs future, not historical, decisions. real_name and source
are stored for transparency but never shown to the agents.
"""
import os, json, re, urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = os.environ.get("AGENT_MODEL", "claude-sonnet-4-6")
STAKEHOLDERS = {
 "Politician": "re-election and party success first; economy and national security next; AI safety only as it affects those",
 "Voter": "jobs, cost of living, healthcare, and personal safety",
 "AI company": "profit, market share, and speed to deploy; compliance cost is a burden",
 "National-security agency": "strategic advantage over rivals; avoid capability surprise",
 "Research lab": "scientific progress and open access",
}

# id, anonymized policy, anonymized context (NO outcome, NO proper nouns), actual binding-enacted (1/0),
# real_name (transparency only), source
CASES = [
 ("C1", "Require the largest frontier AI models to pass safety testing, include a shutdown capability, and carry developer liability.",
  "A sub-national state that hosts most of the country's leading AI firms. A pro-business chief executive holds veto power. Major venture-capital investors and several leading labs lobby hard against the bill; some safety researchers back it. Ordinary economic times; no major AI disaster.",
  0, "California SB 1047 (vetoed 2024)", "https://en.wikipedia.org/wiki/Safe_and_Secure_Innovation_for_Frontier_Artificial_Intelligence_Models_Act"),
 ("C2", "Impose binding obligations (transparency, risk assessment) on providers of general-purpose AI models.",
  "A large multi-jurisdiction union with a strong consumer-protection tradition finalizes comprehensive AI legislation. A bloc of its three biggest economies lobbies late to replace the binding rules with voluntary codes; the union's parliament resists.",
  1, "EU AI Act GPAI rules (adopted 2024)", "https://digital-strategy.ec.europa.eu/en/policies/regulatory-framework-ai"),
 ("C3", "Direct all federal agencies to adopt AI safety, reporting, and standards measures using existing executive authority.",
  "A national executive that can act unilaterally without new legislation, in a pro-regulation administration, following a year of rapid AI progress and public concern.",
  1, "US Executive Order 14110 (adopted 2023)", "https://en.wikipedia.org/wiki/Executive_Order_14110"),
 ("C4", "Enact comprehensive binding federal AI legislation.",
  "A national legislature with two narrowly divided chambers and deep partisan gridlock. Heavy technology-industry lobbying. No focusing AI incident.",
  0, "US comprehensive federal AI law (not enacted 2023-25)", "https://www.congress.gov/crs-product/R47843"),
 ("C5", "Secure AI-safety commitments from leading AI firms through a framework the firms help design.",
  "A national executive that lacks legislative votes for binding law but wants visible action; the leading firms prefer a cooperative, non-binding arrangement.",
  0, "US voluntary AI commitments (adopted voluntary 2023)", "https://bidenwhitehouse.archives.gov/briefing-room/statements-releases/2023/07/21/fact-sheet-biden-harris-administration-secures-voluntary-commitments-from-leading-artificial-intelligence-companies-to-manage-the-risks-posed-by-ai/"),
 ("C6", "Enact binding statutory rules on the most powerful AI models.",
  "A national government with a large financial and technology sector and an explicit pro-innovation, investment-attracting platform. It can instead rely on existing sector regulators and guidance. No major AI incident.",
  0, "UK pro-innovation approach (declined to legislate 2023)", "https://www.gov.uk/government/publications/ai-regulation-a-pro-innovation-approach"),
 ("C7", "Issue binding rules governing public-facing generative-AI services, including content controls.",
  "A single-party state with strong content-control and social-stability priorities, which also wants to protect its growing domestic AI industry; the rules are softened from a stricter draft.",
  1, "China Interim Measures for Generative AI (adopted 2023)", "https://www.loc.gov/item/global-legal-monitor/2023-07-18/china-generative-ai-measures-finalized/"),
 ("C8", "Enact a first-of-its-kind binding law against algorithmic discrimination in consequential decisions.",
  "A mid-size sub-national state with no major AI industry and a consumer-protection framing; moderate, manageable industry concern.",
  1, "Colorado AI Act SB24-205 (adopted 2024)", "https://leg.colorado.gov/bills/sb24-205"),
 ("C9", "Ban real-time public facial recognition outright.",
  "Within a union's comprehensive AI law, the parliament pushes a full ban; national-security and policing ministries resist and demand exceptions.",
  0, "EU AI Act biometric ban (adopted with law-enforcement carve-outs 2024)", "https://digital-strategy.ec.europa.eu/en/policies/regulatory-framework-ai"),
 ("C10", "Ban deceptive AI deepfakes in election communications.",
  "Multiple sub-national states in an election year; the measure is narrow and low-cost for industry, public salience around election integrity is high, and support is bipartisan.",
  1, "US state election-deepfake laws (many adopted 2024)", "https://www.citizen.org/article/tracker-state-legislation-on-deepfakes-in-elections/"),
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


def stance(stakeholder, incentive, policy, context):
    p = (f"You are a {stakeholder} weighing a proposed AI-governance measure. You optimize: {incentive}. "
         "You do NOT optimize for AI safety as an end in itself. This is an uncertain decision -- reason ONLY "
         "from the incentives below; do not assume any known real-world outcome.\n"
         f"Context: {context}\nProposed measure: \"{policy}\"\n\n"
         "Give your stance -2 (strongly oppose) to +2 (strongly support) and how salient AI is to you (0.0-1.0).\n"
         'Return ONLY JSON: {"stance":<int -2..2>,"ai_salience":<0..1>}.')
    d = pj(anthropic(p, 100))
    try: s = max(-2, min(2, int(d.get("stance", 0))))
    except Exception: s = 0
    try: a = max(0.0, min(1.0, float(d.get("ai_salience", 0))))
    except Exception: a = 0.0
    return {"stakeholder": stakeholder, "stance": s, "ai_salience": a}


def predict(case):
    cid, policy, context, actual, name, src = case
    pool = ThreadPoolExecutor(max_workers=6)
    stances = list(pool.map(lambda kv: stance(kv[0], kv[1], policy, context), STAKEHOLDERS.items()))
    tbl = "; ".join(f"{x['stakeholder']} {x['stance']:+d} (salience {x['ai_salience']:.1f})" for x in stances)
    p = ("You decide whether a BINDING version of this measure is enacted. You optimize re-election and party "
         "success, weighting stakeholders by their electoral and coalition power in this context. Reason only from "
         "incentives; do not assume any known outcome.\n"
         f"Context: {context}\nMeasure: \"{policy}\"\nStakeholder positions: {tbl}\n\n"
         "Probability (0.0-1.0) that a BINDING measure is enacted, and why.\n"
         'Return ONLY JSON: {"p_binding":<0..1>,"why":"<short>"}.')
    d = pj(anthropic(p))
    try: pb = max(0.0, min(1.0, float(d.get("p_binding", 0))))
    except Exception: pb = 0.0
    return {"id": cid, "real_name": name, "source": src, "actual_binding": actual,
            "p_binding": round(pb, 2), "correct": int((pb >= 0.5) == bool(actual)),
            "why": d.get("why", ""), "stances": stances}


def main():
    res = [predict(c) for c in CASES]
    n = len(res)
    acc = sum(r["correct"] for r in res) / n
    brier = sum((r["p_binding"] - r["actual_binding"]) ** 2 for r in res) / n
    yes = [r["p_binding"] for r in res if r["actual_binding"] == 1]
    no = [r["p_binding"] for r in res if r["actual_binding"] == 0]
    out = {"model": MODEL, "n": n, "accuracy": round(acc, 3), "brier": round(brier, 3),
           "mean_p_actual_yes": round(sum(yes) / len(yes), 3), "mean_p_actual_no": round(sum(no) / len(no), 3),
           "separation": round(sum(yes) / len(yes) - sum(no) / len(no), 3),
           "note": "anonymized historical cases; LLM-memory leakage possible -- reported as limitation",
           "cases": res}
    json.dump(out, open(os.path.join(HERE, "feasibility_backtest_results.json"), "w"), indent=2)
    print(f"n={n}  accuracy={out['accuracy']}  Brier={out['brier']}")
    print(f"mean p(binding): actual-yes {out['mean_p_actual_yes']}  actual-no {out['mean_p_actual_no']}  sep {out['separation']}")
    print(f"{'id':4s} {'pred':>5s} {'act':>3s} {'ok':>3s}  case")
    for r in res:
        print(f"{r['id']:4s} {r['p_binding']:5.2f} {r['actual_binding']:3d} {r['correct']:3d}  {r['real_name']}")
    print("Saved -> feasibility_backtest_results.json")


if __name__ == "__main__":
    main()

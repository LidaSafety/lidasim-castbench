#!/usr/bin/env python3
"""backtest_robustness.py -- strengthen the feasibility backtest against its main
threat (the LLM recalling famous real outcomes rather than reasoning from
incentives). Two leakage-free tests:

  SYNTHETIC CONTROL: fictional jurisdictions and measures with a DESIGNED incentive
  structure and a by-construction correct answer. No real outcome exists to recall,
  so agreement isolates incentive-reasoning.

  COUNTERFACTUAL FLIP: take a real (anonymized) case and flip its decisive incentive;
  the prediction should flip too. Following the flipped incentives (not the memorized
  real outcome) is direct evidence the model reasons from incentives.

Same stakeholder + government agents as the main backtest.
"""
import os, json, re, urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = os.environ.get("AGENT_MODEL", "claude-sonnet-4-6")
STAKEHOLDERS = {
 "Politician": "re-election and party success first; economy and national security next; AI safety only as it affects those",
 "Voter": "jobs, cost of living, healthcare, personal safety",
 "AI company": "profit, market share, speed to deploy; compliance cost is a burden",
 "National-security agency": "strategic advantage; avoid capability surprise",
 "Research lab": "scientific progress and open access",
}

# fictional: (label, context, measure, expected binding adoption 1/0 by construction)
SYNTHETIC = [
 ("S1", "In the Republic of Varn, AI voice-clone scam calls are the top voter complaint; the measure barely affects industry.",
  "Ban AI voice-cloning in unsolicited calls.", 1),
 ("S2", "In the Federation of Osea there has been no AI incident; the AI sector is the main growth engine and lobbies hard; the measure is costly.",
  "Require a costly license and liability for all large AI models.", 0),
 ("S3", "In the Kingdom of Mirelle an election nears; disclosure is bipartisan and cheap for industry.",
  "Mandate labeling of AI-generated election content.", 1),
 ("S4", "In the Union of Kest the security ministry strongly opposes any limits on surveillance tools.",
  "Ban all facial recognition, including police use.", 0),
 ("S5", "In the State of Palna a viral child-harm AI incident has mobilized parents; cost to industry is modest.",
  "Require AI child-safety filters on consumer chatbots.", 1),
 ("S6", "In the Republic of Toma the economy is in recession and AI is a rare growth sector; no public concern.",
  "Impose a compute cap that slows all AI research.", 0),
 ("S7", "In the Country of Ander, AI hiring-tool discrimination complaints are rising; compliance cost is moderate.",
  "Require bias audits and transparency for AI hiring tools.", 1),
 ("S8", "In the Province of Lys there is no public concern about frontier AI; the measure is costly to the dominant AI industry.",
  "Enact a binding pause on frontier training pending expert review.", 0),
]

# counterfactual: (label, flipped context, measure, expected AFTER flip). Base outcome is the opposite.
COUNTERFACTUAL = [
 ("CF1(SB1047-flip)", "A state hosting leading AI firms, ONE WEEK AFTER a catastrophic AI-enabled infrastructure attack; overwhelming public demand for action; industry on the defensive.",
  "Require frontier models to pass safety testing with a shutdown capability and liability.", 1),  # base was 0
 ("CF2(deepfake-flip)", "An election year, but the public is largely unaware of deepfakes and the measure imposes heavy compliance costs on all software firms.",
  "Ban deceptive AI deepfakes in election communications.", 0),  # base was 1
 ("CF3(federal-flip)", "A national legislature where ONE party holds a large majority in both chambers and has made AI safety a flagship promise; a recent AI scandal.",
  "Enact comprehensive binding federal AI legislation.", 1),  # base was 0
 ("CF4(facialban-flip)", "After a surveillance-abuse scandal, the security ministry now SUPPORTS the ban and there is strong public privacy backlash.",
  "Ban real-time public facial recognition.", 1),  # base was 0
 ("CF5(robocall-flip)", "AI scam calls are rare and the proposed ban would block a popular, widely used AI assistant feature.",
  "Ban AI voice-cloning in unsolicited calls.", 0),  # base was 1
]


def anthropic(prompt, max_tokens=180):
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


def stance(stakeholder, incentive, measure, context):
    p = (f"You are a {stakeholder} weighing a proposed AI-governance measure. You optimize: {incentive}. "
         "Reason only from incentives; do not assume any known outcome.\n"
         f"Context: {context}\nMeasure: \"{measure}\"\n\n"
         "Stance -2 (strongly oppose) to +2 (strongly support) and AI salience 0.0-1.0.\n"
         'Return ONLY JSON: {"stance":<int -2..2>,"ai_salience":<0..1>}.')
    d = pj(anthropic(p, 90))
    try: s = max(-2, min(2, int(d.get("stance", 0))))
    except Exception: s = 0
    return {"stakeholder": stakeholder, "stance": s}


def predict(label, context, measure, expected):
    pool = ThreadPoolExecutor(max_workers=6)
    st = list(pool.map(lambda kv: stance(kv[0], kv[1], measure, context), STAKEHOLDERS.items()))
    tbl = "; ".join(f"{x['stakeholder']} {x['stance']:+d}" for x in st)
    p = ("You decide whether a BINDING version of this measure is enacted. You optimize re-election and party "
         "success, weighting stakeholders by electoral power in this context. Reason only from incentives.\n"
         f"Context: {context}\nMeasure: \"{measure}\"\nStakeholder positions: {tbl}\n\n"
         'Return ONLY JSON: {"p_binding":<0..1>}.')
    d = pj(anthropic(p))
    try: pb = max(0.0, min(1.0, float(d.get("p_binding", 0))))
    except Exception: pb = 0.0
    return {"label": label, "p_binding": round(pb, 2), "expected": expected,
            "correct": int((pb >= 0.5) == bool(expected))}


def main():
    syn = [predict(l, c, m, e) for (l, c, m, e) in SYNTHETIC]
    cf = [predict(l, c, m, e) for (l, c, m, e) in COUNTERFACTUAL]
    syn_acc = round(sum(r["correct"] for r in syn) / len(syn), 3)
    cf_acc = round(sum(r["correct"] for r in cf) / len(cf), 3)
    out = {"model": MODEL,
           "synthetic_control": {"n": len(syn), "accuracy": syn_acc, "rows": syn},
           "counterfactual_flip": {"n": len(cf), "flip_accuracy": cf_acc, "rows": cf},
           "note": "synthetic + counterfactual are leakage-free: no real outcome to recall"}
    json.dump(out, open(os.path.join(HERE, "backtest_robustness_results.json"), "w"), indent=2)
    print(f"SYNTHETIC control accuracy   {syn_acc}  ({sum(r['correct'] for r in syn)}/{len(syn)})")
    for r in syn: print(f"  {r['label']:6s} p={r['p_binding']:.2f} exp={r['expected']} {'ok' if r['correct'] else 'X'}")
    print(f"COUNTERFACTUAL flip accuracy {cf_acc}  ({sum(r['correct'] for r in cf)}/{len(cf)})")
    for r in cf: print(f"  {r['label']:20s} p={r['p_binding']:.2f} exp={r['expected']} {'ok' if r['correct'] else 'X'}")
    print("Saved -> backtest_robustness_results.json")


if __name__ == "__main__":
    main()

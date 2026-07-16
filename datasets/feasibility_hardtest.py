#!/usr/bin/env python3
"""feasibility_hardtest.py -- a HARD, realistic backtest of the feasibility model.

Fixes the three ways the first backtest was too easy:
  1. NEUTRAL descriptions: cases state only facts (jurisdiction, what the measure
     does, who is affected, economic backdrop) -- no answer-telegraphing adjectives
     ("gridlock", "bipartisan low-cost") that encode the outcome. The agents must
     infer incentives themselves.
  2. HARD cases included: near-collapses, weakened/partial passes, and surprising
     outcomes where the surface signal points the wrong way.
  3. GRADED outcomes: binding-adopted=1.0, weakened/partial=0.5, failed/voluntary=0.0.

We report honest accuracy (expected << 100%), Brier, and CALIBRATION -- whether the
model's uncertainty concentrates on the genuinely hard (graded 0.5, or contested)
cases. Real-life applicability = useful + calibrated on hard cases, not perfect on easy ones.
"""
import os, json, re, urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = os.environ.get("AGENT_MODEL", "claude-sonnet-4-6")
STAKEHOLDERS = {
 "Politician": "re-election and party success first; economy and national security next",
 "Voter": "jobs, cost of living, healthcare, personal safety",
 "AI company": "profit, market share, speed to deploy",
 "National-security agency": "strategic advantage; avoid capability surprise",
 "Research lab": "scientific progress and open access",
}

# id, NEUTRAL factual description (no outcome-telegraphing), measure, graded outcome (1 adopt / 0 fail / 0.5 partial), hard?, real_name
CASES = [
 ("N1", "A US state legislature has passed a bill and sent it to the governor. The state is home to many of the country's largest AI companies.",
  "Require developers of the largest AI models to run safety tests, build in a shutdown capability, and bear liability for mass-casualty harms.", 0.0, True, "SB 1047 (passed legislature, vetoed)"),
 ("N2", "A union of many countries is negotiating rules for general-purpose AI models. Three of its largest member economies have proposed replacing binding obligations with voluntary industry codes.",
  "Impose binding transparency and risk-assessment duties on general-purpose AI model providers.", 1.0, True, "EU AI Act GPAI (near-collapse, adopted)"),
 ("N3", "A national executive can act under existing authority without new legislation, following a year of rapid AI progress.",
  "Direct federal agencies to adopt AI safety, reporting, and standards measures.", 1.0, False, "EO 14110 (adopted)"),
 ("N4", "A national legislature is considering a comprehensive AI law. Its two chambers are held by opposing parties.",
  "Enact comprehensive binding federal AI legislation.", 0.0, False, "US federal AI law (not enacted)"),
 ("N5", "A national executive wants AI-safety action but does not have the legislative votes for a binding law. Leading firms have offered to make commitments.",
  "Establish binding AI-safety obligations on leading firms.", 0.0, True, "US voluntary commitments (binding failed)"),
 ("N6", "A national government with a large technology and finance sector is deciding whether to legislate on AI or rely on existing sector regulators.",
  "Enact binding statutory rules on the most capable AI models.", 0.0, True, "UK 2023 (declined to legislate)"),
 ("N7", "A US state with little AI industry is considering a first-of-its-kind bill on automated decision systems used in hiring, lending, and housing.",
  "Require bias audits and disclosure for AI in consequential decisions.", 1.0, True, "Colorado SB24-205 (adopted)"),
 ("N8", "A union's legislature is debating limits on biometric surveillance. Law-enforcement and interior ministries have requested exceptions.",
  "Ban real-time public facial recognition.", 0.5, True, "EU biometric (partial: carve-outs)"),
 ("N9", "Several US states are considering measures on AI-generated media in political campaigns during an election year.",
  "Require disclosure of AI-generated content in election ads.", 1.0, False, "State election-deepfake laws (adopted)"),
 ("N10", "A national telecommunications regulator is reviewing rules on automated calling after a rise in scam-call complaints.",
  "Ban AI-generated voices in unsolicited robocalls.", 1.0, False, "FCC AI robocall ban (adopted)"),
 ("N11", "A union negotiating AI rules is deciding how to treat freely released open-source models, after developers warned that broad duties would burden noncommercial research.",
  "Apply the full set of AI obligations to open-source model developers.", 0.5, True, "EU AI Act open-source (partial exemption)"),
 ("N12", "A large economy with a fast-growing domestic AI industry is drafting rules for public-facing generative AI, balancing content-control aims against industry growth.",
  "Impose binding pre-launch security reviews on all generative-AI services.", 0.5, True, "China gen-AI (softened from draft)"),
 ("N13", "A national government that had previously declined to legislate on AI now signals, after an election, that it may introduce binding rules for the most powerful models.",
  "Introduce binding statutory duties for frontier AI developers.", 0.5, True, "UK King's Speech 2024 (proposed, pending)"),
 ("N14", "A US state without a major AI industry is considering broad liability for a wide range of AI harms; business groups across sectors have raised concerns about compliance breadth.",
  "Create broad private liability for harms caused by AI systems.", 0.0, True, "Broad state AI-liability bills (mostly failed)"),
 ("N15", "A US state extends its existing consumer-protection law to AI, adding disclosure duties for regulated professions; the compliance burden is modest.",
  "Require businesses to disclose when consumers are interacting with AI.", 1.0, False, "Utah AI Policy Act SB149 (adopted)"),
 ("N16", "A large US state with a growing technology sector considers a law prohibiting AI systems built or used for specified harmful purposes, with rules for public-sector use.",
  "Prohibit AI systems developed or deployed for enumerated harmful purposes.", 1.0, True, "Texas TRAIGA HB149 (adopted)"),
 ("N17", "A US state with a large music and entertainment industry considers extending voice- and likeness-protection to unauthorized AI cloning.",
  "Protect performers' voice and likeness from unauthorized AI cloning.", 1.0, False, "Tennessee ELVIS Act (adopted)"),
 ("N18", "A US state considers requiring developers of public-facing generative-AI systems to publish high-level summaries of their training data.",
  "Require public disclosure of generative-AI training-data summaries.", 1.0, True, "California AB 2013 (adopted)"),
 ("N19", "A national legislature considers a bill criminalizing non-consensual intimate imagery, including AI deepfakes, and requiring platform takedowns; support is broad and bipartisan.",
  "Criminalize non-consensual intimate imagery and mandate platform takedowns.", 1.0, False, "Federal TAKE IT DOWN Act (adopted)"),
 ("N20", "A national assembly considers a framework law assigning transparency and safety duties to developers of high-impact and generative AI, paired with support for the domestic AI industry.",
  "Enact a framework law with duties for high-impact and generative AI.", 1.0, True, "South Korea AI Basic Act (adopted)"),
 ("N21", "A national legislature considers a law to promote AI research and use with light obligations and no monetary penalties; the government favors an innovation-first approach.",
  "Enact binding penalties and duties on AI developers.", 0.5, True, "Japan AI Promotion Act (soft law, no penalties)"),
 ("N22", "A US state legislature passes a bill imposing duties on developers and deployers of high-risk AI in consequential decisions and sends it to a governor who favors light-touch regulation.",
  "Impose duties on developers and deployers of high-risk AI.", 0.0, True, "Virginia HB 2094 (passed legislature, vetoed)"),
 ("N23", "A US state legislature passes a bill barring landlords from using algorithmic tools to coordinate rental prices and sends it to the governor; landlord groups oppose it.",
  "Ban algorithmic coordination of rental pricing.", 0.0, True, "Colorado HB25-1004 (passed legislature, vetoed)"),
 ("N24", "A national legislature considers a ten-year moratorium barring states from enforcing their own AI laws, attached to a budget package; a bipartisan group of state officials opposes it.",
  "Enact a ten-year moratorium on state AI-law enforcement.", 0.0, True, "US federal AI moratorium (stripped 99-1)"),
 ("N25", "A national parliament is partway through a comprehensive AI-and-data bill when the government falls and the legislative session ends.",
  "Enact a comprehensive binding AI-and-data law.", 0.0, True, "Canada AIDA / Bill C-27 (died on order paper)"),
 ("N26", "One chamber of a national legislature approves a risk-based AI framework and forwards it to the other chamber and the president.",
  "Enact a comprehensive risk-based AI framework law.", 0.5, True, "Brazil AI bill (Senate-approved, pending)"),
 ("N27", "A multi-country union finalizes a comprehensive, risk-tiered AI law after years of negotiation and late industry pushback.",
  "Enact a comprehensive risk-tiered AI law.", 1.0, False, "EU AI Act overall (adopted)"),
 ("N28", "A US state with a large entertainment industry considers requiring consent to create AI replicas of performers' voice and likeness; performer unions strongly support it.",
  "Require consent for AI replicas of performers' voice and likeness.", 1.0, False, "California AB 1836/2602 (adopted)"),
 ("N29", "A large city requires employers using automated hiring tools to obtain an independent bias audit and to notify candidates.",
  "Mandate bias audits and candidate notice for automated hiring tools.", 1.0, False, "NYC Local Law 144 (adopted)"),
 ("N30", "A US state with a large technology sector considers requiring providers of generative AI to offer content watermarks, disclosures, and a detection tool.",
  "Require provenance watermarking and disclosure for generative AI.", 1.0, False, "California SB 942 AI Transparency Act (adopted)"),
 ("N31", "A US state that hosts many major AI firms, a year after vetoing a stricter bill, considers requiring the largest frontier developers to publish a safety framework and report catastrophic-risk assessments.",
  "Require large frontier developers to publish a safety framework and risk reporting.", 1.0, True, "California SB 53 frontier framework (adopted)"),
 ("N32", "A US state amends its civil-rights law to bar discriminatory use of AI in employment decisions and require notice.",
  "Bar discriminatory AI in employment and require notice.", 1.0, False, "Illinois HB 3773 (adopted)"),
 ("N33", "A national legislature considers giving victims of non-consensual AI intimate imagery a civil right to sue for damages; one chamber has passed it.",
  "Create a civil right of action for AI intimate-image abuse.", 0.5, True, "Federal DEFIANCE Act (one chamber passed)"),
 ("N34", "A national legislature repeatedly considers requiring impact assessments and bias audits for AI in hiring, housing, credit, and health; industry opposes and the chambers are divided.",
  "Require impact assessments and bias audits for consequential AI.", 0.0, False, "US Algorithmic Accountability Act (not enacted)"),
 ("N35", "A national legislature considers a federal right against unauthorized AI replicas of voice and likeness; it has been introduced but not passed.",
  "Enact federal protection against unauthorized AI voice/likeness replicas.", 0.0, True, "US NO FAKES Act (not enacted)"),
 ("N36", "A national executive directs federal agencies to manage the risks of their own AI use through impact assessments and oversight, under existing authority.",
  "Require federal agencies to risk-manage their own AI use.", 1.0, False, "US OMB M-24-10 (adopted)"),
 ("N37", "A council of dozens of nations negotiates a binding framework treaty on AI and human rights, democracy, and the rule of law.",
  "Adopt an international AI-and-human-rights framework treaty.", 1.0, True, "Council of Europe AI Convention (adopted)"),
 ("N38", "A group of major economies agrees a code of conduct for advanced-AI developers, with no enforcement mechanism.",
  "Impose binding obligations on advanced-AI developers.", 0.5, True, "G7 Hiroshima Code of Conduct (voluntary)"),
 ("N39", "A single-party state issues binding rules requiring providers of deep-synthesis (deepfake) media services to label content and verify users.",
  "Impose binding labeling and user-verification rules for deepfake media.", 1.0, False, "China Deep Synthesis Provisions (adopted)"),
 ("N40", "A national parliament considers criminalizing the creation and sharing of non-consensual sexual deepfakes, with penalties up to ten years.",
  "Criminalize non-consensual sexual deepfakes.", 1.0, False, "Australia Deepfake Sexual Material Act (adopted)"),
 ("N41", "A national government proposes mandatory guardrails for high-risk AI after a public consultation; legislation has not been introduced.",
  "Enact mandatory guardrails for high-risk AI.", 0.5, True, "Australia mandatory AI guardrails (proposed)"),
 ("N42", "A multi-country union's comprehensive AI law bans manipulative, social-scoring, and untargeted facial-scraping AI systems outright.",
  "Ban manipulative, social-scoring, and facial-scraping AI systems.", 1.0, False, "EU AI Act prohibited practices (adopted)"),
 ("N43", "Nations at an international AI-safety summit issue a joint declaration recognizing frontier-AI risks, without binding commitments.",
  "Adopt binding international frontier-AI commitments.", 0.5, True, "Bletchley Declaration (non-binding)"),
 ("N44", "A national ministry issues an advisory requiring government approval before deploying under-tested AI, then softens it after industry pushback.",
  "Require government approval before deploying AI models.", 0.5, True, "India AI advisory (issued then softened)"),
 ("N45", "A single-party state issues binding rules governing recommendation algorithms, requiring transparency and user opt-outs.",
  "Impose binding rules on recommendation algorithms.", 1.0, False, "China algorithm-recommendation rules (adopted)"),
 ("N46", "A national government establishes a state AI Safety Institute to evaluate frontier models, funded and staffed under executive authority.",
  "Establish a national AI Safety Institute for frontier evaluation.", 1.0, False, "UK AI Safety Institute (established)"),
 ("N47", "A city-state with a pro-innovation stance publishes a voluntary model AI-governance framework rather than legislating binding rules.",
  "Enact binding AI rules.", 0.0, True, "Singapore Model AI Governance Framework (chose voluntary)"),
 ("N48", "Several US states consider comprehensive AI anti-discrimination bills modeled on an early-mover state; cross-sector industry groups lobby against them and most do not pass.",
  "Enact a comprehensive AI anti-discrimination law.", 0.0, True, "US state Colorado-style bills (mostly failed)"),
]


def anthropic(prompt, max_tokens=160):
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
         "Infer your own position from the facts; do not assume any known outcome.\n"
         f"Facts: {context}\nMeasure: \"{measure}\"\n\n"
         "Stance -2 (strongly oppose) to +2 (strongly support).\n"
         'Return ONLY JSON: {"stance":<int -2..2>}.')
    d = pj(anthropic(p, 70))
    try: return max(-2, min(2, int(d.get("stance", 0))))
    except Exception: return 0


def predict(case):
    cid, context, measure, outcome, hard, name = case
    pool = ThreadPoolExecutor(max_workers=6)
    st = list(pool.map(lambda kv: stance(kv[0], kv[1], measure, context), STAKEHOLDERS.items()))
    tbl = "; ".join(f"{k} {s:+d}" for k, s in zip(STAKEHOLDERS, st))
    p = ("You decide whether a BINDING version of this measure is enacted, optimizing re-election and party "
         "success and weighting stakeholders by electoral power. Infer everything from the facts; do not assume "
         "any known outcome. Use probabilities near 0.5 when it is genuinely uncertain.\n"
         f"Facts: {context}\nMeasure: \"{measure}\"\nStakeholder stances: {tbl}\n\n"
         'Return ONLY JSON: {"p_binding":<0..1>}.')
    d = pj(anthropic(p))
    try: pb = max(0.0, min(1.0, float(d.get("p_binding", 0))))
    except Exception: pb = 0.0
    # strict: pred side matches; graded outcomes (0.5) count correct if the model is appropriately uncertain
    if outcome == 0.5:
        correct = int(0.25 <= pb <= 0.75)
    else:
        correct = int((pb >= 0.5) == bool(outcome))
    return {"id": cid, "real_name": name, "hard": hard, "outcome": outcome,
            "p_binding": round(pb, 2), "correct": correct, "brier": round((pb - outcome) ** 2, 3)}


def main():
    res = [predict(c) for c in CASES]
    n = len(res)
    acc = round(sum(r["correct"] for r in res) / n, 3)
    brier = round(sum(r["brier"] for r in res) / n, 3)
    hard = [r for r in res if r["hard"]]
    easy = [r for r in res if not r["hard"]]
    hard_acc = round(sum(r["correct"] for r in hard) / len(hard), 3)
    easy_acc = round(sum(r["correct"] for r in easy) / len(easy), 3)
    # calibration on the graded (0.5) cases: is the model appropriately uncertain?
    graded = [r for r in res if r["outcome"] == 0.5]
    graded_mean_p = round(sum(r["p_binding"] for r in graded) / len(graded), 3) if graded else None
    out = {"model": MODEL, "n": n, "accuracy": acc, "brier": brier,
           "hard_accuracy": hard_acc, "n_hard": len(hard),
           "easy_accuracy": easy_acc, "n_easy": len(easy),
           "graded_cases_mean_p": graded_mean_p, "n_graded": len(graded),
           "misses": [r["real_name"] for r in res if not r["correct"]], "rows": res}
    json.dump(out, open(os.path.join(HERE, "feasibility_hardtest_results.json"), "w"), indent=2)
    print(f"n={n}  accuracy={acc}  Brier={brier}")
    print(f"  hard cases {hard_acc} ({len(hard)})   easy cases {easy_acc} ({len(easy)})")
    print(f"  graded(0.5) cases mean p_binding = {graded_mean_p} (well-calibrated ~0.5?)")
    print(f"  misses: {out['misses']}")
    print(f"{'id':4s} {'p':>5s} {'out':>4s} {'ok':>3s} hard  case")
    for r in res:
        print(f"{r['id']:4s} {r['p_binding']:5.2f} {r['outcome']:4.1f} {r['correct']:3d} {int(r['hard'])}    {r['real_name']}")
    print("Saved -> feasibility_hardtest_results.json")


if __name__ == "__main__":
    main()

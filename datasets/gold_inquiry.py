#!/usr/bin/env python3
"""gold_inquiry.py -- a GOLD anchor for the bottleneck label, built from official
government inquiry / root-cause reports that explicitly diagnose why a governance
measure failed. Unlike silver (our own rules on incident attributes), the failed
link here is named by an independent authority.

For each case we record: neutral facts (no official conclusion stated), the official
report + its stated failure, the gold closure link, and Cast's own coded bottleneck.
We then (a) run a blind LLM 6-way closure-link prediction on the neutral facts and
(b) compare Cast's codebook label -- both against the official gold.

Leakage note: the model sees only the neutral facts, never the report's conclusion.
The gold set is small (n=8, the corpus cases that have authoritative inquiries) and
deliberately spans links; it is an anchor, not a large benchmark.
"""
import os, json, re, urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = os.environ.get("AGENT_MODEL", "claude-sonnet-4-6")
LINKS = ["coverage", "verification", "enforcement", "timeliness", "containment", "resilience"]
DEFS = ("coverage=the decisive actor is outside the rule's scope; "
        "verification=compliance cannot be independently checked; "
        "enforcement=violations carry no consequence / no authority to compel action; "
        "timeliness=the response is too slow for how fast the hazard moves; "
        "containment=the capability cannot be recalled once released; "
        "resilience=no fallback, so one fault cascades system-wide.")

# id, neutral facts (no official conclusion), official report + stated failure, gold link, cast coded link, real_name
CASES = [
 ("G1", "A national aviation regulator delegated part of aircraft safety certification to the manufacturer's own employees. A new flight-control system was certified and later implicated in two fatal crashes.",
  "US House T&I Committee (2020) + DOT OIG: the certifier was the regulated party (ODA conflict of interest); the regulator could not independently check the design.",
  "verification", "verification", "Boeing 737 MAX"),
 ("G2", "A national nuclear regulator oversaw plant operators. A coastal plant's flood defenses proved inadequate in a tsunami, causing meltdowns; the regulator and the operator had close ties.",
  "National Diet of Japan NAIIC (2012): 'the regulators were captured by the power companies'; a man-made disaster from failure to enforce safety on operators.",
  "enforcement", "resilience", "Fukushima"),
 ("G3", "Grid reliability was governed by voluntary industry standards with no penalties. A local line fault cascaded into a multi-state blackout.",
  "US-Canada Power System Outage Task Force (2004): top recommendation was mandatory, enforceable reliability standards with penalties, replacing voluntary ones.",
  "enforcement", "resilience", "Northeast blackout 2003"),
 ("G4", "An international health body can declare a public-health emergency to mobilize a global response. During an outbreak, the declaration came months after the outbreak was spreading.",
  "WHO Ebola Interim Assessment Panel (2015): 'significant and unjustifiable delays occurred in the declaration of a PHEIC'.",
  "timeliness", "timeliness", "Ebola PHEIC delay"),
 ("G5", "Financial regulators supervised banks, but large parts of mortgage securitization and derivatives trading grew outside binding oversight; the sector then collapsed.",
  "Financial Crisis Inquiry Commission (2011): 'widespread failures in financial regulation and supervision'; pervasive permissiveness and unregulated markets.",
  "enforcement", "verification", "2008 financial crisis"),
 ("G6", "Equity markets had no uniform cross-market trading halts. A single large automated sell order triggered a rapid cascade among high-frequency traders and a sudden crash.",
  "SEC-CFTC joint report (2010): a market so fragmented and fragile a single trade cascaded; the fix adopted was cross-market circuit breakers.",
  "resilience", "resilience", "2010 flash crash"),
 ("G7", "A domestic law governs telecommunications security. A foreign state's hackers, operating outside the country's jurisdiction, breached multiple domestic telecom providers.",
  "US government / CISA (2024): the decisive actor is a foreign state beyond domestic legal reach.",
  "coverage", "coverage", "Salt Typhoon"),
 ("G8", "Export controls prohibited the direct sale of nuclear-weapon technology. A scientist transferred centrifuge technology to other states through intermediaries and third countries.",
  "Official investigations (ISIS/IAEA): export controls covered direct sales but not transfers via intermediaries and third countries.",
  "coverage", "leakage", "A.Q. Khan network"),
 # external algorithmic-governance gold cases (not in the 57-case corpus; codebook label n/a)
 ("G9", "A national tax authority used an automated risk model to flag families for benefits-fraud investigation; the model used nationality as an input, tens of thousands were wrongly accused, and their appeals went unheard.",
  "Netherlands parliamentary inquiry (2020) + human-rights board: discriminatory automated profiling with no effective check or appeal; an 'erosion of legal protection'.",
  "verification", "", "Dutch childcare-benefits algorithm (toeslagenaffaire)"),
 ("G10", "A welfare agency computed debts by averaging annual income across fortnights and issued automated debt notices, shifting the burden of proof onto recipients.",
  "Australia Royal Commission into Robodebt (2023): the income-averaged debts were unlawful and 'essentially unfair'; the automated figures were never verified against actual income.",
  "verification", "", "Robodebt (Australia)"),
 ("G11", "A postal service prosecuted hundreds of branch operators for accounting shortfalls shown by its software, treating the software's figures as reliable despite known defects.",
  "UK Post Office Horizon Inquiry (2025): wrongful convictions on flawed software output; defects known since 1999 were concealed and never independently audited.",
  "verification", "", "Post Office Horizon (UK)"),
]


def anthropic(prompt, max_tokens=150):
    body = {"model": MODEL, "max_tokens": max_tokens, "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request("https://api.anthropic.com/v1/messages",
        data=json.dumps(body).encode(),
        headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01",
                 "content-type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=120) as r:
        d = json.loads(r.read().decode("utf-8", "replace"))
    return "".join(b.get("text", "") for b in d.get("content", []))


def predict_link(facts):
    p = ("Which SINGLE governance closure link most failed here? Choose one of: " + ", ".join(LINKS) + ".\n"
         f"Definitions: {DEFS}\n\nFacts: {facts}\n\n"
         'Return ONLY JSON: {"link":"<one>"}.')
    o = anthropic(p)
    m = re.search(r"\{.*\}", o, re.S)
    try:
        lab = str(json.loads(m.group(0)).get("link", "")).lower().strip()
        return lab if lab in LINKS else ""
    except Exception:
        return ""


def main():
    pool = ThreadPoolExecutor(max_workers=6)
    preds = list(pool.map(lambda c: predict_link(c[1]), CASES))
    rows, llm_hit, cast_hit, cast_n = [], 0, 0, 0
    for (cid, facts, report, gold, cast, name), pred in zip(CASES, preds):
        lo = int(pred == gold); co = int(cast == gold) if cast else None
        llm_hit += lo
        if cast:
            cast_hit += co; cast_n += 1
        rows.append({"id": cid, "real_name": name, "gold": gold, "cast_coded": cast or "(external)",
                     "llm_blind": pred, "llm_match": lo, "cast_match": co, "report": report})
    n = len(CASES)
    out = {"model": MODEL, "n": n,
           "llm_blind_vs_gold": round(llm_hit / n, 3),
           "cast_codebook_vs_gold": round(cast_hit / cast_n, 3), "cast_codebook_n": cast_n,
           "note": "gold = failed closure link named by an official inquiry; model sees only neutral facts. "
                   "G9-G11 are external algorithmic-governance cases (not in the 57-corpus), so the codebook metric is over the 8 corpus cases.",
           "rows": rows}
    json.dump(out, open(os.path.join(HERE, "gold_inquiry_results.json"), "w"), indent=2)
    print(f"n={n}  LLM-blind vs gold {out['llm_blind_vs_gold']}   Cast-codebook vs gold {out['cast_codebook_vs_gold']} (over {cast_n} corpus cases)")
    print(f"{'id':4s} {'gold':12s} {'cast':12s} {'llm':12s}  case")
    for r in rows:
        print(f"{r['id']:4s} {r['gold']:12s} {r['cast_coded']:12s} {r['llm_blind']:12s}  {r['real_name']}")
    print("Saved -> gold_inquiry_results.json")


if __name__ == "__main__":
    main()

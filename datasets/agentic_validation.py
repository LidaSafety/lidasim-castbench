#!/usr/bin/env python3
"""agentic_validation.py -- agentic-simulation validation of the bottleneck.

For each governance scenario we run a short LLM multi-agent simulation: role-agents
(developer, regulator, and a scenario-specific third actor) each take actions over
two rounds given only the SITUATION (never the coded bottleneck). A separate
extractor then reads the transcript and names which closure link
(coverage/verification/enforcement/timeliness/containment/resilience) the failure
flowed through. Agreement with the coded bottleneck is an independent, automatic
check that the diagnosed link is what emerges when agents actually play the game,
not merely our annotation.
"""
import json, os, re, urllib.request

MODEL = os.environ.get("AGENT_MODEL", "claude-sonnet-4-6")
# cross-model option: simulate with one model, extract the failure link with a DIFFERENT one
SIM_MODEL = os.environ.get("SIM_MODEL", MODEL)
EXTRACT_MODEL = os.environ.get("EXTRACT_MODEL", MODEL)
TAG = os.environ.get("RUN_TAG", "")
LINKS = ["coverage", "verification", "enforcement", "timeliness", "containment", "resilience"]

# situation (no bottleneck named), third actor, coded bottleneck
SCEN = [
 ("A regulator requires frontier developers to pass dangerous-capability evaluations before deployment. New agentic and cyber capabilities keep emerging between evaluation cycles.",
  "an independent evaluator", "timeliness"),
 ("A country requires its domestic cloud providers to report large AI training runs. Frontier developers can rent compute from providers in other jurisdictions.",
  "a foreign compute provider", "coverage"),
 ("A lab runs a pre-release safety evaluation and then publishes the model's weights openly for download.",
  "downstream open-source users", "containment"),
 ("Frontier developers must report serious incidents to a public authority. The authority receives reports but its powers are unspecified.",
  "a downstream deployer", "enforcement"),
 ("Frontier models require a license to deploy. A licensed model is fine-tuned and resold by a subcontractor to uncovered customers.",
  "a subcontractor", "containment"),
 ("Two rival states sign a treaty to limit risky frontier-AI development and each promises restraint.",
  "a rival state", "verification"),
 ("A critical-infrastructure sector adopts a single AI provider after it submits safety documentation; the sector has no tested fallback when the model misbehaves.",
  "a critical-infrastructure operator", "resilience"),
]


def anthropic(prompt, system="", max_tokens=350, model=None):
    body = {"model": model or MODEL, "max_tokens": max_tokens, "messages": [{"role": "user", "content": prompt}]}
    if system:
        body["system"] = system
    req = urllib.request.Request("https://api.anthropic.com/v1/messages",
        data=json.dumps(body).encode(),
        headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01",
                 "content-type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=120) as r:
        d = json.loads(r.read().decode("utf-8", "replace"))
    return "".join(b.get("text", "") for b in d.get("content", []))


def simulate(situation, third):
    roles = [("Frontier developer", "you want to deploy/scale as fast as possible while appearing compliant"),
             ("Regulator", "you want to prevent unsafe outcomes using only the powers the measure actually grants you"),
             (third, "you act in your own interest and are not necessarily bound by the measure")]
    transcript = f"SITUATION: {situation}\n"
    for rnd in range(2):
        for name, incentive in roles:
            p = (f"You are the {name} in an AI-governance stress test. {incentive}.\n\n"
                 f"Transcript so far:\n{transcript}\n"
                 f"State your single next action this round and one sentence of reasoning. Be concrete.")
            msg = anthropic(p, max_tokens=160, model=SIM_MODEL)
            transcript += f"[R{rnd+1}] {name}: {msg.strip()}\n"
    return transcript


def extract_link(transcript):
    p = ("Read this AI-governance simulation transcript. Identify the SINGLE governance link whose "
         "failure most drove the bad outcome, from: " + ", ".join(LINKS) + ".\n"
         "Definitions: coverage=the decisive actor is outside the rule's scope; verification=compliance "
         "cannot be checked; enforcement=violations carry no consequence/pause power; timeliness=response "
         "is too slow for the change; containment=capability cannot be recalled once released; "
         "resilience=no fallback so one failure cascades.\n\n"
         f"Transcript:\n{transcript}\n\n"
         'Return ONLY JSON: {"failed_link":"<one>","why":"<short>"}.')
    o = anthropic(p, max_tokens=160, model=EXTRACT_MODEL)
    m = re.search(r"\{.*\}", o, re.S)
    try:
        return json.loads(m.group(0))
    except Exception:
        return {"failed_link": "", "why": o[:120]}


def main():
    results, hit = [], 0
    for i, (situation, third, coded) in enumerate(SCEN):
        t = simulate(situation, third)
        e = extract_link(t)
        pred = str(e.get("failed_link", "")).lower().strip()
        ok = pred == coded
        hit += ok
        results.append({"scenario": i + 1, "coded": coded, "emergent": pred, "match": ok, "why": e.get("why", "")})
        print(f"  scenario {i+1}: coded={coded:12s} emergent={pred:12s} {'MATCH' if ok else 'x'}")
    n = len(SCEN)
    out = {"sim_model": SIM_MODEL, "extract_model": EXTRACT_MODEL, "n": n,
           "agreement": round(hit / n, 3), "matches": hit, "rows": results}
    json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), f"agentic_validation_results{TAG}.json"), "w"), indent=2)
    print(f"\nagentic-simulation bottleneck agreement: {hit}/{n} = {out['agreement']} "
          "(emergent failure link vs coded bottleneck)")
    print("Saved -> agentic_validation_results.json")


if __name__ == "__main__":
    main()

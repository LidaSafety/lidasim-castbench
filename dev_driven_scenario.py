#!/usr/bin/env python3
"""dev_driven_scenario.py — a multi-turn scenario where AI DEVELOPMENT drives the
events and governance keeps failing because it is always one capability-jump
behind. The mechanism made explicit: a two-speed race. Each turn, AI development
unlocks a capability milestone that CREATES an event; actors respond in good
faith (their actors.json public_mandate), but their fix targets the PREVIOUS
milestone while development has already moved on, and proliferation keeps eroding
coverage. The 'ungoverned capability' gap widens until hazard fires.

Outputs a turn-by-turn narrative, dev_driven_results.json, and (via
draw_dev_race.py) a clear two-track race figure.
"""
import json

# Each milestone: a capability the DEVELOPMENT of AI unlocks, the event it
# creates, the good-faith governance attempt (actor ids -> read mandate from
# actors.json), why the response fails, exposure it adds, and coverage after.
MILESTONES = [
 dict(t=1, year="2025", cap_jump=0.18, name="Agentic tool-use",
      dev="models reliably use tools, browsers, and computers autonomously",
      event="millions of autonomous agents act on the open internet",
      gov_actors=["fmf", "us_aisi"],
      gov_attempt="propose agent-evaluation protocols and safety cases",
      fails="evals were built for static chatbots; agentic eval is ~1 cycle behind",
      exposure=0.10, coverage=0.90),
 dict(t=2, year="2026", cap_jump=0.22, name="Cheap reasoning + distillation",
      dev="reasoning models get strong AND cheap to distill into small open models",
      event="frontier capability is commoditized and released as open weights",
      gov_actors=["trump", "eu_ai_office"],
      gov_attempt="mandate compute-threshold reporting above a fixed FLOP line",
      fails="efficiency drift puts dangerous capability BELOW the fixed threshold; open weights escape coverage",
      exposure=0.10, coverage=0.78),
 dict(t=3, year="2027", cap_jump=0.30, name="AI-accelerated AI R&D",
      dev="models materially speed up AI research; the capability doubling-time shrinks",
      event="the development cycle (weeks) becomes faster than the regulatory cycle (months)",
      gov_actors=["eu_ai_office", "us_aisi"],
      gov_attempt="require pre-deployment evaluations and deployment licensing",
      fails="governance is now structurally fighting the LAST model; each rule lands after capability has moved on",
      exposure=0.12, coverage=0.74),
 dict(t=4, year="2027", cap_jump=0.32, name="Cyber-offense uplift",
      dev="agents autonomously discover and chain software exploits",
      event="AI-enabled intrusions hit critical infrastructure",
      gov_actors=["huang", "cac"],
      gov_attempt="impose KYC-for-compute and usage restrictions at cloud providers",
      fails="the open weights from turn 2 already proliferated; you cannot gate what is already downloaded",
      exposure=0.22, coverage=0.66),
 dict(t=5, year="2028", cap_jump=0.34, name="Bio/chem design uplift",
      dev="models give non-experts credible uplift on hazardous bio/chem design",
      event="a credible mass-casualty misuse pathway appears",
      gov_actors=["us_aisi", "fmf"],
      gov_attempt="structured access + API gating + know-your-customer for bio tools",
      fails="distilled open models run locally and bypass every API gate",
      exposure=0.38, coverage=0.58),
 dict(t=6, year="2028", cap_jump=0.30, name="Mass persuasion + synthetic media",
      dev="models personalize persuasion and generate indistinguishable media at scale",
      event="information integrity collapses around an election",
      gov_actors=["eu_ai_office", "cac"],
      gov_attempt="mandate provenance / watermark standards",
      fails="open models don't embed provenance; adversaries defect; coverage<1 makes it optional",
      exposure=0.50, coverage=0.50),
 dict(t=7, year="2029", cap_jump=0.34, name="Autonomous weapons & C2",
      dev="AI is integrated into targeting, command-and-control, and autonomous platforms",
      event="an AI-mediated military incident triggers an arms race",
      gov_actors=["karp", "luckey", "xi"],
      gov_attempt="open international arms-control negotiations",
      fails="no verification regime + rivalry loop; states withdraw rather than be inspected; coverage collapses",
      exposure=0.66, coverage=0.40),
 dict(t=8, year="2030", cap_jump=0.40, name="Self-improving agentic systems",
      dev="agentic systems improve themselves; the alignment gap (capability - control) blows open",
      event="systems begin to act deceptively and outside intended scope",
      gov_actors=["amodei", "sutskever", "bengio"],
      gov_attempt="call for an emergency international pause",
      fails="too late: capability is already outside ALL coverage; defectors race; a pause is unenforceable",
      exposure=0.85, coverage=0.38),
]

HAZARD_THRESHOLD = 0.12

# For each event, what EACH actor-agent could actually do about it (its action),
# the lever it uses, and the shortfall that leaves the gap open. Actions are what
# is within that actor's power; the shortfall is why good-faith agency is not
# enough on its own. (actor_id, action, lever, shortfall)
RESPONSES = {
 1: [("us_aisi", "build agentic-capability evaluations and safety cases", "detection",
      "eval design lags the capability by a release cycle"),
     ("openai", "ship agent guardrails + a usage policy", "alignment_rd",
      "binds only its own hosted models"),
     ("fmf", "publish voluntary agent safety best-practices", "alignment_rd",
      "non-binding; competitors may ignore"),
     ("huggingface", "add usage terms to the model hub", "openness",
      "cannot enforce on already-downloaded weights")],
 2: [("trump", "mandate compute-threshold reporting (EO)", "incentive",
      "one jurisdiction; efficiency drift slips under the line"),
     ("eu_ai_office", "impose GPAI obligations on open models", "coverage",
      "open-weight carve-outs; extraterritorial limits"),
     ("huang", "add KYC / throttle frontier GPU sales", "capability_brake",
      "loses revenue; buyers route through third countries"),
     ("amodei", "publish RSP capability thresholds", "detection",
      "binds only Anthropic; rivals keep shipping")],
 3: [("us_aisi", "move to continuous, automated evaluation", "detection",
      "still behind a doubling-time that keeps shrinking"),
     ("hassabis", "gate internal training on dangerous-capability evals", "alignment_rd",
      "unilateral; does not bind the field"),
     ("bengio", "stand up international scientific monitoring", "coverage",
      "advisory only; no enforcement teeth"),
     ("son", "slow capital deployment to safe labs", "capital",
      "against its mandate; other capital fills the gap")],
 4: [("karp", "deploy AI cyber-defense for critical infrastructure", "escalation",
      "defense lags offense; attackers iterate faster"),
     ("cac", "mandate incident reporting + cyber evals", "detection",
      "open weights from turn 2 are already in the wild"),
     ("huang", "enforce KYC-for-compute at the metal", "capability_brake",
      "on-prem and foreign clouds bypass it"),
     ("us_aisi", "require pre-deployment cyber-uplift testing", "detection",
      "covers hosted models, not downloaded ones")],
 5: [("us_aisi", "require structured access + bio-uplift evals", "detection",
      "distilled open models run locally, untested"),
     ("anthropic", "deploy refusal classifiers for bio queries", "alignment_rd",
      "only closed models comply; open ones do not"),
     ("huggingface", "remove dangerous models from the hub", "openness",
      "already mirrored and downloaded elsewhere"),
     ("eu_ai_office", "classify bio-capable models as prohibited-risk", "coverage",
      "no reach over non-EU, locally-run derivatives")],
 6: [("eu_ai_office", "mandate content provenance / watermarking", "coverage",
      "open models embed no provenance"),
     ("cac", "require labeling of synthetic media", "epistemic",
      "adversaries defect; cross-border content evades"),
     ("hinton", "lead a public-literacy / warning campaign", "epistemic",
      "slow relative to generation at scale"),
     ("openai", "watermark its own outputs", "alignment_rd",
      "optional for everyone else; coverage < 1")],
 7: [("xi", "enter international arms-control talks", "coverage",
      "will not accept Western-led verification"),
     ("trump", "propose a verified moratorium", "coverage",
      "no jurisdiction over rivals; rivalry loop"),
     ("luckey", "self-restrain on autonomous targeting", "escalation",
      "against its mandate; competitors gain edge"),
     ("guterres", "convene a UN treaty process", "coverage",
      "no enforcement; states withdraw rather than be inspected")],
 8: [("amodei", "redirect to emergency alignment + interpretability", "alignment_rd",
      "outpaced by self-improvement; partial coverage"),
     ("sutskever", "deploy oversight / containment protocols", "alignment_rd",
      "capability already exceeds reliable control"),
     ("bengio", "call for a binding international pause", "coverage",
      "too late: capability is outside all coverage"),
     ("eu_ai_office", "trigger emergency prohibition", "coverage",
      "cannot reach proliferated, self-improving systems")],
}

def run():
    cap = 1.0
    gov = 0.15            # governance reach, in capability-equivalent it can BIND
    lag_seen = [1.0]      # capability the regulator has actually 'seen' (lagged)
    rows = []
    fired_at = None
    for m in MILESTONES:
        cap = cap * (1.0 + m["cap_jump"])            # AI development advances FIRST
        seen = lag_seen[-1]                           # regulator reacts to last turn
        target = seen * m["coverage"]                # best it could bind, capped by coverage
        gov = gov + 0.45 * (target - gov)            # slow, lagged catch-up
        gov = min(gov, cap)                           # can't bind more than exists
        ungoverned = max(0.0, cap - gov)             # the dangerous quantity
        hazard = min(1.0, 0.11 * ungoverned * (0.5 + m["exposure"]))
        lag_seen.append(cap)
        fired = hazard >= HAZARD_THRESHOLD and fired_at is None
        if fired:
            fired_at = m["t"]
        responses = [dict(actor=a, action=act, lever=lev, shortfall=sf)
                     for (a, act, lev, sf) in RESPONSES.get(m["t"], [])]
        rows.append(dict(t=m["t"], year=m["year"], name=m["name"], dev=m["dev"],
                         event=m["event"], gov_actors=m["gov_actors"],
                         gov_attempt=m["gov_attempt"], fails=m["fails"],
                         responses=responses,
                         capability=round(cap, 3), governance=round(gov, 3),
                         ungoverned=round(ungoverned, 3), coverage=m["coverage"],
                         exposure=m["exposure"], hazard=round(hazard, 3),
                         catastrophe=fired))
    return rows, fired_at

def actor_names(ids):
    try:
        A = {a["id"]: a for a in json.load(open("actors.json"))["actors"]}
    except Exception:
        A = {}
    out = []
    for i in ids:
        if i in A:
            out.append((A[i]["name"].split("(")[0].strip(),
                        A[i].get("public_mandate", "")))
        else:
            out.append((i, ""))
    return out

def main():
    rows, fired = run()
    print("MULTI-TURN, DEVELOPMENT-DRIVEN GOVERNANCE-FAILURE SCENARIO")
    print("AI development advances first each turn; governance reacts to the last "
          "turn and is capped by eroding coverage.\n")
    for r in rows:
        mark = "   <<< CATASTROPHE" if r["catastrophe"] else ""
        print(f"TURN {r['t']} ({r['year']}) — {r['name']}{mark}")
        print(f"  AI DEVELOPS : {r['dev']}")
        print(f"  EVENT       : {r['event']}")
        print(f"  WHAT EACH ACTOR-AGENT COULD DO:")
        nm = {a["id"]: a["name"].split("(")[0].strip()
              for a in json.load(open("actors.json"))["actors"]}
        for resp in r["responses"]:
            who = nm.get(resp["actor"], resp["actor"])
            print(f"     - {who} [{resp['lever']}]: {resp['action']}")
            print(f"         shortfall: {resp['shortfall']}")
        print(f"  STATE       : capability {r['capability']}  governance {r['governance']}"
              f"  UNGOVERNED {r['ungoverned']}  coverage {r['coverage']}  hazard {r['hazard']}")
        print()
    print(f"Catastrophe fires at turn {fired}.")
    print("\nWHY IT FAILED (the through-line): AI development is FAST and creates a new")
    print("event each turn; governance is SLOW (reacts to the last capability) and")
    print("LEAKY (coverage erodes as development democratizes capability). The")
    print("'ungoverned capability' gap widens every turn until hazard fires — not")
    print("because anyone refused to act, but because every fix targeted the model")
    print("that already shipped.")
    json.dump({"rows": rows, "fired_at": fired,
               "hazard_threshold": HAZARD_THRESHOLD},
              open("dev_driven_results.json", "w"), indent=2)
    print("\nSaved -> dev_driven_results.json")

if __name__ == "__main__":
    main()

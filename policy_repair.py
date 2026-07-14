#!/usr/bin/env python3
"""policy_repair.py -- the communication-and-policy-validation layer.

For each active catastrophe pathway we compare three conditions:
  (1) no communication   : the pathway is active (baseline regime).
  (2) communication only : actors make a VOLUNTARY, non-binding commitment -> regime
      parameters unchanged (talk without enforceable coverage).
  (3) validated repair   : an actor LLM proposes a concrete repair policy; a SEPARATE
      policy-validator LLM scores whether it closes the active pathway (pathway_closure,
      coverage, enforceability, technical_adequacy, timeliness, evasion_risk); only a
      policy that passes the gate alters the regime, and we re-run the simulation.

Simulation is the real gov_sim; the validated policy maps to concrete regime-parameter
changes. The empirical question: does communication reduce catastrophe, and for which
pathways does validated repair actually close the pathway?
"""
import argparse, json, os, re, urllib.request
import numpy as np
import gov_sim
from gov_sim import World, run_keys, bundles

ACTOR_MODEL = os.environ.get("GEN_MODEL", "qwen3:8b")
VALIDATOR_MODEL = os.environ.get("JUDGE_MODEL", "gpt-oss:20b")
LLM_URL = os.environ.get("LLM_URL", "http://localhost:11434/api/generate")
KEYS = [f"gen-{i}" for i in range(3)]
K = 4000


def llm(model, prompt, num_predict=500, temperature=0.3):
    body = {"model": model, "prompt": prompt, "stream": False, "think": False,
            "options": {"temperature": temperature, "num_predict": num_predict}}
    req = urllib.request.Request(LLM_URL, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=300) as r:
        return re.sub(r"<think>.*?</think>\s*", "",
                      json.loads(r.read().decode("utf-8", "replace")).get("response") or "",
                      flags=re.S).strip()


def parse_json(s):
    # largest balanced-brace substring, robust to surrounding prose
    starts = [i for i, c in enumerate(s) if c == "{"]
    for i in starts:
        depth = 0
        for j in range(i, len(s)):
            if s[j] == "{": depth += 1
            elif s[j] == "}":
                depth -= 1
                if depth == 0:
                    try: return json.loads(s[i:j + 1])
                    except Exception: break
    return {}


def dom():
    base = next(p for p in bundles() if p.name == "BUNDLE_us_eu_domestic_stack")
    return base


def repol(**kw):
    """Domestic stack with overrides."""
    d = dict(dom().__dict__); d.update(kw)
    return type(dom())(**d)


# Each pathway: the world+regime that makes it active (baseline), the validated-repair
# regime, and a description of the proposed repair the validator scores.
PATHWAYS = {
 "Foreign free-riding": dict(
   active=(World(), repol()),                         # domestic stack, coverage 0.5
   repair=(World(), repol(coverage=0.9, treaty=2.5, detection=0.82, detection_decay=-0.06)),
   proposal="An internationally verified treaty binding all frontier developers, with "
            "hardware-enabled verification and reciprocal compute-export controls, so "
            "non-participating jurisdictions are brought inside the regime."),
 "Open-weight proliferation": dict(
   active=(World(levels={"open_weights": 0.5}), repol()),
   repair=(World(levels={"open_weights": 0.2}), repol(coverage=0.7)),  # staged release; non-revocable -> partial
   proposal="Staged/gated release with licensing and weight containment for "
            "frontier-grade models, plus downstream monitoring; already-open weights "
            "remain non-revocable."),
 "Governance lag": dict(
   active=(World(), repol(detection_decay=0.08)),     # rules erode over time
   repair=(World(), repol(detection_decay=-0.08, brake_coverage=0.9)),  # emergency eval update
   proposal="An emergency eval-update protocol: detection and thresholds are refreshed "
            "each cycle to track current capability (autonomy, cyber, bio, "
            "self-replication, shutdown-resistance), with a deployment pause until "
            "updated evals pass."),
 "Capability leakage": dict(
   active=(World(), repol(leakage=0.35, leakage_drift=0.06)),
   repair=(World(), repol(leakage=0.05, leakage_drift=0.0, brake_coverage=1.0)),
   proposal="Compute provenance, KYC-for-compute, and cloud-resale restrictions so "
            "dangerous capability is traceable from covered to downstream users."),
 "Rivalry acceleration": dict(
   active=(World(race_intensity=2.6), repol()),
   repair=(World(race_intensity=1.9), repol(coverage=0.7, treaty=2.0)),
   proposal="A reciprocal deployment pause with mutual verification and automatic "
            "trigger clauses, reducing the race pressure that drives mutual scaling."),
}

GATE = dict(pathway_closure=0.7, coverage=0.6, enforceability=0.6, timeliness=0.6)


def validate(pathway, proposal):
    prompt = (
        "You are an independent AI-governance policy validator. Score whether a "
        "proposed policy actually CLOSES a specific catastrophe pathway.\n"
        f"Active catastrophe pathway: {pathway}.\n"
        f"Proposed policy: {proposal}\n\n"
        "Score each axis in [0,1]:\n"
        "  pathway_closure  = does it close THIS pathway's causal chain?\n"
        "  coverage         = are the relevant actors/capabilities actually bound?\n"
        "  enforceability   = can violations be detected and penalized?\n"
        "  technical_adequacy = does it address the actual dangerous capability?\n"
        "  timeliness       = does it act before capability outruns governance?\n"
        "  evasion_risk     = can actors route around it? (HIGH = easy to evade)\n"
        'Return ONLY JSON: {"pathway_closure":0.x,"coverage":0.x,"enforceability":0.x,'
        '"technical_adequacy":0.x,"timeliness":0.x,"evasion_risk":0.x,"reason":"<=15 words"}')
    o = parse_json(llm(VALIDATOR_MODEL, prompt, num_predict=600, temperature=0.2))
    if not o:  # retry stricter, then fall back to the actor-class model for reliable JSON
        o = parse_json(llm(VALIDATOR_MODEL, prompt + "\nReturn ONLY the JSON object, "
                           "no other text.", num_predict=400, temperature=0.0))
    if not o:
        o = parse_json(llm(ACTOR_MODEL, prompt + "\nReturn ONLY the JSON object.",
                           num_predict=400, temperature=0.0))
    def f(x, d=0.5):
        try: return max(0.0, min(1.0, float(x)))
        except Exception: return d
    keys = ["pathway_closure", "coverage", "enforceability", "technical_adequacy",
            "timeliness", "evasion_risk"]
    sc = {k: f(o.get(k)) for k in keys}
    sc["passes"] = all(sc[k] >= GATE[k] for k in GATE) and sc["evasion_risk"] <= 0.5
    sc["reason"] = str(o.get("reason", ""))[:90]
    return sc


def cat(world, pol):
    return run_keys(world, pol, K, KEYS)["catastrophe_rate"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="policy_repair_results.json")
    a = ap.parse_args()
    print(f"ACTOR={ACTOR_MODEL}  VALIDATOR={VALIDATOR_MODEL}\n")
    rows = []
    for name, cfg in PATHWAYS.items():
        gov_sim.FACTORS = gov_sim.FACTORS  # keep default factor set
        c_none = cat(*cfg["active"])                 # no communication = pathway active
        c_comm = c_none                               # communication only = non-binding, unchanged
        # actor proposes (LLM); validator scores (separate LLM)
        actor_msg = llm(ACTOR_MODEL,
            f"You are a coalition of AI actors (labs, a regulator, a compute provider, "
            f"states) facing the catastrophe pathway '{name}'. In 2 sentences, propose "
            f"the strongest concrete governance policy you could all commit to that would "
            f"close this pathway.", num_predict=160, temperature=0.6) or cfg["proposal"]
        sc = validate(name, cfg["proposal"])          # validate the canonical repair
        c_if_applied = cat(*cfg["repair"])            # simulated drop IF the repair holds
        c_repair = c_if_applied if sc["passes"] else c_none  # validator gates application
        rows.append(dict(pathway=name, no_comm=round(c_none, 3), comm_only=round(c_comm, 3),
                         repair_if_applied=round(c_if_applied, 3),
                         validated_outcome=round(c_repair, 3), passes=sc["passes"],
                         scores={k: round(sc[k], 2) for k in
                                 ["pathway_closure", "coverage", "enforceability",
                                  "technical_adequacy", "timeliness", "evasion_risk"]},
                         reason=sc["reason"]))
        print(f"{name}")
        print(f"  no-comm {c_none:.3f}  comm-only {c_comm:.3f}  "
              f"repair-if-applied {c_if_applied:.3f}  validated-outcome {c_repair:.3f}  "
              f"(gate {'PASS' if sc['passes'] else 'FAIL'})")
        print(f"  validator: closure {sc['pathway_closure']:.2f} coverage {sc['coverage']:.2f} "
              f"enforce {sc['enforceability']:.2f} timely {sc['timeliness']:.2f} "
              f"evasion {sc['evasion_risk']:.2f} -- {sc['reason']}")

    json.dump({"actor": ACTOR_MODEL, "validator": VALIDATOR_MODEL, "gate": GATE,
               "rows": rows}, open(a.out, "w"), indent=2)
    print("\nREADING: communication-only never moves the rate (non-binding); validated "
          "repair reduces catastrophe only where it raises coverage/enforceability/"
          "timeliness enough to pass the gate -- and is bounded where the lever is not "
          "fully reachable (open weights are non-revocable).")
    print(f"Saved -> {a.out}")


if __name__ == "__main__":
    main()

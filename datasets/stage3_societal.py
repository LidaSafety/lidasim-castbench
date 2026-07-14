#!/usr/bin/env python3
"""stage3_societal.py -- Stage-3 PILOT of the Governance Pathway Simulator: translate
each adopted measure into the human outcomes voters actually evaluate, on the
dimensions polls show the public cares about (jobs, consumer safety from scams/
deepfakes, prices, innovation, privacy). This closes the loop back to Stage 1:
the societal outcomes ARE the public concerns that drive the next adoption round.

This is a small illustrative pilot (not a validated model): an LLM rates the
direction/magnitude of each measure's effect on each societal dimension (-2..+2).
Dynamic feedback (outcomes reshaping the next round's political incentives) is the
roadmap, not built here.
"""
import os, json, re, urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = os.environ.get("AGENT_MODEL", "claude-sonnet-4-6")
DIMS = ["employment", "consumer_safety", "prices_cost", "innovation", "privacy"]
MEASURES = [
 "Require disclosure of AI-generated content in election ads",
 "Ban AI-generated voices in unsolicited robocalls",
 "Require bias audits for AI in hiring, lending, and housing",
 "Require a government license to train frontier AI models",
 "Create broad private liability for a wide range of AI harms",
]


def anthropic(prompt, max_tokens=200):
    body = {"model": MODEL, "max_tokens": max_tokens, "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request("https://api.anthropic.com/v1/messages",
        data=json.dumps(body).encode(),
        headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01",
                 "content-type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=120) as r:
        d = json.loads(r.read().decode("utf-8", "replace"))
    return "".join(b.get("text", "") for b in d.get("content", []))


def score(measure):
    p = ("Estimate this AI-governance measure's likely effect on the everyday outcomes voters care about. "
         "For each dimension give an integer -2 (strongly worsens) to +2 (strongly improves) from the public's view.\n"
         f"Dimensions: {', '.join(DIMS)} (consumer_safety = protection from scams/deepfakes/harm).\n"
         f"Measure: \"{measure}\"\n\n"
         'Return ONLY JSON: {"employment":<int>,"consumer_safety":<int>,"prices_cost":<int>,"innovation":<int>,"privacy":<int>}.')
    d = re.search(r"\{.*\}", anthropic(p), re.S)
    try:
        o = json.loads(d.group(0))
        return {k: max(-2, min(2, int(o.get(k, 0)))) for k in DIMS}
    except Exception:
        return {k: 0 for k in DIMS}


def main():
    pool = ThreadPoolExecutor(max_workers=5)
    vecs = list(pool.map(score, MEASURES))
    rows = [{"measure": m, **v, "public_net": sum(v.values())} for m, v in zip(MEASURES, vecs)]
    out = {"model": MODEL, "dimensions": DIMS,
           "note": "Stage-3 pilot: illustrative societal-outcome mapping; dynamic feedback is roadmap",
           "rows": rows}
    json.dump(out, open(os.path.join(HERE, "stage3_societal_results.json"), "w"), indent=2)
    print(f"{'measure':52s} " + " ".join(f"{d[:5]:>6s}" for d in DIMS) + "  net")
    for r in rows:
        print(f"{r['measure'][:52]:52s} " + " ".join(f"{r[d]:>6d}" for d in DIMS) + f"  {r['public_net']:>+3d}")
    print("Saved -> stage3_societal_results.json")


if __name__ == "__main__":
    main()

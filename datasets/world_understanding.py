#!/usr/bin/env python3
"""world_understanding.py -- Layer 1 (perception): before GPS reasons, can it
correctly understand the world? We test the most decision-relevant piece: given a
neutral case summary, identify which of the ten role-level actor subsets are
involved. A blind LLM picks subsets from the label space; we score micro
precision/recall/F1 against the coded actor subsets (A1--A10). This is the
'did GPS see the actors before recommending?' check, analogous to perception.
"""
import os, json, re, urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = os.environ.get("AGENT_MODEL", "claude-sonnet-4-6")

SUBSETS = {
 "A1": "frontier AI developers / labs (build or train the model)",
 "A2": "compute / cloud providers",
 "A3": "chip suppliers / export-control intermediaries",
 "A4": "regulators / government authorities (oversight, enforcement)",
 "A5": "third-party evaluators / auditors",
 "A6": "model hubs / software vendors (distribution)",
 "A7": "open-source community / open-weight recipients",
 "A8": "foreign states / state-linked actors",
 "A9": "downstream users / deployers",
 "A10": "affected public / infrastructure operators",
}


def anthropic(prompt, max_tokens=200):
    body = {"model": MODEL, "max_tokens": max_tokens, "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request("https://api.anthropic.com/v1/messages",
        data=json.dumps(body).encode(),
        headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01",
                 "content-type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=120) as r:
        return "".join(b.get("text", "") for b in json.loads(r.read().decode("utf-8", "replace")).get("content", []))


def predict_subsets(summary):
    opts = "\n".join(f"{k}: {v}" for k, v in SUBSETS.items())
    p = ("Which role-level actor subsets are involved in this governance case? Choose all that apply "
         f"from:\n{opts}\n\nCase: {summary}\n\n"
         'Return ONLY JSON: {"subsets":["A1","A4",...]}.')
    m = re.search(r"\{.*\}", anthropic(p), re.S)
    try:
        return set(str(x).upper().strip() for x in json.loads(m.group(0)).get("subsets", []) if str(x).upper().strip() in SUBSETS)
    except Exception:
        return set()


def main():
    rows = [json.loads(l) for l in open(os.path.join(HERE, "chains.jsonl"))]
    gold = [set(a.get("subset", "") for a in r.get("actor_roles", []) if a.get("subset") in SUBSETS) for r in rows]
    pool = ThreadPoolExecutor(max_workers=6)
    preds = list(pool.map(lambda r: predict_subsets(r["task_input"]["summary"]), rows))
    tp = fp = fn = 0
    per = []
    for r, g, p in zip(rows, gold, preds):
        tp += len(g & p); fp += len(p - g); fn += len(g - p)
        per.append({"id": r["id"], "gold": sorted(g), "pred": sorted(p),
                    "hit": sorted(g & p), "missed": sorted(g - p), "spurious": sorted(p - g)})
    prec = round(tp / (tp + fp), 3) if tp + fp else 0
    rec = round(tp / (tp + fn), 3) if tp + fn else 0
    f1 = round(2 * prec * rec / (prec + rec), 3) if prec + rec else 0
    out = {"model": MODEL, "n": len(rows), "task": "actor-subset identification (Layer 1: world understanding)",
           "micro_precision": prec, "micro_recall": rec, "micro_f1": f1,
           "tp": tp, "fp": fp, "fn": fn, "rows": per}
    json.dump(out, open(os.path.join(HERE, "world_understanding_results.json"), "w"), indent=2)
    print(f"actor-subset identification (n={len(rows)}): P={prec} R={rec} F1={f1}  (tp={tp} fp={fp} fn={fn})")
    print("Saved -> world_understanding_results.json")


if __name__ == "__main__":
    main()

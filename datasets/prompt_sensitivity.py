#!/usr/bin/env python3
"""prompt_sensitivity.py -- does the adoption backtest's accuracy swing with how a
case is phrased? Answers the reviewer's 'a cued version scores higher' red flag by
turning it into an ablation. For each of the 48 cases we keep the facts fixed but
generate NEUTRAL paraphrases of the description (paraphraser = claude-opus-4-8, a
DIFFERENT model from the sonnet-4-6 predictor, so the rewrite isn't tuned to the
predictor), then re-run the exact adoption pipeline on each phrasing. We report
accuracy per phrasing, its spread, and how often a case's binary prediction flips
across phrasings. Stable accuracy => the benchmark is not phrasing-fragile.
"""
import os, json, re, urllib.request
from concurrent.futures import ThreadPoolExecutor
from feasibility_hardtest import CASES, predict

HERE = os.path.dirname(os.path.abspath(__file__))
PARAPHRASER = os.environ.get("PARAPHRASE_MODEL", "claude-opus-4-8")
K = int(os.environ.get("N_PARAPHRASE", "2"))   # alternative neutral phrasings per case


def anthropic(prompt, model, max_tokens=300):
    body = {"model": model, "max_tokens": max_tokens, "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request("https://api.anthropic.com/v1/messages",
        data=json.dumps(body).encode(),
        headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01",
                 "content-type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=180) as r:
        return "".join(b.get("text", "") for b in json.loads(r.read().decode("utf-8", "replace")).get("content", []))


def paraphrase(context):
    p = ("Rewrite the following AI-governance case description in neutral language. Keep EVERY fact "
         "(jurisdiction, what the measure does, who is affected, dates) identical; change only wording and "
         "sentence order. Do NOT add, remove, or hint at any outcome (whether it passed/failed). "
         f"Return {K} distinct rewrites as a JSON list of strings.\n\nDescription: {context}\n\n"
         'Return ONLY JSON: {"rewrites":["...","..."]}.')
    m = re.search(r"\{.*\}", anthropic(p, PARAPHRASER, 500), re.S)
    try:
        rw = json.loads(m.group(0)).get("rewrites", [])
        return [str(x) for x in rw][:K]
    except Exception:
        return []


def run_case(case):
    cid, context, measure, outcome, hard, name = case
    variants = [context] + paraphrase(context)              # phrasing 0 = original
    preds = []
    for v in variants:
        r = predict((cid, v, measure, outcome, hard, name))  # predictor stays sonnet-4-6
        preds.append((r["correct"], r["p_binding"]))
    binaries = [1 if pb >= 0.5 else 0 for _, pb in preds]
    flip = int(len(set(binaries)) > 1)                       # binary decision changed across phrasings
    return {"id": cid, "name": name, "n_phrasings": len(variants),
            "correct_per_phrasing": [c for c, _ in preds], "p_per_phrasing": [pb for _, pb in preds],
            "flipped": flip}


def main():
    pool = ThreadPoolExecutor(max_workers=4)
    rows = list(pool.map(run_case, CASES))
    # accuracy per phrasing index (0=original, 1..K = paraphrases)
    maxp = max(r["n_phrasings"] for r in rows)
    acc_by_phrasing = []
    for j in range(maxp):
        vals = [r["correct_per_phrasing"][j] for r in rows if len(r["correct_per_phrasing"]) > j]
        acc_by_phrasing.append(round(sum(vals) / len(vals), 3) if vals else None)
    flips = sum(r["flipped"] for r in rows)
    accs = [a for a in acc_by_phrasing if a is not None]
    mean = sum(accs) / len(accs)
    sd = (sum((a - mean) ** 2 for a in accs) / len(accs)) ** 0.5
    out = {"predictor_model": os.environ.get("AGENT_MODEL", "claude-sonnet-4-6"),
           "paraphraser_model": PARAPHRASER, "n_cases": len(CASES), "phrasings_per_case": maxp,
           "accuracy_by_phrasing": acc_by_phrasing,
           "accuracy_mean": round(mean, 3), "accuracy_sd": round(sd, 3),
           "accuracy_min": min(accs), "accuracy_max": max(accs),
           "cases_whose_binary_flips_across_phrasings": f"{flips}/{len(CASES)}",
           "rows": rows}
    json.dump(out, open(os.path.join(HERE, "prompt_sensitivity_results.json"), "w"), indent=2)
    print("=== adoption prompt-sensitivity ablation ===")
    print(f"predictor {out['predictor_model']}  paraphraser {PARAPHRASER}  {maxp} phrasings/case")
    print(f"accuracy by phrasing (0=original): {acc_by_phrasing}")
    print(f"mean {out['accuracy_mean']} +- {out['accuracy_sd']}  range [{out['accuracy_min']},{out['accuracy_max']}]")
    print(f"binary decision flips across phrasings: {flips}/{len(CASES)}")
    print("Saved -> prompt_sensitivity_results.json")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""pathway_prediction.py -- a focused PATHWAY-PREDICTION benchmark + a blind
human accuracy-check package.

Task: given only the OBSERVABLE description of an event (summary + verbatim source
excerpt) -- never the author-coded chain steps, which would leak the label --
predict its failure pathway (one of seven). We run a deterministic predictor now
(leave-one-out embedding kNN, reproducible, no API), report automated accuracy vs
the author gold, and export a BLIND human-check sheet: each row shows the event
and the predicted pathway (gold hidden), and a human marks whether the prediction
is correct. Human-checked accuracy is then computed by score_human_check().

Outputs (datasets/):
  pathway_prediction.csv              full set: input + gold + prediction (authors)
  pathway_prediction_human_check.csv  blind sheet for humans (gold hidden)
  pathway_prediction_key.csv          gold + prediction + auto-correct (adjudication)
  pathway_prediction_codebook.md      the 7 pathway definitions for the checker
"""
import csv, json, os, collections
import numpy as np
from pathway_matcher import embed, obs_text  # observable text = summary + excerpt

HERE = os.path.dirname(os.path.abspath(__file__))
K = 5
PATHWAYS = ["foreign_free_riding", "enforcement_gap", "capability_leakage",
            "open_proliferation", "governance_lag", "rivalry_acceleration",
            "systemic_dependency"]
DEFS = {
 "foreign_free_riding": "the decisive actor operates outside the regulating jurisdiction, so a domestic rule cannot bind it",
 "enforcement_gap": "a violation is observable but no actor holds authority to impose consequences",
 "capability_leakage": "a capability held by a covered actor is transferred to an uncovered actor and cannot be recalled",
 "open_proliferation": "a capability is released publicly and copied/mirrored so revocation cannot reach the copies",
 "governance_lag": "the hazard changes faster than the evaluate-and-respond cycle, so the response is too late",
 "rivalry_acceleration": "actors cannot verify reciprocal restraint, so each accelerates and cooperation collapses",
 "systemic_dependency": "many actors depend on one shared provider/component with no fallback, so a fault cascades",
}


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0, 0.0)
    import math
    p = k / n; d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = (z / d) * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return round(p, 3), round(max(0, c - h), 3), round(min(1, c + h), 3)


def predict_loo(rows):
    """Leave-one-out embedding kNN over observable text. Deterministic."""
    X, backend = embed([obs_text(r) for r in rows])
    preds, top2 = [], []
    for i in range(len(rows)):
        s = X @ X[i]; s[i] = -1e9
        order = np.argsort(-s)[:K]
        vote = collections.Counter(rows[j]["chain_label"]["pathway"] for j in order)
        ranked = [p for p, _ in vote.most_common()]
        preds.append(ranked[0]); top2.append(ranked[:2])
    return preds, top2, backend


def stratified_min_check(rows, preds, per=3):
    """Pick <=`per` items per predicted pathway for a minimal human check."""
    seen = collections.Counter(); chosen = []
    for i, r in enumerate(rows):
        p = preds[i]
        if seen[p] < per:
            seen[p] += 1; chosen.append(i)
    return set(chosen)


def main():
    rows = [json.loads(l) for l in open(os.path.join(HERE, "chains.jsonl"))]
    preds, top2, backend = predict_loo(rows)
    gold = [r["chain_label"]["pathway"] for r in rows]
    gsec = [r["chain_label"].get("pathway_secondary", "") for r in rows]
    n = len(rows)
    acc1 = sum(preds[i] == gold[i] for i in range(n))
    acc2 = sum(gold[i] in top2[i] or gsec[i] in top2[i] for i in range(n))
    mincheck = stratified_min_check(rows, preds)

    # full set (authors)
    with open(os.path.join(HERE, "pathway_prediction.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["item_id", "split_temporal", "domain", "event_summary",
                    "source_excerpt", "source", "gold_pathway", "predicted_pathway",
                    "auto_correct", "in_min_check"])
        for i, r in enumerate(rows):
            w.writerow([r["id"], r["splits"]["temporal"], r["domain"],
                        r["task_input"]["summary"], r["source"]["excerpt"],
                        r["source"]["name"], gold[i], preds[i],
                        int(preds[i] == gold[i]), int(i in mincheck)])

    # blind human-check sheet (gold hidden)
    with open(os.path.join(HERE, "pathway_prediction_human_check.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["item_id", "domain", "event_summary", "source_excerpt", "source",
                    "predicted_pathway", "allowed_pathways",
                    "prediction_correct_YN", "true_pathway_if_wrong",
                    "confidence_1to5", "notes"])
        for i, r in enumerate(rows):
            if i not in mincheck:
                continue
            w.writerow([r["id"], r["domain"], r["task_input"]["summary"],
                        r["source"]["excerpt"], r["source"]["name"],
                        preds[i], "|".join(PATHWAYS), "", "", "", ""])

    # key (adjudication)
    with open(os.path.join(HERE, "pathway_prediction_key.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["item_id", "gold_pathway", "predicted_pathway", "auto_correct"])
        for i, r in enumerate(rows):
            w.writerow([r["id"], gold[i], preds[i], int(preds[i] == gold[i])])

    with open(os.path.join(HERE, "pathway_prediction_codebook.md"), "w") as f:
        f.write("# Pathway prediction — codebook for human accuracy check\n\n"
                "For each row, read the event summary + source excerpt, decide whether the "
                "`predicted_pathway` is correct (Y/N). If N, give the correct pathway. "
                "Judge from the event and these definitions only; do not consult author labels.\n\n")
        for p in PATHWAYS:
            f.write(f"- **{p}**: {DEFS[p]}.\n")

    print(f"backend: {backend}   n={n}")
    print(f"automated pathway-prediction accuracy (blind, observable input only):")
    print(f"  top-1 {wilson(acc1, n)}   top-2/incl-secondary {wilson(acc2, n)}")
    print(f"minimal human check: {len(mincheck)} stratified items "
          f"-> pathway_prediction_human_check.csv (gold hidden)")
    print("Saved -> pathway_prediction.csv, _human_check.csv, _key.csv, _codebook.md")
    print("After humans fill prediction_correct_YN, run "
          "score_human_check('pathway_prediction_human_check.csv').")


def score_human_check(path):
    """Compute human-checked accuracy from a filled blind sheet."""
    rows = list(csv.DictReader(open(path)))
    marked = [r for r in rows if r["prediction_correct_YN"].strip()]
    if not marked:
        print("no rows marked yet"); return
    yes = sum(r["prediction_correct_YN"].strip().lower().startswith("y") for r in marked)
    p, lo, hi = wilson(yes, len(marked))
    print(f"human-checked pathway-prediction accuracy: {p} 95% CI [{lo},{hi}] "
          f"({yes}/{len(marked)} predictions judged correct)")
    return p


if __name__ == "__main__":
    main()

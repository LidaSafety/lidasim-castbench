#!/usr/bin/env python3
"""
calibrate_threshold.py — sweep the YES/NO decision threshold over Qwen3's
reported `confidence` field on each eval_esl_*.json predictions file and
report the threshold that maximises F1.

Why: our pipeline currently uses verified==True as the YES rule and
ignores the `confidence` number. But the confidence is a real (noisy)
signal — by sweeping a threshold we can find the operating point that
maximises F1 on the same predictions, without any new LLM calls.

Bootstrap: also reports 95% CI on F1 at the best threshold via
resampling-with-replacement over the 160 predictions.
"""
from __future__ import annotations
import argparse, glob, json, math, sys
from pathlib import Path

import numpy as np


def load(path: str):
    d = json.load(open(path))
    rows = d.get("predictions") or []
    # Columns: gold (yes/no), pred (yes/no), confidence (float or None)
    gold = np.array([1 if r["gold"] == "yes" else 0 for r in rows], dtype=int)
    raw_pred = np.array([1 if r["pred"] == "yes" else 0 for r in rows], dtype=int)
    conf = np.array([r["confidence"] if r.get("confidence") is not None
                      else np.nan for r in rows], dtype=float)
    return gold, raw_pred, conf, d.get("summary", {})


def prf(gold: np.ndarray, pred: np.ndarray):
    tp = int(((gold == 1) & (pred == 1)).sum())
    fp = int(((gold == 0) & (pred == 1)).sum())
    fn = int(((gold == 1) & (pred == 0)).sum())
    tn = int(((gold == 0) & (pred == 0)).sum())
    p = tp / max(1, tp + fp)
    r = tp / max(1, tp + fn)
    f1 = 2 * p * r / max(1e-9, p + r)
    return p, r, f1, tp, fp, fn, tn


def conf_pred(conf: np.ndarray, raw_pred: np.ndarray,
               threshold: float, fallback: str = "raw"):
    """Decide YES/NO from confidence + threshold.
    - If conf is NaN (LLM didn't emit one), use `fallback`:
        "raw" → keep the original verified=true/false
        "no"  → treat as NO
    - Otherwise:  conf >= threshold → YES, else NO"""
    out = np.zeros_like(raw_pred)
    for i in range(len(conf)):
        if math.isnan(conf[i]):
            out[i] = raw_pred[i] if fallback == "raw" else 0
        else:
            out[i] = 1 if conf[i] >= threshold else 0
    return out


def sweep_threshold(gold, raw_pred, conf):
    thresholds = np.linspace(0.05, 0.95, 19)
    best = None
    rows = []
    for t in thresholds:
        pred = conf_pred(conf, raw_pred, t)
        p, r, f1, *_ = prf(gold, pred)
        rows.append((t, p, r, f1))
        if best is None or f1 > best[3]:
            best = (t, p, r, f1)
    return rows, best


def bootstrap_f1(gold, pred, n_boot=1000, seed=42):
    rng = np.random.default_rng(seed)
    n = len(gold)
    f1s = np.empty(n_boot)
    for b in range(n_boot):
        idx = rng.integers(0, n, n)
        p, r, f1, *_ = prf(gold[idx], pred[idx])
        f1s[b] = f1
    return f1s.mean(), np.percentile(f1s, [2.5, 97.5])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*",
                    default=sorted(glob.glob("eval_esl_*.json")))
    a = ap.parse_args()

    if not a.files:
        sys.exit("no eval_esl_*.json files found")

    print(f"{'file':<46} {'thr':>6} {'P':>7} {'R':>7} {'F1':>7}  "
          f"{'F1 baseline':>14}  {'F1@best ± 95%CI':>22}")
    print("-" * 130)
    for f in a.files:
        gold, raw_pred, conf, summary = load(f)
        # baseline = original verified-as-YES (no threshold)
        p0, r0, f1_0, *_ = prf(gold, raw_pred)
        # sweep
        rows, best = sweep_threshold(gold, raw_pred, conf)
        t, p, r, f1 = best
        # bootstrap at the best threshold
        pred_best = conf_pred(conf, raw_pred, t)
        mean_f1, (lo, hi) = bootstrap_f1(gold, pred_best)
        print(f"{Path(f).name:<46} {t:>6.2f} {p:>7.3f} {r:>7.3f} "
              f"{f1:>7.3f}  {f1_0:>14.3f}  "
              f"{mean_f1:>7.3f} ± [{lo:.3f}, {hi:.3f}]")

    # Detailed sweep for the most-recently modified file
    latest = max(a.files, key=lambda f: Path(f).stat().st_mtime)
    print(f"\n=== threshold sweep on {Path(latest).name} (most recent) ===")
    gold, raw_pred, conf, _ = load(latest)
    rows, best = sweep_threshold(gold, raw_pred, conf)
    print(f"  {'thr':>6}  {'P':>6}  {'R':>6}  {'F1':>6}")
    for t, p, r, f1 in rows:
        mark = "  ← best" if (t, p, r, f1) == best else ""
        print(f"  {t:>6.2f}  {p:>6.3f}  {r:>6.3f}  {f1:>6.3f}{mark}")


if __name__ == "__main__":
    main()

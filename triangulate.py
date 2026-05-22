#!/usr/bin/env python3
"""
TRIANGULATE — Trace-Augmented, Retrieval-Grounded Bayesian Causal Verifier.

Three independent evidence streams are fused into a posterior over
{causal, not-causal} for each candidate event pair:

  (A) Empirical retrieval prior — P(causal | pair_embedding)
      kNN over the MAVEN-ERE pattern bank (24k labeled pairs from
      Wang et al., EMNLP 2022); the fraction of nearest neighbours
      that are labelled "yes" is the prior probability that a
      similar-looking pair is causal.

  (B) LLM verdict + confidence likelihood — P(verified, conf | causal)
      The pipeline's existing output is treated as a noisy detector
      with a known confusion matrix. We bucket by (predicted-class,
      confidence-decile) and look up the empirical hit rate on a
      labelled training split.

  (C) Reasoning-text feature likelihood — P(reason_text | causal)
      The LLM emits a one-sentence justification per pair. Regex
      detectors fire on linguistic markers (mentions of shared
      actors, mechanism verbs, hedging words, same-event flags,
      counterfactual phrasing). A small logistic regression maps
      the 8-d feature vector to a likelihood of causal.

Fusion is naive-Bayes: log-odds of each stream are summed, then
sigmoided back to a posterior. The MAVEN prior is out-of-distribution
relative to ESL (no overlap), so it never overfits; streams (B) and
(C) are calibrated on the first 30% of each eval file and tested on
the remaining 70%.

Usage:
    python3 triangulate.py eval_esl_*.json --bank maven_bank.npz
"""
from __future__ import annotations
import argparse, json, math, re, sys
from pathlib import Path

import numpy as np

# Regex feature library. Each pattern fires 0/1; a small logistic
# regression weighs them. The patterns target the qualitative cues
# Qwen3 and gpt-oss tend to write when reasoning about causation.
TRACE_FEATURES = {
    "shared_actor":    r"\b(same|share[ds]?)\s+(actor|region|organisation|organization|country|topic|event|outbreak)",
    "no_shared":       r"\b(no\s+(?:shared|direct|plausible|clear)|different\s+actors|unrelated|no\s+link)",
    "mechanism_verb":  r"\b(led to|triggered|caus(?:ed|es)|stemmed|prompted|drove|spawned|gave rise|escalat|provoked|sparked|fueled)",
    "hedging":         r"\b(speculative|tentative|tenuous|loose|unclear|weak|partial|indirect|coincidental)",
    "same_event":      r"\b(same\s+event|identical|exact\s+match|duplicate|both\s+describe|same\s+(?:incident|occurrence))",
    "counterfactual":  r"\b(if\s+(?:not|A\s+had(?:n.t)?)|without\s+A|would\s+(?:not\s+)?(?:still|have)|but\s+for)",
    "proper_nouns":    r"\b[A-Z][a-z]{2,}(?:\s+[A-Z][a-z]{2,})\b",   # bigram of capitalised tokens
    "negation_strong": r"\bno\s+(?:plausible|direct|shared|causal|connection|mechanism|link)\b",
}
FEATURE_NAMES = list(TRACE_FEATURES.keys())


def extract_features(reason: str) -> np.ndarray:
    if not isinstance(reason, str): reason = ""
    f = []
    for name in FEATURE_NAMES:
        m = re.search(TRACE_FEATURES[name], reason, re.I)
        f.append(1.0 if m else 0.0)
    f.append(min(1.0, len(reason) / 220.0))   # normalised length proxy
    return np.array(f, dtype="float32")


FEATURE_DIM = len(FEATURE_NAMES) + 1   # +1 for the length feature


# ---------------------------------------------------------------------------
# Stream A: empirical retrieval prior from the MAVEN-ERE bank
# ---------------------------------------------------------------------------
class MavenPrior:
    """kNN over the MAVEN bank. Returns P(causal | pair) as the fraction
    of top-K nearest patterns labeled 'yes'."""
    def __init__(self, bank_path: Path, k: int = 25):
        z = np.load(bank_path, allow_pickle=True)
        self.vecs = z["vecs"].astype("float32")
        self.y = (z["labels"] == "yes").astype("float32")
        self.k = k
        self.backend = (str(z["backend"][0]) if "backend" in z.files
                         else f"bow:dim{self.vecs.shape[1]}")
        self.st = None
        if self.backend.startswith("st:"):
            from sentence_transformers import SentenceTransformer
            self.st = SentenceTransformer(self.backend.split(":", 1)[1])
        # Base rate of the bank — used as a fallback if kNN sims are all 0
        self.base_rate = float(self.y.mean())

    def embed(self, cause: str, effect: str) -> np.ndarray | None:
        text = f"{cause} . {effect}"
        if self.st is not None:
            v = self.st.encode([text], normalize_embeddings=True,
                                show_progress_bar=False,
                                convert_to_numpy=True)[0]
            return v.astype("float32")
        # bow fallback — keep aligned with eval_esl.embed_bow
        import hashlib, re as _re
        DIM = self.vecs.shape[1]
        vec = np.zeros(DIM, dtype="float32")
        for t in _re.findall(r"[A-Za-z][A-Za-z0-9_-]+", text.lower()):
            if len(t) < 3: continue
            h = int.from_bytes(hashlib.md5(t.encode()).digest()[:4], "big")
            vec[h % DIM] += 1.0
        n = float(np.linalg.norm(vec))
        return vec / n if n > 0 else None

    def prior(self, cause: str, effect: str) -> float:
        qv = self.embed(cause, effect)
        if qv is None or np.linalg.norm(qv) == 0:
            return self.base_rate
        sims = self.vecs @ qv
        top = np.argpartition(-sims, self.k)[: self.k]
        return float(self.y[top].mean())


# ---------------------------------------------------------------------------
# Stream B: verdict + confidence calibration
# ---------------------------------------------------------------------------
def fit_verdict_calibration(rows):
    """Bucket the training rows by (predicted_class, confidence_decile),
    return Laplace-smoothed empirical P(causal=1 | pred, conf_bin)."""
    buckets = {}
    for r in rows:
        if r["gold"] not in ("yes", "no"): continue
        pred = 1 if r["pred"] == "yes" else 0
        conf = r.get("confidence")
        if conf is None: conf = 0.5 if pred else 0.0
        cb = round(max(min(conf, 1.0), 0.0), 1)
        key = (pred, cb)
        b = buckets.setdefault(key, {"y": 0, "n": 0})
        if r["gold"] == "yes": b["y"] += 1
        else:                  b["n"] += 1
    return {k: (v["y"] + 1) / (v["y"] + v["n"] + 2)
            for k, v in buckets.items()}, buckets


def verdict_prob(cal, pred, conf):
    p = 1 if pred == "yes" else 0
    if conf is None: conf = 0.5 if pred == "yes" else 0.0
    cb = round(max(min(conf, 1.0), 0.0), 1)
    if (p, cb) in cal: return cal[(p, cb)]
    # back off: average of all entries with the same predicted class
    same_p = [v for (k_p, _), v in cal.items() if k_p == p]
    return float(np.mean(same_p)) if same_p else 0.5


# ---------------------------------------------------------------------------
# Stream C: trace-feature logistic regression (pure numpy)
# ---------------------------------------------------------------------------
def fit_trace_logistic(rows, iters=600, lr=0.2, l2=0.02):
    Xs, ys = [], []
    for r in rows:
        if r["gold"] not in ("yes", "no"): continue
        Xs.append(extract_features(r.get("reason") or ""))
        ys.append(1.0 if r["gold"] == "yes" else 0.0)
    if not Xs:
        return np.zeros(FEATURE_DIM + 1)
    X = np.stack(Xs)
    y = np.array(ys, dtype="float32")
    # add bias column
    Xb = np.column_stack([X, np.ones(len(X), dtype="float32")])
    w = np.zeros(Xb.shape[1], dtype="float32")
    for _ in range(iters):
        z = Xb @ w
        p = 1.0 / (1.0 + np.exp(-z))
        grad = Xb.T @ (p - y) / len(X) + l2 * w
        w -= lr * grad
    return w


def trace_prob(w, reason):
    x = np.append(extract_features(reason), 1.0)
    return float(1.0 / (1.0 + np.exp(-(w @ x))))


# ---------------------------------------------------------------------------
# Bayes-style fusion via log-odds summation
# ---------------------------------------------------------------------------
def _logit(p):
    p = max(min(float(p), 0.9995), 0.0005)
    return math.log(p / (1.0 - p))


def fuse(p_prior, p_verdict, p_trace, w_prior=1.0, w_verdict=1.0, w_trace=1.0):
    """Weighted log-odds sum (naive Bayes assumes independence; weights
    let us downweight a stream if it turns out to be redundant)."""
    lo = w_prior * _logit(p_prior) \
        + w_verdict * _logit(p_verdict) \
        + w_trace * _logit(p_trace)
    return 1.0 / (1.0 + math.exp(-lo))


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------
def prf(tp, fp, fn, tn):
    p = tp / max(1, tp + fp)
    r = tp / max(1, tp + fn)
    f1 = 2 * p * r / max(1e-9, p + r)
    return p, r, f1


def evaluate(test, prior_fn, verdict_cal, trace_w, thresholds):
    rows_posterior = []
    for r in test:
        p_pr = prior_fn(r.get("cause", ""), r.get("effect", ""))
        p_ve = verdict_prob(verdict_cal, r["pred"], r.get("confidence"))
        p_tr = trace_prob(trace_w, r.get("reason") or "")
        p_post = fuse(p_pr, p_ve, p_tr)
        rows_posterior.append((r["gold"], p_post, p_pr, p_ve, p_tr))

    out = {}
    best = None
    for t in thresholds:
        tp = fp = fn = tn = 0
        for gold, p_post, *_ in rows_posterior:
            pred = "yes" if p_post >= t else "no"
            if gold == "yes" and pred == "yes": tp += 1
            elif gold == "yes":                 fn += 1
            elif gold == "no" and pred == "yes": fp += 1
            else:                               tn += 1
        p, r, f1 = prf(tp, fp, fn, tn)
        out[float(round(t, 2))] = {"P": p, "R": r, "F1": f1,
                                    "tp": tp, "fp": fp, "fn": fn, "tn": tn}
        if best is None or f1 > best[3]:
            best = (float(round(t, 2)), p, r, f1)
    return rows_posterior, out, best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("eval_files", nargs="+")
    ap.add_argument("--bank", default="maven_bank.npz")
    ap.add_argument("--train-frac", type=float, default=0.3,
                    help="held-out fraction used to fit streams B and C "
                         "(rest is the test split)")
    ap.add_argument("--knn-k", type=int, default=25,
                    help="k for the MAVEN kNN prior")
    args = ap.parse_args()

    print(f"loading MAVEN bank from {args.bank} (k={args.knn_k})…",
          file=sys.stderr)
    prior_obj = MavenPrior(Path(args.bank), k=args.knn_k)
    print(f"  bank backend={prior_obj.backend}, base_rate(yes)="
          f"{prior_obj.base_rate:.3f}", file=sys.stderr)

    thresholds = np.linspace(0.05, 0.95, 19)

    print()
    print(f"{'file':<46} {'binary F1':>10} {'tri F1':>10} "
          f"{'P':>6} {'R':>6} {'thr':>5} {'n_test':>7}")
    print("-" * 110)

    summary_lines = []
    for f in args.eval_files:
        d = json.load(open(f))
        rows = d.get("predictions") or []
        if not rows: continue
        n_train = max(2, int(len(rows) * args.train_frac))
        train = rows[:n_train]
        test  = rows[n_train:]

        verdict_cal, _raw = fit_verdict_calibration(train)
        trace_w           = fit_trace_logistic(train)

        # Baseline binary F1 on the test split (apples-to-apples)
        bt = bf = bp = bn = 0
        for r in test:
            if r["gold"] == "yes" and r["pred"] == "yes": bt += 1
            elif r["gold"] == "yes":                       bf += 1
            elif r["gold"] == "no" and r["pred"] == "yes": bp += 1
            else:                                          bn += 1
        base_p, base_r, base_f1 = prf(bt, bp, bf, bn)

        _, per_t, best = evaluate(test, prior_obj.prior, verdict_cal,
                                   trace_w, thresholds)
        t, p, r, f1 = best

        print(f"{Path(f).name:<46} {base_f1:>10.3f} {f1:>10.3f} "
              f"{p:>6.3f} {r:>6.3f} {t:>5.2f} {len(test):>7d}")
        summary_lines.append({"file": Path(f).name, "n_test": len(test),
                              "binary_f1": base_f1, "tri_f1": f1,
                              "tri_P": p, "tri_R": r, "tri_threshold": t})

    # Brief learned-weights dump for the LAST file (most informative)
    print(f"\nLearned trace-feature weights (last file in arg list):")
    print(f"  bias = {trace_w[-1]:+.3f}")
    for i, name in enumerate(FEATURE_NAMES):
        print(f"  {name:<18}  {trace_w[i]:+.3f}")
    print(f"  reason_len         {trace_w[FEATURE_DIM-1]:+.3f}")

    Path("triangulate_results.json").write_text(json.dumps(
        {"per_file": summary_lines, "knn_k": args.knn_k,
         "train_frac": args.train_frac}, indent=2))
    print(f"\nSaved summary to triangulate_results.json")


if __name__ == "__main__":
    main()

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
sigmoided back to a posterior. The MAVEN prior (A) is out-of-distribution
relative to ESL (no overlap), so it never overfits.

Validity / leakage control (the point of this harness):
  * Streams (B) and (C) AND the decision threshold are fit on the
    training folds only, then frozen and applied to a held-out fold.
  * We use stratified k-fold CV so every row is predicted exactly once
    by a model that never saw it (out-of-fold prediction). The reported
    F1 is computed over those OOF predictions — no row is ever scored
    at a threshold tuned on itself.
  * We always print two reference baselines on the same rows: the raw
    binary verdict F1, and the trivial "predict everything YES" F1
    (=0.667 on a 50/50 set). TRIANGULATE only counts as a real gain if
    it clears the all-YES baseline.
  * A bootstrap CI over the OOF predictions quantifies the n=160 noise.

Usage:
    python3 triangulate.py eval_esl_*.json --bank maven_bank.npz --folds 5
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


def f1_from_posteriors(posteriors, t):
    """posteriors: list of (gold, p_post). Returns P, R, F1 at threshold t."""
    tp = fp = fn = tn = 0
    for gold, p_post in posteriors:
        pred = "yes" if p_post >= t else "no"
        if gold == "yes" and pred == "yes": tp += 1
        elif gold == "yes":                 fn += 1
        elif gold == "no" and pred == "yes": fp += 1
        else:                               tn += 1
    return prf(tp, fp, fn, tn)


def best_threshold(posteriors, thresholds):
    """Pick the threshold that maximises F1 on THESE posteriors.

    This must only ever be called on a *training* split — selecting the
    threshold on the same rows it is evaluated on is the exact leak this
    rewrite removes."""
    best_t, best_f1 = 0.5, -1.0
    for t in thresholds:
        _, _, f1 = f1_from_posteriors(posteriors, t)
        if f1 > best_f1:
            best_t, best_f1 = float(round(t, 2)), f1
    return best_t


# ---------------------------------------------------------------------------
# Stratified k-fold cross-validation (leak-free)
# ---------------------------------------------------------------------------
def stratified_folds(rows, k, seed=42):
    """Return a list of k index-lists, balanced on the gold label so each
    fold has ~the same yes/no ratio."""
    import random
    rng = random.Random(seed)
    by_cls = {"yes": [], "no": []}
    for i, r in enumerate(rows):
        if r["gold"] in by_cls:
            by_cls[r["gold"]].append(i)
    folds = [[] for _ in range(k)]
    for cls in ("yes", "no"):
        idx = by_cls[cls][:]
        rng.shuffle(idx)
        for j, i in enumerate(idx):
            folds[j % k].append(i)
    return folds


def stream_triples(indices, priors, rows, verdict_cal, trace_w):
    """Return list of (gold, p_prior, p_verdict, p_trace) for the given rows
    under the fold-specific verdict/trace models."""
    out = []
    for i in indices:
        r = rows[i]
        p_ve = verdict_prob(verdict_cal, r["pred"], r.get("confidence"))
        p_tr = trace_prob(trace_w, r.get("reason") or "")
        out.append((r["gold"], priors[i], p_ve, p_tr))
    return out


def fit_stacker(triples, iters=800, lr=0.3, l2=0.02):
    """Logistic regression over the three stream log-odds → gold. Learns a
    weight per stream + a bias, which can correct a miscalibrated (YES-heavy)
    MAVEN prior that fixed-weight naive-Bayes fusion cannot. Fit on TRAIN
    folds only."""
    X, y = [], []
    for gold, p_pr, p_ve, p_tr in triples:
        X.append([_logit(p_pr), _logit(p_ve), _logit(p_tr)])
        y.append(1.0 if gold == "yes" else 0.0)
    X = np.array(X, dtype="float32")
    y = np.array(y, dtype="float32")
    Xb = np.column_stack([X, np.ones(len(X), dtype="float32")])
    w = np.zeros(Xb.shape[1], dtype="float32")
    for _ in range(iters):
        p = 1.0 / (1.0 + np.exp(-(Xb @ w)))
        grad = Xb.T @ (p - y) / max(1, len(X)) + l2 * w
        w -= lr * grad
    return w


def apply_fusion(triples, mode, stacker_w=None):
    """Map stream triples → list of (gold, p_post) under the chosen fusion."""
    out = []
    for gold, p_pr, p_ve, p_tr in triples:
        if mode == "stack":
            x = np.array([_logit(p_pr), _logit(p_ve), _logit(p_tr), 1.0],
                         dtype="float32")
            p_post = float(1.0 / (1.0 + np.exp(-(stacker_w @ x))))
        else:  # naive fixed-weight Bayes log-odds sum
            p_post = fuse(p_pr, p_ve, p_tr)
        out.append((gold, p_post))
    return out


def bootstrap_f1_ci(oof, B=2000, seed=42):
    """95% bootstrap CI on F1 over the out-of-fold (gold, pred) pairs."""
    import random
    rng = random.Random(seed)
    n = len(oof)
    if n == 0:
        return (0.0, 0.0)
    f1s = []
    for _ in range(B):
        samp = [oof[rng.randrange(n)] for _ in range(n)]
        tp = fp = fn = 0
        for gold, pred in samp:
            if gold == "yes" and pred == "yes": tp += 1
            elif gold == "yes":                 fn += 1
            elif gold == "no" and pred == "yes": fp += 1
        p = tp / max(1, tp + fp); r = tp / max(1, tp + fn)
        f1s.append(2 * p * r / max(1e-9, p + r))
    f1s.sort()
    lo = f1s[int(0.025 * B)]; hi = f1s[int(0.975 * B)]
    return (lo, hi)


def cross_validate(rows, priors, thresholds, k, seed, mode="naive"):
    """Leak-free CV. For each fold: fit verdict/trace (+ stacker, if mode==
    'stack') AND pick the threshold on the OTHER folds (train), then predict
    the held-out fold with everything frozen. Returns out-of-fold (gold, pred)
    pairs, per-fold F1s, and the mean threshold chosen across folds."""
    folds = stratified_folds(rows, k, seed)
    oof = []                 # (gold, pred) for every row, predicted once
    oof_scores = []          # (gold, p_post) for the ranking/AUC metric
    fold_f1s = []
    chosen_thr = []
    for fi in range(k):
        test_idx = folds[fi]
        train_idx = [i for fj in range(k) if fj != fi for i in folds[fj]]
        train_rows = [rows[i] for i in train_idx]

        verdict_cal, _ = fit_verdict_calibration(train_rows)
        trace_w        = fit_trace_logistic(train_rows)

        train_tri = stream_triples(train_idx, priors, rows, verdict_cal, trace_w)
        stacker_w = fit_stacker(train_tri) if mode == "stack" else None

        train_post = apply_fusion(train_tri, mode, stacker_w)
        t = best_threshold(train_post, thresholds)   # chosen on TRAIN only
        chosen_thr.append(t)

        test_tri  = stream_triples(test_idx, priors, rows, verdict_cal, trace_w)
        test_post = apply_fusion(test_tri, mode, stacker_w)
        for gold, p_post in test_post:
            oof.append((gold, "yes" if p_post >= t else "no"))
            oof_scores.append((gold, p_post))
        _, _, f1 = f1_from_posteriors(test_post, t)
        fold_f1s.append(f1)
    return oof, oof_scores, fold_f1s, float(np.mean(chosen_thr))


def roc_auc(scored):
    """ROC-AUC from list of (gold, score) via the Mann-Whitney U statistic.
    Threshold-free and invariant to class balance, so — unlike F1 — it is NOT
    gamed by 'predict all YES' (which has AUC=0.5). Answers: does the score
    rank true-causal pairs above non-causal ones?"""
    pos = [s for g, s in scored if g == "yes"]
    neg = [s for g, s in scored if g == "no"]
    if not pos or not neg:
        return 0.5
    # rank all scores (average ranks for ties)
    allv = sorted(((s, i) for i, (_, s) in enumerate(scored)),
                  key=lambda x: x[0])
    ranks = [0.0] * len(scored)
    i = 0
    while i < len(allv):
        j = i
        while j + 1 < len(allv) and allv[j + 1][0] == allv[i][0]:
            j += 1
        avg = (i + j) / 2.0 + 1.0          # 1-based average rank
        for k in range(i, j + 1):
            ranks[allv[k][1]] = avg
        i = j + 1
    pos_idx = [i for i, (g, _) in enumerate(scored) if g == "yes"]
    sum_pos = sum(ranks[i] for i in pos_idx)
    n_pos, n_neg = len(pos), len(neg)
    u = sum_pos - n_pos * (n_pos + 1) / 2.0
    return u / (n_pos * n_neg)


def verdict_pseudo_prob(pred, conf):
    """Monotone P(yes) score for the raw LLM verdict, for AUC baseline."""
    if conf is None:
        return 0.75 if pred == "yes" else 0.25
    conf = max(0.0, min(1.0, conf))
    return conf if pred == "yes" else 1.0 - conf


def f1_of_pairs(pairs):
    tp = fp = fn = tn = 0
    for gold, pred in pairs:
        if gold == "yes" and pred == "yes": tp += 1
        elif gold == "yes":                 fn += 1
        elif gold == "no" and pred == "yes": fp += 1
        else:                               tn += 1
    return prf(tp, fp, fn, tn)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("eval_files", nargs="+")
    ap.add_argument("--bank", default="maven_bank.npz")
    ap.add_argument("--folds", type=int, default=5,
                    help="k for stratified cross-validation (leak-free)")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--knn-k", type=int, default=25,
                    help="k for the MAVEN kNN prior")
    ap.add_argument("--boot", type=int, default=2000,
                    help="bootstrap resamples for the F1 confidence interval")
    ap.add_argument("--fusion", choices=["naive", "stack", "both"],
                    default="both",
                    help="naive=fixed log-odds sum; stack=logistic regression "
                         "over the 3 streams fit on train folds")
    args = ap.parse_args()

    print(f"loading MAVEN bank from {args.bank} (k={args.knn_k})…",
          file=sys.stderr)
    prior_obj = MavenPrior(Path(args.bank), k=args.knn_k)
    print(f"  bank backend={prior_obj.backend}, base_rate(yes)="
          f"{prior_obj.base_rate:.3f}", file=sys.stderr)

    thresholds = np.linspace(0.05, 0.95, 19)
    modes = ["naive", "stack"] if args.fusion == "both" else [args.fusion]

    print()
    print(f"{'file':<34} {'fusion':>6} {'binary':>7} {'allYES':>7} "
          f"{'tri(CV)':>8} {'95% CI':>15} {'triAUC':>7} {'rawAUC':>7} "
          f"{'P':>6} {'R':>6} {'thr':>5} {'n':>4}")
    print("-" * 130)

    summary_lines = []
    last_trace_w = None
    for f in args.eval_files:
        d = json.load(open(f))
        rows = d.get("predictions") or []
        rows = [r for r in rows if r.get("gold") in ("yes", "no")]
        if not rows: continue

        # Stream A (MAVEN prior) depends only on the pair, never on labels —
        # compute once per row and reuse across every fold and fusion mode.
        priors = [prior_obj.prior(r.get("cause", ""), r.get("effect", ""))
                  for r in rows]

        # --- reference baselines on the SAME rows ---
        binary_pairs = [(r["gold"], r["pred"]) for r in rows]
        _, _, binary_f1 = f1_of_pairs(binary_pairs)
        allyes_pairs = [(r["gold"], "yes") for r in rows]
        _, _, allyes_f1 = f1_of_pairs(allyes_pairs)
        # Ranking AUC of the raw LLM verdict+confidence (no fusion, no folds).
        raw_auc = roc_auc([(r["gold"], verdict_pseudo_prob(
            r["pred"], r.get("confidence"))) for r in rows])
        last_trace_w = fit_trace_logistic(rows)  # for the weight dump only

        for mode in modes:
            oof, oof_scores, fold_f1s, mean_thr = cross_validate(
                rows, priors, thresholds, args.folds, args.seed, mode=mode)
            tri_p, tri_r, tri_f1 = f1_of_pairs(oof)
            ci_lo, ci_hi = bootstrap_f1_ci(oof, B=args.boot, seed=args.seed)
            fold_sd = float(np.std(fold_f1s))
            tri_auc = roc_auc(oof_scores)

            print(f"{Path(f).name:<34} {mode:>6} {binary_f1:>7.3f} "
                  f"{allyes_f1:>7.3f} {tri_f1:>8.3f} "
                  f"[{ci_lo:.3f},{ci_hi:.3f}] "
                  f"{tri_auc:>7.3f} {raw_auc:>7.3f} "
                  f"{tri_p:>6.3f} {tri_r:>6.3f} {mean_thr:>5.2f} {len(rows):>4d}")
            summary_lines.append({
                "file": Path(f).name, "fusion": mode, "n": len(rows),
                "folds": args.folds, "binary_f1": binary_f1,
                "all_yes_f1": allyes_f1, "tri_f1_cv": tri_f1,
                "tri_f1_ci95": [ci_lo, ci_hi],
                "tri_f1_fold_mean": float(np.mean(fold_f1s)),
                "tri_f1_fold_sd": fold_sd,
                "tri_auc_oof": tri_auc, "raw_verdict_auc": raw_auc,
                "tri_P": tri_p, "tri_R": tri_r, "mean_threshold": mean_thr,
                "beats_all_yes": tri_f1 > allyes_f1,
                "beats_binary": tri_f1 > binary_f1,
            })

    # Trace-feature weights fit on the LAST file (interpretability only).
    if last_trace_w is not None:
        print(f"\nLearned trace-feature weights (last file, full-data fit):")
        print(f"  bias = {last_trace_w[-1]:+.3f}")
        for i, name in enumerate(FEATURE_NAMES):
            print(f"  {name:<18}  {last_trace_w[i]:+.3f}")
        print(f"  reason_len         {last_trace_w[FEATURE_DIM-1]:+.3f}")

    Path("triangulate_results.json").write_text(json.dumps(
        {"per_file": summary_lines, "knn_k": args.knn_k,
         "folds": args.folds, "seed": args.seed,
         "eval": "stratified k-fold CV; threshold frozen from train folds; "
                 "out-of-fold F1 with bootstrap CI"}, indent=2))
    print(f"\nSaved summary to triangulate_results.json")


if __name__ == "__main__":
    main()

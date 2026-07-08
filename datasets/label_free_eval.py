#!/usr/bin/env python3
"""label_free_eval.py -- baselines, abstention/calibration, and leave-one-domain-out
transfer for pathway prediction. All deterministic (embedding kNN + rules); no API.

- Baselines: random (1/7), majority-class, a keyword/rule classifier, vs embedding kNN.
- Calibration/abstention: use the kNN vote margin as confidence; report accuracy at
  coverage, so the confident core is separated from the abstain set.
- Leave-one-domain-out (LODO): hold out a domain group, reference on the rest, predict
  the held-out group -- including the flagship "historical analogues -> AI cases" cut.
"""
import json, os, math, collections
import numpy as np
from pathway_matcher import embed, obs_text

HERE = os.path.dirname(os.path.abspath(__file__))
K = 5
PATHWAYS = ["foreign_free_riding", "enforcement_gap", "capability_leakage",
            "open_proliferation", "governance_lag", "rivalry_acceleration", "systemic_dependency"]
KW = {  # surface keywords -> pathway (deliberately shallow, to test triviality)
 "open_proliferation": ["open", "weights", "released", "download", "torrent", "mirror", "public"],
 "foreign_free_riding": ["foreign", "offshore", "jurisdiction", "outside", "export", "cross-border", "abroad"],
 "capability_leakage": ["leak", "stole", "stolen", "exfiltrat", "pilfer", "intermediary", "resale", "black market", "transfer"],
 "governance_lag": ["pre-deployment", "outpace", "faster", "update", "delay", "post-deployment", "monitoring", "growing", "lag", "keep up"],
 "enforcement_gap": ["enforce", "penalty", "sanction", "pause", "authority", "reporting", "incident", "unsanction"],
 "rivalry_acceleration": ["race", "arms", "rival", "restraint", "treaty", "breach", "compete", "leader"],
 "systemic_dependency": ["dependency", "cascade", "fallback", "single", "shared", "blackout", "correlated", "grid", "concentrat"],
}


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0, 0.0)
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d
    h = (z / d) * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return round(p, 3), round(max(0, c - h), 3), round(min(1, c + h), 3)


def keyword_predict(text):
    t = text.lower()
    score = {p: sum(t.count(w) for w in ws) for p, ws in KW.items()}
    best = max(score.values())
    return max(score, key=score.get) if best > 0 else "governance_lag"


def knn_vote(sims, rows, idx, exclude=None):
    s = sims.copy()
    if exclude is not None:
        s[exclude] = -1e9
    order = np.argsort(-s)[:K]
    votes = collections.Counter(rows[j]["_p"] for j in order)
    (p1, c1), = votes.most_common(1)
    c2 = votes.most_common(2)[1][1] if len(votes) > 1 else 0
    ranked = [p for p, _ in votes.most_common()]
    return p1, ranked[:2], (c1 - c2) / K  # margin in [0,1]


def main():
    rows = [json.loads(l) for l in open(os.path.join(HERE, "chains.jsonl"))]
    for r in rows:
        r["_p"] = r["chain_label"]["pathway"]
        r["_ai"] = not r["domain"].endswith("_analogue")
    X, backend = embed([obs_text(r) for r in rows])
    n = len(rows)
    gold = [r["_p"] for r in rows]

    # ---- baselines (top-1) ----
    maj = collections.Counter(gold).most_common(1)[0]
    kw_hits = sum(keyword_predict(obs_text(rows[i])) == gold[i] for i in range(n))
    knn_hits, knn_top2, margins = 0, 0, []
    for i in range(n):
        p1, top2, m = knn_vote(X @ X[i], rows, i, exclude=i)
        knn_hits += (p1 == gold[i]); knn_top2 += (gold[i] in top2); margins.append((i, m, p1 == gold[i]))
    out = {"backend": backend, "n": n, "n_pathways": len(PATHWAYS),
           "baselines": {
               "random_1_of_7": round(1/7, 3),
               "majority_class": {"pathway": maj[0], "acc": wilson(maj[1], n)},
               "keyword_rule": wilson(kw_hits, n),
               "embedding_knn_top1": wilson(knn_hits, n),
               "embedding_knn_top2": wilson(knn_top2, n)}}

    # ---- abstention / calibration: accuracy at coverage (sort by margin desc) ----
    ms = sorted(margins, key=lambda x: -x[1])
    cal = []
    for cov in (1.0, 0.8, 0.6, 0.4):
        k = max(1, int(round(cov * n)))
        sub = ms[:k]
        acc = sum(c for _, _, c in sub) / k
        cal.append({"coverage": round(k/n, 2), "n": k, "accuracy_on_covered": round(acc, 3)})
    out["calibration_abstention"] = cal

    # ---- leave-one-domain-out ----
    groups = collections.defaultdict(list)
    for i, r in enumerate(rows):
        groups[r["domain"]].append(i)
    lodo = {}
    for dom, idxs in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        if len(idxs) < 3:
            continue
        ref = [j for j in range(n) if j not in set(idxs)]
        refset = np.array(ref)
        hit = 0
        for i in idxs:
            s = X[refset] @ X[i]
            order = refset[np.argsort(-s)[:K]]
            p1 = collections.Counter(rows[j]["_p"] for j in order).most_common(1)[0][0]
            hit += (p1 == gold[i])
        lodo[dom] = {"n": len(idxs), "acc": wilson(hit, len(idxs))}
    # flagship: historical analogues -> AI cases
    ai_idx = [i for i in range(n) if rows[i]["_ai"]]
    hist = np.array([i for i in range(n) if not rows[i]["_ai"]])
    hit1 = hit2 = 0
    for i in ai_idx:
        s = X[hist] @ X[i]
        order = hist[np.argsort(-s)[:K]]
        votes = collections.Counter(rows[j]["_p"] for j in order).most_common()
        top2 = [p for p, _ in votes[:2]]
        hit1 += (votes[0][0] == gold[i]); hit2 += (gold[i] in top2)
    out["lodo_per_domain"] = lodo
    out["historical_to_AI"] = {"n_ai": len(ai_idx), "n_hist_reference": int(len(hist)),
                               "top1": wilson(hit1, len(ai_idx)), "top2": wilson(hit2, len(ai_idx))}

    json.dump(out, open(os.path.join(HERE, "label_free_eval_results.json"), "w"), indent=2)
    b = out["baselines"]
    print(f"backend {backend}  n={n}\n--- baselines (pathway top-1) ---")
    print(f"  random 1/7            {b['random_1_of_7']}")
    print(f"  majority ({b['majority_class']['pathway']})  {b['majority_class']['acc']}")
    print(f"  keyword/rule          {b['keyword_rule']}")
    print(f"  embedding kNN top-1   {b['embedding_knn_top1']}   top-2 {b['embedding_knn_top2']}")
    print("--- calibration: accuracy at coverage ---")
    for c in cal:
        print(f"  coverage {c['coverage']}  (n={c['n']})  acc {c['accuracy_on_covered']}")
    print("--- leave-one-domain-out (per domain) ---")
    for d, v in lodo.items():
        print(f"  hold out {d:32s} n={v['n']:2d}  acc {v['acc'][0]}")
    h = out["historical_to_AI"]
    print(f"--- historical analogues -> AI cases ({h['n_ai']} AI, {h['n_hist_reference']} historical) ---")
    print(f"  top-1 {h['top1'][0]} {h['top1'][1:]}   top-2 {h['top2'][0]} {h['top2'][1:]}")
    print("Saved -> label_free_eval_results.json")


if __name__ == "__main__":
    main()

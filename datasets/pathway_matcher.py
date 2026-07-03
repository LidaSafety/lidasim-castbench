#!/usr/bin/env python3
"""pathway_matcher.py -- train on past cases, match recent (2023-2026) events.

Demonstrates the dataset's payoff: given only a NEW event's observable description
(summary + source excerpt), retrieve the most similar PRIOR governance-failure
chains and transfer their diagnosis -- pathway, bottleneck, and candidate repair.
This is the "who benefits" answer: a policy analyst hands in a 2025 event and gets
back "this recurs as pathway X (precedent: <past case>), bottleneck Y, repair Z."

Design (honest temporal generalization, no leakage):
  reference (train) = items dated <= 2022  (mostly 30y historical analogues)
  query     (test)  = items dated 2023-2026 (recent AI governance events)
The query text is ONLY what is observable for a new event (summary + excerpt);
the chain labels we predict are never shown to the matcher. Embeddings are
sentence-transformers/all-MiniLM-L6-v2 (deterministic, offline); a TF-IDF cosine
matcher is the fallback so the script always runs. We report top-1/top-2 pathway
match accuracy with 95% Wilson CIs vs a majority-class baseline, how often a
recent event matches a genuinely older (<=2019) precedent (recurrence), and a
low-similarity "candidate-novel" flag. Also writes the dataset milestone timeline.
"""
import json, os, math, collections, csv, re, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.dirname(os.path.abspath(__file__))
K = 5
K_RAG = 6           # historical exemplars retrieved per query for the LLM matcher
NOVEL_SIM = 0.35    # below this max-similarity, flag as candidate-novel (no close precedent)
PATHWAYS = ["foreign_free_riding", "enforcement_gap", "capability_leakage",
            "open_proliferation", "governance_lag", "rivalry_acceleration", "systemic_dependency"]
ALIAS = {"open_weight_proliferation": "open_proliferation", "proliferation": "open_proliferation",
         "free_riding": "foreign_free_riding", "leakage": "capability_leakage",
         "lag": "governance_lag", "enforcement": "enforcement_gap",
         "rivalry": "rivalry_acceleration", "systemic": "systemic_dependency",
         "systemic_destabilization": "systemic_dependency"}


def npw(x):
    s = str(x).lower().strip().replace("-", "_").replace(" ", "_")
    return ALIAS.get(s, s)


def _anthropic(model, prompt, max_tokens=300):
    import json as _j, urllib.request
    body = {"model": model, "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request("https://api.anthropic.com/v1/messages",
        data=_j.dumps(body).encode(),
        headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"],
                 "anthropic-version": "2023-06-01", "content-type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=120) as r:
        d = _j.loads(r.read().decode("utf-8", "replace"))
    return "".join(b.get("text", "") for b in d.get("content", []))


def rag_llm_predict(query, exemplars, model):
    """Retrieval-augmented LLM: labeled historical exemplars + query -> pathway (+secondary)."""
    from annotation_agreement import llm, parse_json
    pre = "" if model.startswith("claude") else "/no_think\n"
    ex = "Labeled precedents (governance failures, 1906-2022), each an excerpt mapped to its pathway:\n" + "".join(
        f"- \"{e['source']['excerpt'][:150]}\" -> {e['chain_label']['pathway']}\n" for e in exemplars)
    prompt = (pre + ex +
              "\nThese pathways are recurring governance-failure mechanisms, not domain labels. "
              "Classify the NEW event below into exactly one pathway from this list, by analogy to the "
              "mechanism in the precedents (ignore surface domain): " + str(PATHWAYS) + ".\n\n"
              "NEW event excerpt: \"" + query["source"]["excerpt"] + "\"\n"
              "NEW event summary: " + query["task_input"]["summary"] + "\n\n"
              "Return ONLY JSON: {\"pathway\":\"<one>\",\"pathway_secondary\":\"<one or empty>\"}.")
    san = lambda s: re.sub(r"([:\[,]\s*)\+(\d)", r"\1\2", s or "")
    call = (lambda p, nt: _anthropic(model, p, nt)) if model.startswith("claude") else (lambda p, nt: llm(model, p, num_predict=nt))
    o = parse_json(san(call(prompt, 900))) or parse_json(san(call(prompt, 1600))) or {}
    return npw(o.get("pathway", "")), npw(o.get("pathway_secondary", ""))


def macro_f1(gold, pred, labels):
    f1s = []
    for c in labels:
        tp = sum(g == c and p == c for g, p in zip(gold, pred))
        fp = sum(g != c and p == c for g, p in zip(gold, pred))
        fn = sum(g == c and p != c for g, p in zip(gold, pred))
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        f1s.append(2 * prec * rec / (prec + rec) if prec + rec else 0.0)
    return round(sum(f1s) / len(f1s), 3)


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = (z / d) * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return round(p, 3), round(max(0, c - h), 3), round(min(1, c + h), 3)


def year(it):
    d = (it["source"].get("date") or "")[:4]
    return int(d) if d.isdigit() else 0


def obs_text(it):
    """Only what an analyst would have for a NEW event: summary + source excerpt."""
    return (it["task_input"]["summary"] + ". " + it["source"].get("excerpt", "")).strip()


def embed(texts):
    """sentence-transformers if available offline, else TF-IDF. Returns L2-normed rows."""
    import numpy as np
    try:
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
        from sentence_transformers import SentenceTransformer
        m = SentenceTransformer("all-MiniLM-L6-v2")
        X = np.asarray(m.encode(texts, normalize_embeddings=True), dtype="float32")
        return X, "all-MiniLM-L6-v2"
    except Exception as e:
        from sklearn.feature_extraction.text import TfidfVectorizer
        V = TfidfVectorizer(ngram_range=(1, 2), min_df=1, sublinear_tf=True)
        M = V.fit_transform(texts).toarray().astype("float32")
        n = (M ** 2).sum(1, keepdims=True) ** 0.5
        n[n == 0] = 1
        return M / n, f"tfidf(fallback:{str(e)[:40]})"


def main():
    import numpy as np
    rows = [json.loads(l) for l in open(os.path.join(HERE, "chains.jsonl"))]
    for r in rows:
        r["_y"] = year(r)
        r["_path"] = r["chain_label"]["pathway"]

    # ---- milestone timeline (all items) ----
    tl = sorted(rows, key=lambda r: (r["_y"], r["id"]))
    with open(os.path.join(HERE, "timeline.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["year", "id", "domain", "pathway", "bottleneck", "summary"])
        for r in tl:
            w.writerow([r["_y"], r["id"], r["domain"], r["_path"],
                        r["repair_label"]["bottleneck"], r["task_input"]["summary"]])

    # one embedding for every item; reused by both evaluations
    allX, backend = embed([obs_text(r) for r in rows])

    def knn_predict(qvec, cand_idx, cand_rows):
        s = allX[cand_idx] @ qvec
        order = list(np.argsort(-s))
        nn = [cand_rows[j] for j in order[:K]]
        nnsim = [float(s[j]) for j in order[:K]]
        vote = collections.defaultdict(float)
        for r, sc in zip(nn, nnsim):
            vote[r["_path"]] += max(sc, 0.0)
        ranked = sorted(vote, key=lambda p: -vote[p])
        return ranked, nn[0], nnsim[0]

    # ---- (A) leave-one-out over the whole corpus: deployed-tool setup ----
    idx_all = np.arange(len(rows))
    loo_t1 = loo_t2 = 0
    loo_recent = []  # (ok1, ok2) for 2023-2026 items
    per = collections.defaultdict(lambda: [0, 0])
    for i, q in enumerate(rows):
        mask = idx_all[idx_all != i]
        ranked, _, _ = knn_predict(allX[i], mask, [rows[j] for j in mask])
        ok1, ok2 = ranked[0] == q["_path"], q["_path"] in ranked[:2]
        loo_t1 += ok1; loo_t2 += ok2
        per[q["_path"]][0] += ok1; per[q["_path"]][1] += 1
        if q["_y"] >= 2023:
            loo_recent.append((ok1, ok2))
    nA = len(rows)
    rec1 = sum(a for a, _ in loo_recent); rec2 = sum(b for _, b in loo_recent); nR = len(loo_recent)

    # ---- (B) strict temporal transfer: train <=2022 -> match 2023-2026 ----
    ref = [r for r in rows if 0 < r["_y"] <= 2022]
    qry = [r for r in rows if r["_y"] >= 2023]
    refidx = np.array([i for i, r in enumerate(rows) if 0 < r["_y"] <= 2022])

    refrows = [rows[j] for j in refidx]
    results, top1, top2, recur, novel = [], 0, 0, 0, 0
    for q in qry:
        i = rows.index(q)
        ranked, precedent, topsim = knn_predict(allX[i], refidx, refrows)
        pred1 = ranked[0]
        pred2 = ranked[:2]
        nnsim = [topsim]
        ok1 = pred1 == q["_path"]
        ok2 = q["_path"] in pred2
        top1 += ok1
        top2 += ok2
        is_recur = precedent["_y"] <= 2019
        recur += is_recur
        is_novel = nnsim[0] < NOVEL_SIM
        novel += is_novel
        results.append({
            "id": q["id"], "year": q["_y"], "domain": q["domain"],
            "true_pathway": q["_path"], "pred_pathway": pred1,
            "pred_top2": pred2, "correct_top1": ok1, "correct_top2": ok2,
            "matched_precedent": {
                "id": precedent["id"], "year": precedent["_y"],
                "domain": precedent["domain"], "pathway": precedent["_path"],
                "similarity": round(nnsim[0], 3),
                # the transferred diagnosis (the actual payoff):
                "bottleneck": precedent["repair_label"]["bottleneck"],
                "suggested_repair": precedent["repair_label"]["correct_repair"],
            },
            "cross_era_recurrence": is_recur, "candidate_novel": is_novel,
        })

    n = len(qry)
    maj = collections.Counter(r["_path"] for r in ref).most_common(1)[0][0]
    maj_acc = sum(q["_path"] == maj for q in qry) / n

    # ---- (C) retrieval-augmented LLM: history(<=2022) exemplars -> classify 2023-2026 ----
    rag = None
    rag_model = os.environ.get("RAG_MODEL", "qwen3:8b")
    try:
        from annotation_agreement import llm as _probe  # noqa: F401
        gold, pred1l, t1, t1g, t2 = [], [], 0, 0, 0
        rrows = []
        for q in qry:
            i = rows.index(q)
            s = allX[refidx] @ allX[i]
            nn = [refrows[j] for j in list(np.argsort(-s))[:K_RAG]]
            p1, p2 = rag_llm_predict(q, nn, rag_model)
            gp, gs = q["_path"], q["chain_label"].get("pathway_secondary", "")
            ok1 = bool(p1 == gp)                                   # strict: pred == gold primary
            ok1g = bool(p1 in (gp, gs))                            # pred in {gold primary, secondary}
            ok2 = bool(p1 in (gp, gs) or (p2 and p2 in (gp, gs)))  # either pred in either gold
            t1 += int(ok1); t1g += int(ok1g); t2 += int(ok2)
            gold.append(gp); pred1l.append(p1)
            rrows.append({"id": q["id"], "year": q["_y"], "true": gp,
                          "pred": p1, "pred_secondary": p2, "ok1": ok1, "ok1_gold2": ok1g, "ok2": ok2})
            print(f"  RAG {q['id']}({q['_y']}) true={gp:<20} pred={p1:<20} {'OK' if ok1 else ('~' if ok1g else 'X')}")
        rag = {"model": rag_model, "k_exemplars": K_RAG, "n": n,
               "top1_strict": wilson(t1, n), "pred_in_gold_primary_or_secondary": wilson(t1g, n),
               "either_pred_either_gold": wilson(t2, n),
               "macro_f1_strict": macro_f1(gold, pred1l, PATHWAYS), "rows": rrows}
    except Exception as e:
        print(f"[RAG-LLM skipped: {str(e)[:80]}]")

    out = {
        "backend": backend, "k": K,
        "loo_whole_corpus": {
            "n": nA, "top1": wilson(loo_t1, nA), "top2": wilson(loo_t2, nA),
            "recent_2023_2026": {"n": nR, "top1": wilson(rec1, nR), "top2": wilson(rec2, nR)},
            "per_pathway_top1": {p: f"{c[0]}/{c[1]}" for p, c in sorted(per.items())},
        },
        "temporal_transfer": {
            "n_reference_pre2023": len(ref), "n_query_2023_2026": n,
            "reference_pathways": dict(collections.Counter(r["_path"] for r in ref)),
            "top1_accuracy": wilson(top1, n), "top2_accuracy": wilson(top2, n),
            "majority_baseline": round(maj_acc, 3), "majority_class": maj,
            "cross_era_recurrence_rate": wilson(recur, n),
            "candidate_novel": novel,
            "rows": results,
        },
        "rag_llm_temporal": rag,
    }
    json.dump(out, open(os.path.join(HERE, "pathway_matcher_results.json"), "w"), indent=2)

    print(f"backend: {backend}  k={K}")
    print(f"\n=== (A) leave-one-out over whole corpus (deployed-tool setup) ===")
    print(f"all {nA}: top-1 {out['loo_whole_corpus']['top1'][0]} CI {out['loo_whole_corpus']['top1'][1:]}"
          f" | top-2 {out['loo_whole_corpus']['top2'][0]} CI {out['loo_whole_corpus']['top2'][1:]}")
    print(f"recent 2023-2026 ({nR}): top-1 {out['loo_whole_corpus']['recent_2023_2026']['top1'][0]}"
          f" | top-2 {out['loo_whole_corpus']['recent_2023_2026']['top2'][0]}")
    print(f"per-pathway top-1: {out['loo_whole_corpus']['per_pathway_top1']}")
    print(f"\n=== (B) strict temporal transfer: history(<=2022) -> 2023-2026 ===")
    print(f"reference (<=2022): {len(ref)}   query (2023-2026): {n}")
    print(f"reference pathway coverage: {out['temporal_transfer']['reference_pathways']}")
    print(f"pathway match top-1: {out['temporal_transfer']['top1_accuracy'][0]} "
          f"95% CI {out['temporal_transfer']['top1_accuracy'][1:]}   (majority baseline {maj_acc:.3f})")
    print(f"pathway match top-2: {out['temporal_transfer']['top2_accuracy'][0]} 95% CI {out['temporal_transfer']['top2_accuracy'][1:]}")
    print(f"recent event matched a <=2019 precedent: {recur}/{n} "
          f"({out['temporal_transfer']['cross_era_recurrence_rate'][0]})  [recurrence of historical mechanisms]")
    print(f"candidate-novel (no close precedent, sim<{NOVEL_SIM}): {novel}/{n}")
    print("\nexample matches (recent event -> nearest prior precedent -> transferred repair):")
    for r in results[:8]:
        p = r["matched_precedent"]
        mark = "OK" if r["correct_top1"] else ("~" if r["correct_top2"] else "X")
        print(f"  [{mark}] {r['id']} ({r['year']}) {r['true_pathway']:<20} "
              f"<- {p['id']}({p['year']}) {p['pathway']:<20} sim={p['similarity']} "
              f"=> bottleneck={p['bottleneck']}")
    if rag:
        print(f"\n=== (C) retrieval-augmented LLM ({rag['model']}): history -> 2023-2026 ===")
        print(f"top-1 strict {rag['top1_strict'][0]} CI {rag['top1_strict'][1:]} | "
              f"pred in gold(primary|secondary) {rag['pred_in_gold_primary_or_secondary'][0]} "
              f"CI {rag['pred_in_gold_primary_or_secondary'][1:]} | "
              f"either/either {rag['either_pred_either_gold'][0]} | macro-F1 {rag['macro_f1_strict']}")
    print("\nSaved -> datasets/pathway_matcher_results.json, datasets/timeline.csv")


if __name__ == "__main__":
    main()

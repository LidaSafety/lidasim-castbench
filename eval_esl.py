#!/usr/bin/env python3
"""
eval_esl.py — evaluate the verify-event pipeline on EventStoryLine v1.5.

Pipeline under test:
  candidate pair (sentence_A, sentence_B)
    -> retrieve top-K MAVEN-ERE patterns (kNN, hashed BoW)
    -> inject patterns + 5-point reasoning checklist
    -> Qwen3-8B with `think: true`
    -> parse YES/NO verdict from JSON output

Metrics: precision, recall, F1 on a balanced sample of EventStoryLine
PLOT_LINKs (positive=PRECONDITION or FALLING_ACTION) vs same-document
non-linked event pairs (negative).

Comparable to published numbers in:
  - Caselli & Inel 2018 (EventStoryLine paper, OP baseline ~22% F1)
  - SERE / ICCL / Pattern RAG (2024-2025 best ~60-70% F1)

Outputs eval_esl_results.json with per-pair predictions for inspection.

Usage:
    LLM_MODEL=qwen3:8b python3 eval_esl.py [--sample 100] [--seed 42]
"""
from __future__ import annotations
import argparse, json, os, random, re, sys, time, hashlib
import xml.etree.ElementTree as ET
import urllib.request
from pathlib import Path
from collections import defaultdict
import numpy as np

HERE = Path(__file__).parent
ESL = HERE / "esl" / "annotated_data" / "v1.5"
MAVEN_BANK = HERE / "maven_bank.npz"
EMBED_DIM_BOW = 256

LLM_URL   = os.environ.get("LLM_URL",   "http://localhost:11434/api/generate")
LLM_MODEL = os.environ.get("LLM_MODEL", "qwen3:8b")

CAUSAL_RELTYPES = {"PRECONDITION", "FALLING_ACTION"}


# ---------- embedding + MAVEN bank (same as serve_theater) -----------------
def embed_bow(text: str) -> np.ndarray:
    vec = np.zeros(EMBED_DIM_BOW, dtype="float32")
    for t in re.findall(r"[A-Za-z][A-Za-z0-9_-]+", (text or "").lower()):
        if len(t) < 3: continue
        h = int.from_bytes(hashlib.md5(t.encode()).digest()[:4], "big")
        vec[h % EMBED_DIM_BOW] += 1.0
    n = float(np.linalg.norm(vec))
    return vec / n if n > 0 else vec


class MavenBank:
    def __init__(self, path: Path, retrieve_mode: str = "text"):
        z = np.load(path, allow_pickle=True)
        self.vecs = z["vecs"].astype("float32")
        self.labels = z["labels"]
        self.texts = z["texts"]
        self.relations = z["relations"]
        # SERE-style structural retrieval needs trigger-pair embeddings,
        # added in v3 of the bank format.
        self.trigger_vecs = (z["trigger_vecs"].astype("float32")
                              if "trigger_vecs" in z.files else None)
        # backend label was added in v2 — fall back to bow if missing
        self.backend = (str(z["backend"][0]) if "backend" in z.files
                         else f"bow:dim{self.vecs.shape[1]}")
        self.retrieve_mode = retrieve_mode   # 'text' | 'structural' | 'hybrid'
        self.st_model = None
        if self.backend.startswith("st:"):
            from sentence_transformers import SentenceTransformer
            model_name = self.backend.split(":", 1)[1]
            self.st_model = SentenceTransformer(model_name)
        print(f"  MAVEN-ERE bank: {len(self.labels)} patterns "
              f"({(self.labels=='yes').sum()} yes, "
              f"{(self.labels=='no').sum()} no) "
              f"backend={self.backend} retrieve_mode={retrieve_mode}",
              file=sys.stderr)

    def _embed_query(self, text: str) -> np.ndarray:
        if self.st_model is not None:
            v = self.st_model.encode([text], normalize_embeddings=True,
                                      convert_to_numpy=True,
                                      show_progress_bar=False)
            return v[0].astype("float32")
        return embed_bow(text)

    def retrieve(self, query_text: str, k_pos=6, k_neg=3,
                  trigger_query: str | None = None):
        qv = self._embed_query(query_text)
        if np.linalg.norm(qv) == 0: return []
        # text-similarity score over full-sentence vectors
        sims_text = self.vecs @ qv
        # SERE-style trigger-pair similarity (only when bank has trigger_vecs
        # AND caller passed an explicit trigger_query).
        sims_trig = None
        if (self.retrieve_mode in ("structural", "hybrid")
                and self.trigger_vecs is not None and trigger_query):
            tv = self._embed_query(trigger_query)
            if np.linalg.norm(tv) > 0:
                sims_trig = self.trigger_vecs @ tv
        if self.retrieve_mode == "structural" and sims_trig is not None:
            sims = sims_trig
        elif self.retrieve_mode == "hybrid" and sims_trig is not None:
            # Equal-weight combination — the published SERE paper uses
            # learned weights, but for our zero-shot setting 50/50 is a
            # reasonable starting point.
            sims = 0.5 * sims_text + 0.5 * sims_trig
        else:
            sims = sims_text
        pos_idx = np.where(self.labels == "yes")[0]
        neg_idx = np.where(self.labels == "no")[0]
        top_p = pos_idx[np.argsort(-sims[pos_idx])[:k_pos]]
        top_n = neg_idx[np.argsort(-sims[neg_idx])[:k_neg]]
        out = []
        for i in top_p:
            out.append({"text": str(self.texts[i]), "label": "yes",
                         "rel": str(self.relations[i]),
                         "score": float(sims[i])})
        for i in top_n:
            out.append({"text": str(self.texts[i]), "label": "no",
                         "rel": str(self.relations[i]),
                         "score": float(sims[i])})
        return out


# ---------- LLM call (think-mode for reasoning) ----------------------------
def llm_call(prompt: str, timeout=180, think=True, num_predict=4096) -> str:
    body = json.dumps({
        "model": LLM_MODEL, "prompt": prompt, "stream": False,
        "think": bool(think),
        "options": {"temperature": 0.3, "num_predict": int(num_predict)}
    }).encode("utf-8")
    req = urllib.request.Request(LLM_URL, data=body,
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.loads(r.read().decode("utf-8", "replace"))
    text = d.get("response") or ""
    return re.sub(r"<think>.*?</think>\s*", "", text, flags=re.S).strip()


def build_prompt(cause_sent, effect_sent, patterns):
    lines = [
        "You are a careful catastrophic-risk analyst. Decide whether event A"
        " plausibly caused event B. REASON STEP-BY-STEP, then output your"
        " verdict.",
        "",
        "Reasoning checklist:",
        "  1. Do A and B share specific actors, organizations, or regions?",
        "  2. Is there a plausible causal MECHANISM (not just correlation)?",
        "  3. Is the lag (if any) consistent with that mechanism?",
        "  4. Could B exist without A?",
        "  5. Are A and B the SAME underlying event reported differently?",
        "",
        "Be conservative. Answer NO when shared keywords alone link A and B,",
        "or when the chain of causation is too speculative.",
    ]
    if patterns:
        lines += [
            "",
            "KNOWN CAUSAL PATTERNS (retrieved from MAVEN-ERE, expert-annotated):",
        ]
        for p in patterns:
            tag = "YES" if p["label"] == "yes" else " NO"
            lines.append(
                f"  [{tag}] ({p['rel']}, sim={p['score']:.2f}) "
                f"{p['text'][:240]}")
    lines += [
        "",
        f"A: {cause_sent}",
        f"B: {effect_sent}",
        "",
        "After reasoning, output exactly ONE JSON object on the LAST line:",
        '  {"verified": true|false, "confidence": 0.0-1.0, "reason": "<one sentence>"}',
        "No prose after the JSON.",
    ]
    return "\n".join(lines)


def parse_verdict(text: str):
    # Find the last {...} on its own that looks like our JSON
    m = list(re.finditer(r"\{[^{}]*\"verified\"[^{}]*\}", text, re.S))
    if not m:
        return None, None, "no JSON in output"
    try:
        obj = json.loads(m[-1].group(0))
    except Exception as e:
        return None, None, f"JSON parse fail: {e}"
    return (bool(obj.get("verified")),
            float(obj["confidence"]) if obj.get("confidence") is not None else None,
            (obj.get("reason") or "")[:240])


# ---------- EventStoryLine parsing -----------------------------------------
def parse_esl_doc(path: Path):
    """Extract (positive_pairs, negative_pairs) of (cause_sent, effect_sent)."""
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as e:
        return [], []

    # token id -> (sentence_id, text)
    tok = {}
    sent_tokens: dict[int, list[tuple[int, str]]] = defaultdict(list)
    for t in root.findall("token"):
        tid = int(t.get("t_id"))
        sid = int(t.get("sentence"))
        txt = t.text or ""
        tok[tid] = (sid, txt)
        sent_tokens[sid].append((int(t.get("number")), txt))

    # Reconstruct sentence text
    sent_text = {}
    for sid, toks in sent_tokens.items():
        toks.sort()
        sent_text[sid] = " ".join(t for _, t in toks)

    # Markables: m_id -> (sentence_id, trigger_word)
    markables = root.find("Markables")
    if markables is None: return [], []
    mark = {}
    EVENT_TAGS = {"ACTION_OCCURRENCE", "ACTION_REPORTING", "ACTION_STATE",
                  "ACTION_CAUSATIVE", "ACTION_PERCEPTION", "NEG_ACTION_OCCURRENCE"}
    for m in markables:
        if m.tag not in EVENT_TAGS: continue
        mid = int(m.get("m_id"))
        anc = m.find("token_anchor")
        if anc is None: continue
        tid = int(anc.get("t_id"))
        if tid not in tok: continue
        sid, txt = tok[tid]
        mark[mid] = (sid, txt)

    # Relations: PLOT_LINK with relType in CAUSAL_RELTYPES
    rels = root.find("Relations")
    pos_pairs = set()
    if rels is not None:
        for r in rels.findall("PLOT_LINK"):
            if r.get("relType") not in CAUSAL_RELTYPES: continue
            src = r.find("source"); tgt = r.find("target")
            if src is None or tgt is None: continue
            s_mid = int(src.get("m_id"))
            t_mid = int(tgt.get("m_id"))
            if s_mid in mark and t_mid in mark:
                pos_pairs.add((s_mid, t_mid))

    # Build pair texts using sentences (longer than just trigger word)
    def pair_texts(a_mid, b_mid):
        sa, ta = mark[a_mid]; sb, tb = mark[b_mid]
        sent_a = sent_text.get(sa, "")
        sent_b = sent_text.get(sb, "")
        if len(sent_a) < 25 or len(sent_b) < 25: return None
        if sent_a == sent_b: return None
        return sent_a[:260], sent_b[:260], ta, tb

    pos = []
    for a, b in pos_pairs:
        p = pair_texts(a, b)
        if p: pos.append({"cause_sent": p[0], "effect_sent": p[1],
                          "cause_trigger": p[2], "effect_trigger": p[3]})

    # Negatives: random ordered same-doc event pairs NOT in pos_pairs
    mids = list(mark.keys())
    neg = []
    if len(mids) > 2 and pos:
        tried = 0
        while len(neg) < len(pos) and tried < 80:
            tried += 1
            a, b = random.sample(mids, 2)
            if (a, b) in pos_pairs or (b, a) in pos_pairs: continue
            p = pair_texts(a, b)
            if not p: continue
            neg.append({"cause_sent": p[0], "effect_sent": p[1],
                        "cause_trigger": p[2], "effect_trigger": p[3]})
    return pos, neg


# ---------- main eval -------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", type=int, default=100,
                    help="positive sample size (negatives matched 1:1)")
    ap.add_argument("--seed",   type=int, default=42)
    ap.add_argument("--no-patterns", action="store_true",
                    help="ablation: skip MAVEN retrieval (cold baseline)")
    ap.add_argument("--no-negatives", action="store_true",
                    help="ablation: inject YES-only patterns (drop "
                         "contrastive NO examples)")
    ap.add_argument("--k-pos", type=int, default=6,
                    help="how many YES patterns to inject (default 6)")
    ap.add_argument("--k-neg", type=int, default=3,
                    help="how many NO patterns to inject (default 3)")
    ap.add_argument("--retrieve-mode",
                    choices=["text", "structural", "hybrid"],
                    default="text",
                    help="text=full-sentence cosine (default); "
                         "structural=trigger-pair only (SERE-style); "
                         "hybrid=0.5*text + 0.5*trigger")
    ap.add_argument("--out", default="eval_esl_results.json")
    a = ap.parse_args()

    random.seed(a.seed)

    if not ESL.exists():
        sys.exit(f"missing {ESL}; clone EventStoryLine first")
    bank = None if a.no_patterns else MavenBank(MAVEN_BANK,
                                                  retrieve_mode=a.retrieve_mode)

    all_pos, all_neg = [], []
    for xml_path in sorted(ESL.rglob("*.xml")):
        p, n = parse_esl_doc(xml_path)
        all_pos.extend(p); all_neg.extend(n)
    print(f"  parsed {len(all_pos)} positives, {len(all_neg)} negatives "
          f"from ESL v1.5", file=sys.stderr)

    random.shuffle(all_pos); random.shuffle(all_neg)
    pos = all_pos[:a.sample]
    neg = all_neg[:a.sample]
    print(f"  sampling {len(pos)} pos + {len(neg)} neg for eval",
          file=sys.stderr)

    pairs = [(p, "yes") for p in pos] + [(p, "no") for p in neg]
    random.shuffle(pairs)

    tp = fp = tn = fn = 0
    results = []
    t0 = time.time()
    k_pos = a.k_pos
    k_neg = 0 if a.no_negatives else a.k_neg

    def heuristic_trigger(sent: str) -> str:
        """Cheap proxy for an event trigger: the first verb-ish token in
        the sentence. Drops stopwords / determiners. Used for SERE
        structural retrieval when no real NER is available."""
        STOP = {"the","a","an","of","in","on","at","to","for","and","or",
                "but","with","from","by","is","are","was","were","be","been",
                "have","has","had","this","that","these","those","it","its",
                "as","not","no","do","did","does","will","would","could",
                "should","may","might"}
        for tok in re.findall(r"[A-Za-z]+", sent.lower()):
            if len(tok) < 3 or tok in STOP: continue
            return tok
        return ""

    for i, (p, gold) in enumerate(pairs, 1):
        query = (p["cause_sent"] + " . " + p["effect_sent"])
        # Structural retrieval needs a trigger-pair string built from the
        # candidate; cheap heuristic (first verb-ish word) is good enough
        # for kNN. Could be upgraded with spaCy NER later.
        trig_query = None
        if a.retrieve_mode in ("structural", "hybrid"):
            tc = heuristic_trigger(p["cause_sent"])
            te = heuristic_trigger(p["effect_sent"])
            trig_query = f"{tc} -> {te}"
        patterns = (bank.retrieve(query, k_pos=k_pos, k_neg=k_neg,
                                   trigger_query=trig_query)
                    if bank else [])
        prompt = build_prompt(p["cause_sent"], p["effect_sent"], patterns)
        text = ""
        try:
            text = llm_call(prompt)
        except Exception as e:
            print(f"  [{i:3d}/{len(pairs)}] LLM error: {e}", file=sys.stderr)
        verified, conf, reason = parse_verdict(text)
        pred = "yes" if verified else "no"
        if verified is None:
            pred = "no"            # null = abstain → conservatively NO
            reason = reason or "parse_fail"
        if gold == "yes" and pred == "yes": tp += 1
        if gold == "yes" and pred == "no":  fn += 1
        if gold == "no"  and pred == "yes": fp += 1
        if gold == "no"  and pred == "no":  tn += 1

        elapsed = time.time() - t0
        avg = elapsed / i
        eta = avg * (len(pairs) - i)
        print(f"  [{i:3d}/{len(pairs)}] gold={gold} pred={pred} "
              f"conf={conf} | {avg:.1f}s/it ETA {eta/60:.1f}m  "
              f"P={tp/max(1,tp+fp):.2f} R={tp/max(1,tp+fn):.2f}",
              file=sys.stderr)
        results.append({
            "gold": gold, "pred": pred, "confidence": conf,
            "reason": reason,
            "cause": p["cause_sent"][:120],
            "effect": p["effect_sent"][:120],
        })

    precision = tp / max(1, tp + fp)
    recall    = tp / max(1, tp + fn)
    f1 = 2 * precision * recall / max(1e-9, precision + recall)
    accuracy = (tp + tn) / max(1, tp + tn + fp + fn)

    summary = {
        "model": LLM_MODEL, "patterns": "none" if a.no_patterns else "maven",
        "n_pos": len(pos), "n_neg": len(neg),
        "tp": tp, "fp": fp, "tn": tn, "fn": fn,
        "precision": round(precision, 4),
        "recall":    round(recall, 4),
        "f1":        round(f1, 4),
        "accuracy":  round(accuracy, 4),
        "wall_sec":  round(time.time() - t0, 1),
    }
    print("\n=== RESULTS ===")
    for k, v in summary.items(): print(f"  {k:10}: {v}")

    Path(a.out).write_text(json.dumps(
        {"summary": summary, "predictions": results}, indent=2))
    print(f"\nWrote {a.out}")


if __name__ == "__main__":
    main()

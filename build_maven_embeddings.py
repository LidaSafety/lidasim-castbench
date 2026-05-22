#!/usr/bin/env python3
"""
build_maven_embeddings.py — embed each MAVEN-ERE causal pattern so
serve_theater.py can retrieve top-K relevant anchors per verify_event
call via cosine similarity (Pattern RAG / kNN+Pattern RAG style).

Uses the same hashed BoW embedding the server uses when
`sentence-transformers` isn't installed — vectors are byte-compatible
across processes. If you later `pip install sentence-transformers`,
re-run this script with EMBED_BACKEND=local to upgrade to semantic
embeddings.

Output: maven_bank.npz with:
  vecs    (N, dim) float32 — L2-normalized
  labels  (N,)      U3       'yes' | 'no'
  texts   (N,)      object   "cause -> effect" display string
  meta    list of dict per row: {cause_sent, effect_sent, relation, ...}
"""
from __future__ import annotations
import argparse, json, os, re, hashlib, sys
from pathlib import Path
import numpy as np

HERE = Path(__file__).parent
PATTERNS = HERE / "maven_patterns.jsonl"

EMBED_DIM_BOW = 256   # must match serve_theater._embed_text_bow
EMBED_ST_MODEL = "sentence-transformers/all-MiniLM-L6-v2"  # 384-d, ~22MB


def embed_bow(text: str) -> np.ndarray:
    vec = np.zeros(EMBED_DIM_BOW, dtype="float32")
    for t in re.findall(r"[A-Za-z][A-Za-z0-9_-]+", (text or "").lower()):
        if len(t) < 3: continue
        h = int.from_bytes(hashlib.md5(t.encode()).digest()[:4], "big")
        vec[h % EMBED_DIM_BOW] += 1.0
    n = float(np.linalg.norm(vec))
    return vec / n if n > 0 else vec


def pattern_text(p: dict) -> str:
    """The string we embed: cause and effect sentences concatenated.
    Trigger words are listed first so any retrieved match shares core
    event-type vocabulary, not just background sentence words."""
    return (f"{p.get('cause_trigger','')} -> {p.get('effect_trigger','')} . "
            f"{p.get('cause_sent','')} . {p.get('effect_sent','')}")


def pattern_trigger_text(p: dict) -> str:
    """Trigger-only embedding for SERE-style structural retrieval. Captures
    event-type at the lexical level (e.g. "ruled -> bombed") so kNN can
    match by causal structure when sentence wording differs."""
    return f"{p.get('cause_trigger','')} -> {p.get('effect_trigger','')}"


def display_text(p: dict) -> str:
    """Short summary shown to the LLM in the prompt (cause -> effect)."""
    return (f"{p.get('cause_sent','').strip()[:180]} "
            f"=> {p.get('effect_sent','').strip()[:180]}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", choices=["bow", "st"], default="st",
                    help="bow=hashed bag-of-words (no deps), "
                         "st=sentence-transformers (semantic, default)")
    ap.add_argument("--model", default=EMBED_ST_MODEL,
                    help="sentence-transformers model name")
    ap.add_argument("--out", default=str(HERE / "maven_bank.npz"))
    args = ap.parse_args()

    if not PATTERNS.exists():
        sys.exit(f"missing {PATTERNS}; run build_maven_patterns.py first")
    rows = [json.loads(l) for l in PATTERNS.open()]
    print(f"loaded {len(rows)} patterns (backend={args.backend})",
          file=sys.stderr)

    texts_to_embed = [pattern_text(p) for p in rows]
    triggers_to_embed = [pattern_trigger_text(p) for p in rows]

    if args.backend == "st":
        from sentence_transformers import SentenceTransformer
        m = SentenceTransformer(args.model)
        print(f"  encoding with {args.model}...", file=sys.stderr)
        vecs = m.encode(texts_to_embed, normalize_embeddings=True,
                        batch_size=128, show_progress_bar=True,
                        convert_to_numpy=True).astype("float32")
        print(f"  encoding trigger-pairs...", file=sys.stderr)
        trigger_vecs = m.encode(triggers_to_embed, normalize_embeddings=True,
                        batch_size=128, show_progress_bar=True,
                        convert_to_numpy=True).astype("float32")
        backend_tag = f"st:{args.model}"
    else:
        dim = EMBED_DIM_BOW
        vecs = np.zeros((len(rows), dim), dtype="float32")
        trigger_vecs = np.zeros((len(rows), dim), dtype="float32")
        for i, t in enumerate(texts_to_embed):
            vecs[i] = embed_bow(t)
            trigger_vecs[i] = embed_bow(triggers_to_embed[i])
            if (i+1) % 5000 == 0:
                print(f"  embedded {i+1}/{len(rows)}", file=sys.stderr)
        backend_tag = f"bow:dim{dim}"

    labels = np.array([p.get("label", "yes") for p in rows], dtype="U3")
    texts  = np.array([display_text(p) for p in rows], dtype=object)
    relations = np.array([p.get("relation", "") for p in rows], dtype="U16")
    cause_triggers  = np.array([p.get("cause_trigger","")  for p in rows], dtype=object)
    effect_triggers = np.array([p.get("effect_trigger","") for p in rows], dtype=object)
    cause_types     = np.array([p.get("cause_type","")     for p in rows], dtype=object)
    effect_types    = np.array([p.get("effect_type","")    for p in rows], dtype=object)

    np.savez_compressed(args.out, vecs=vecs, trigger_vecs=trigger_vecs,
                         labels=labels, texts=texts, relations=relations,
                         cause_triggers=cause_triggers,
                         effect_triggers=effect_triggers,
                         cause_types=cause_types,
                         effect_types=effect_types,
                         backend=np.array([backend_tag], dtype=object))
    out_path = Path(args.out)
    print(f"wrote {out_path}: {len(rows)} vectors of dim {vecs.shape[1]}, "
          f"{(out_path.stat().st_size / 1024 / 1024):.1f} MB "
          f"(backend={backend_tag})")


if __name__ == "__main__":
    main()

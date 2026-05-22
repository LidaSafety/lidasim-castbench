#!/usr/bin/env python3
"""
build_maven_patterns.py — convert MAVEN-ERE annotations into a
text-pattern bank we can use as in-context anchors for /api/causal/verify_event.

MAVEN-ERE format:
  - 4,480 JSONL documents in MAVEN_ERE/{train,valid,test}.jsonl
  - Each doc: events[], causal_relations {CAUSE: [[id_a, id_b], ...], PRECONDITION: [...]}
  - Each event: {id, type, mention: [{trigger_word, sent_id, ...}]}
  - Sentences in doc.sentences (joined token strings)
  - 57,992 causal relations total (CAUSE + PRECONDITION)

Output: maven_patterns.jsonl — one JSON object per labeled pair:
    {"cause_sent": "...", "effect_sent": "...",
     "cause_trigger": "...", "effect_trigger": "...",
     "cause_type": "...", "effect_type": "...",
     "relation": "CAUSE" | "PRECONDITION", "doc_title": "...",
     "label": "yes"}

Plus negatives sampled from same-document event pairs that have NO causal
relation (we mark `label: "no"`). Useful for contrastive ICL — papers like
SERE / In-Context Contrastive Learning show negatives help discriminate
near-miss pairs.
"""
from __future__ import annotations
import json, random, sys
from pathlib import Path
from collections import defaultdict

HERE = Path(__file__).parent
SRC_DIR = HERE / "maven_ere" / "MAVEN_ERE"
OUT = HERE / "maven_patterns.jsonl"

NEG_PER_DOC = 2   # how many negative pairs to sample per document
random.seed(42)


def sent_text(doc, sid: int) -> str:
    """Sentences are stored as either lists of tokens or joined strings."""
    sents = doc.get("sentences") or []
    if sid < 0 or sid >= len(sents): return ""
    s = sents[sid]
    if isinstance(s, list):
        return " ".join(s).strip()
    return str(s).strip()


def event_info(ev, doc) -> tuple[str, str, str]:
    """Returns (sentence_text, trigger_word, event_type)."""
    mentions = ev.get("mention") or []
    if not mentions:
        return "", "", ev.get("type") or ""
    m = mentions[0]
    return sent_text(doc, m.get("sent_id", 0)), \
           m.get("trigger_word", ""), \
           ev.get("type") or ""


def process(path: Path):
    pos = []
    neg = []
    if not path.exists(): return pos, neg
    with path.open() as f:
        for line in f:
            doc = json.loads(line)
            title = (doc.get("title") or "").strip()[:120]
            evs = {e["id"]: e for e in (doc.get("events") or [])}
            cr  = doc.get("causal_relations") or {}
            linked = set()
            # POSITIVE: CAUSE + PRECONDITION
            for rel in ("CAUSE", "PRECONDITION"):
                for pair in cr.get(rel, []) or []:
                    if not (isinstance(pair, (list, tuple)) and len(pair) == 2):
                        continue
                    a, b = pair
                    if a not in evs or b not in evs: continue
                    linked.add((a, b))
                    sa, ta, tya = event_info(evs[a], doc)
                    sb, tb, tyb = event_info(evs[b], doc)
                    if not sa or not sb or not ta or not tb: continue
                    if sa == sb: continue   # same sentence — boring case
                    pos.append({
                        "cause_sent":    sa[:280],
                        "effect_sent":   sb[:280],
                        "cause_trigger": ta, "effect_trigger": tb,
                        "cause_type":    tya, "effect_type":    tyb,
                        "relation":      rel,
                        "doc_title":     title,
                        "label":         "yes",
                    })
            # NEGATIVE: sample event pairs not in linked, same document.
            ids = list(evs.keys())
            if len(ids) > 2:
                attempts = 0
                taken = 0
                while taken < NEG_PER_DOC and attempts < 30:
                    attempts += 1
                    a, b = random.sample(ids, 2)
                    if (a, b) in linked or (b, a) in linked: continue
                    sa, ta, tya = event_info(evs[a], doc)
                    sb, tb, tyb = event_info(evs[b], doc)
                    if not sa or not sb or not ta or not tb: continue
                    if sa == sb: continue
                    neg.append({
                        "cause_sent":    sa[:280],
                        "effect_sent":   sb[:280],
                        "cause_trigger": ta, "effect_trigger": tb,
                        "cause_type":    tya, "effect_type":    tyb,
                        "relation":      "NONE",
                        "doc_title":     title,
                        "label":         "no",
                    })
                    taken += 1
    return pos, neg


def main():
    all_pos, all_neg = [], []
    for split in ("train.jsonl", "valid.jsonl"):
        p = SRC_DIR / split
        ps, ns = process(p)
        print(f"  {split}: +{len(ps)} positives, +{len(ns)} negatives",
              file=sys.stderr)
        all_pos.extend(ps); all_neg.extend(ns)

    # Diversify positives by event_type pair so we don't get 1000 (Attack,Attack)
    by_type_pair = defaultdict(list)
    for r in all_pos:
        by_type_pair[(r["cause_type"], r["effect_type"])].append(r)
    # Round-robin pull a few per type-pair to keep diversity
    CAP_PER_TYPE_PAIR = 6
    capped_pos = []
    for k, v in by_type_pair.items():
        random.shuffle(v)
        capped_pos.extend(v[:CAP_PER_TYPE_PAIR])

    # Similarly for negatives
    by_type_pair_neg = defaultdict(list)
    for r in all_neg:
        by_type_pair_neg[(r["cause_type"], r["effect_type"])].append(r)
    CAP_NEG = 3
    capped_neg = []
    for k, v in by_type_pair_neg.items():
        random.shuffle(v)
        capped_neg.extend(v[:CAP_NEG])

    print(f"  → after type-pair diversification: "
          f"{len(capped_pos)} positives, {len(capped_neg)} negatives",
          file=sys.stderr)

    out = capped_pos + capped_neg
    random.shuffle(out)
    with OUT.open("w", encoding="utf-8") as f:
        for r in out:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"Wrote {len(out)} patterns to {OUT}")
    print(f"  positives: {sum(1 for r in out if r['label']=='yes')}")
    print(f"  negatives: {sum(1 for r in out if r['label']=='no')}")
    print(f"  distinct event-type pairs (positives): "
          f"{len({(r['cause_type'],r['effect_type']) for r in out if r['label']=='yes'})}")


if __name__ == "__main__":
    main()

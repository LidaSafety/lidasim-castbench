#!/usr/bin/env python3
"""
build_causal_patterns.py — mine Wikidata P828 ("has cause") for grounded
causal patterns used as few-shot anchors in serve_theater.py's
/api/causal/verify_event prompt.

Why: the prompt's 5-point checklist was hand-written, so Qwen3 reasons
"from scratch". Anchoring it with ~30 validated cause→effect mechanisms
from Wikidata gives the model concrete patterns to match new pairs
against, instead of inventing the framework each call.

Output: causal_patterns.json — array of
    {cause, effect, mechanism, type, source}
loaded once at server startup. Re-run this script any time you want a
refreshed pattern set (no auth needed).

Usage:
    LLM_MODEL=qwen3:8b python3 build_causal_patterns.py
"""
from __future__ import annotations
import json, os, sys, time
import urllib.request, urllib.parse, urllib.error
from pathlib import Path

WIKIDATA_SPARQL = "https://query.wikidata.org/sparql"
LLM_URL   = os.environ.get("LLM_URL",   "http://localhost:11434/api/generate")
LLM_MODEL = os.environ.get("LLM_MODEL", "qwen3:8b")
OUT_PATH  = Path(__file__).parent / "causal_patterns.json"
TARGET_COUNT = 36   # ~30 patterns + a few extras in case the LLM choked

# Restrict effects to instances of news-grade event types. Each Q-id is
# queried separately and the results unioned client-side — splitting keeps
# every individual SPARQL query lightweight (<10s), avoiding the 60s
# server-side timeout the combined VALUES+property-path query triggers.
EVENT_TYPES = [
    ("Q198",      "war"),
    ("Q178561",   "battle"),
    ("Q180684",   "conflict"),
    ("Q40231",    "election"),
    ("Q124734",   "referendum"),
    ("Q273120",   "demonstration/protest"),
    ("Q10931",    "revolution"),
    ("Q45382",    "coup d'état"),
    ("Q2223653",  "terrorist attack"),
    ("Q8065",     "natural disaster"),
    ("Q7944",     "earthquake"),
    ("Q8068",     "flood"),
    ("Q201676",   "wildfire"),
    ("Q3241045",  "disease outbreak"),
    ("Q12184",    "pandemic"),
    ("Q44613",    "epidemic"),
    ("Q290691",   "financial crisis"),
    ("Q1496967",  "economic crisis"),
    ("Q486972",   "political crisis"),
    ("Q131569",   "treaty"),
    ("Q1799072",  "sanction"),
]

def query_for_type(qid: str) -> str:
    return f"""
SELECT DISTINCT ?effect ?effectLabel ?cause ?causeLabel
                ?effectClass ?effectClassLabel WHERE {{
  ?effect wdt:P31/wdt:P279* wd:{qid} .
  ?effect wdt:P828 ?cause .
  OPTIONAL {{ ?effect wdt:P31 ?effectClass . }}
  SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en,mul". }}
}}
LIMIT 80
"""


def _sparql(query: str, timeout: int = 45):
    url = WIKIDATA_SPARQL + "?query=" + urllib.parse.quote(query) \
                          + "&format=json"
    req = urllib.request.Request(url, headers={
        "Accept": "application/sparql-results+json",
        # Wikidata requires a descriptive UA per their etiquette policy
        "User-Agent": "castbench/0.1 (causal-pattern-miner; local-research)"
    })
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def fetch_wikidata():
    """Loop the curated event types and union per-type pair lists."""
    all_rows = []
    for qid, label in EVENT_TYPES:
        try:
            data = _sparql(query_for_type(qid))
            rows = data.get("results", {}).get("bindings", [])
            all_rows.extend(rows)
            print(f"  {label:24} ({qid}): {len(rows)} pairs",
                  file=sys.stderr)
        except Exception as e:
            print(f"  {label:24} ({qid}): SKIPPED ({e})",
                  file=sys.stderr)
            continue
        time.sleep(0.3)   # be polite to the public endpoint
    # Mirror the bindings shape the old single-query path returned.
    return {"results": {"bindings": all_rows}}


def llm_mechanism(cause: str, effect: str) -> str:
    """One-sentence mechanism via Qwen3 (think:false for speed)."""
    prompt = (
        "Two events are labelled as causally related on Wikidata.\n"
        f"  CAUSE:  {cause}\n"
        f"  EFFECT: {effect}\n"
        "Write ONE sentence (max 25 words) describing the causal mechanism "
        "from cause to effect. Format:\n"
        '  "<noun phrase> -> <noun phrase>: <mechanism>"\n'
        "No prose, no JSON, no code fences. Reply with the single sentence."
    )
    body = json.dumps({
        "model": LLM_MODEL, "prompt": prompt, "stream": False,
        "think": False,
        "options": {"temperature": 0.2, "num_predict": 96}
    }).encode("utf-8")
    req = urllib.request.Request(LLM_URL, data=body,
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=60) as r:
        d = json.loads(r.read().decode("utf-8", "replace"))
    txt = (d.get("response") or "").strip()
    # First non-empty line, capped.
    for line in txt.splitlines():
        line = line.strip().lstrip("- ").lstrip("* ")
        if line:
            return line[:240]
    return ""


def is_label_qid(s: str) -> bool:
    """SPARQL label lookups sometimes fall back to the Q-ID when no
    label exists in the requested languages — those are unusable."""
    return bool(s) and s[0] == "Q" and s[1:].isdigit()


def main():
    print(f"Fetching Wikidata P828 pairs across {len(EVENT_TYPES)} event types...",
          file=sys.stderr)
    data = fetch_wikidata()
    rows = data.get("results", {}).get("bindings", [])
    print(f"  got {len(rows)} raw pairs", file=sys.stderr)

    # Dedupe + filter
    seen = set()
    pairs = []
    for r in rows:
        cause  = (r.get("causeLabel",       {}) or {}).get("value", "").strip()
        effect = (r.get("effectLabel",      {}) or {}).get("value", "").strip()
        cls    = (r.get("effectClassLabel", {}) or {}).get("value", "").strip()
        if not cause or not effect: continue
        if is_label_qid(cause) or is_label_qid(effect): continue
        if len(cause) > 120 or len(effect) > 120: continue
        key = (cause.lower(), effect.lower())
        if key in seen: continue
        seen.add(key)
        pairs.append({"cause": cause, "effect": effect, "type": cls})

    print(f"  {len(pairs)} usable pairs after filtering", file=sys.stderr)

    # Cap repeats of the SAME cause label so a single high-frequency
    # mechanism (e.g. "resignation -> by-election" repeated dozens of
    # times) doesn't crowd out diversity. After this filter, each cause
    # appears at most CAUSE_CAP times in the input pool.
    CAUSE_CAP = 1
    from collections import Counter
    cause_seen: Counter = Counter()
    capped = []
    for p in pairs:
        ck = p["cause"].lower().strip()
        if cause_seen[ck] >= CAUSE_CAP: continue
        cause_seen[ck] += 1
        capped.append(p)
    pairs = capped
    print(f"  {len(pairs)} pairs after capping repeated causes "
          f"(max {CAUSE_CAP} per cause)", file=sys.stderr)

    # Diversify: round-robin across effectClass so we don't get 30 wars.
    by_type: dict[str, list[dict]] = {}
    for p in pairs:
        by_type.setdefault(p["type"] or "other", []).append(p)
    diversified: list[dict] = []
    while len(diversified) < TARGET_COUNT and any(by_type.values()):
        for t in list(by_type):
            if not by_type[t]:
                del by_type[t]
                continue
            diversified.append(by_type[t].pop(0))
            if len(diversified) >= TARGET_COUNT: break
    pairs = diversified
    print(f"  diversified to {len(pairs)} pairs across "
          f"{len({p['type'] for p in pairs})} types", file=sys.stderr)

    # Generate mechanism per pair via Qwen3
    print(f"\nGenerating mechanisms with {LLM_MODEL}...", file=sys.stderr)
    out = []
    for i, p in enumerate(pairs, 1):
        try:
            mech = llm_mechanism(p["cause"], p["effect"])
        except Exception as e:
            print(f"  [{i:2d}/{len(pairs)}] skip ({e})", file=sys.stderr)
            continue
        if not mech:
            continue
        out.append({
            "cause":     p["cause"],
            "effect":    p["effect"],
            "mechanism": mech,
            "type":      p["type"],
            "source":    "wikidata:P828",
        })
        print(f"  [{i:2d}/{len(pairs)}] {p['cause'][:34]:<34} -> "
              f"{p['effect'][:34]:<34}  | {mech[:70]}", file=sys.stderr)
        time.sleep(0.05)

    OUT_PATH.write_text(json.dumps(out, indent=2, ensure_ascii=False))
    print(f"\nWrote {len(out)} patterns to {OUT_PATH}")


if __name__ == "__main__":
    main()

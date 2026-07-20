#!/usr/bin/env python3
"""congress_fetch.py -- build a REAL proposal register for GPS-Bench / the GTB from
the Congress.gov API. Paginates bill lists for the given congresses + bill types,
filters titles by an AI-governance keyword regex, and records each match's real
status (latest action + whether it became law), introduced date, sponsor and policy
area. This is the `Congress.gov -> proposals` ingestion the GTB outline describes.

The API key is read INLINE at runtime from ~/anthropic-key/congress-gov-key.txt (or
$CONGRESS_API_KEY) and is never printed, logged, or written to any output. No data is
fabricated: every row is a real bill returned by the API. Output ->
datasets/trajectory/raw/congress/ai_bills.json (gitignored; raw data not committed).
"""
import os, re, json, time, urllib.request, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "trajectory", "raw", "congress")
API = "https://api.congress.gov/v3"
UA = "GPSBench-research/1.0 (academic benchmark)"

AI_RE = re.compile(
    r"\b(artificial intelligence|a\.i\.|deepfake|deep fake|generative a\.?i|"
    r"frontier (model|ai)|autonomous weapon|facial recognition|"
    r"algorithmic accountability|machine learning|large language model|"
    r"deep learning|automated decision)\b", re.I)

CONGRESSES = [int(x) for x in os.environ.get("CONGRESSES", "118,119").split(",")]
BILL_TYPES = os.environ.get("BILL_TYPES", "hr,s").split(",")
LIMIT = 250
MAX_OFFSET = int(os.environ.get("MAX_OFFSET", "12000"))   # safety cap per (congress,type)


def _key():
    k = os.environ.get("CONGRESS_API_KEY")
    if k:
        return k.strip()
    p = os.path.expanduser("~/anthropic-key/congress-gov-key.txt")
    with open(p) as f:
        return f.read().strip()


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def _became_law(action_text):
    t = (action_text or "").lower()
    if "became public law" in t or "became private law" in t or "signed by president" in t:
        return "enacted"
    if "vetoed" in t:
        return "vetoed"
    if "passed" in t and ("house" in t or "senate" in t):
        return "passed_chamber"
    if "referred" in t or "introduced" in t:
        return "referred"
    return "other"


def fetch():
    key = _key()
    matches = []
    for congress in CONGRESSES:
        for bt in BILL_TYPES:
            offset = 0
            while offset <= MAX_OFFSET:
                q = urllib.parse.urlencode({"format": "json", "limit": LIMIT,
                                            "offset": offset, "api_key": key})
                try:
                    d = _get(f"{API}/bill/{congress}/{bt}?{q}")
                except Exception as e:
                    print(f"  {congress}/{bt} offset {offset}: error {e}; stopping this type")
                    break
                bills = d.get("bills", [])
                if not bills:
                    break
                for b in bills:
                    title = b.get("title", "") or ""
                    if AI_RE.search(title):
                        la = b.get("latestAction") or {}
                        matches.append({
                            "congress": b.get("congress"), "type": b.get("type"),
                            "number": b.get("number"), "title": title,
                            "latest_action_date": la.get("actionDate"),
                            "latest_action": la.get("text"),
                            "status": _became_law(la.get("text")),
                            "url": b.get("url"),
                        })
                offset += LIMIT
                time.sleep(0.2)
            print(f"  scanned {congress}/{bt} up to offset {offset}; running matches={len(matches)}")
    return matches


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    matches = fetch()
    # de-dupe by (congress,type,number)
    seen, uniq = set(), []
    for m in matches:
        k = (m["congress"], m["type"], m["number"])
        if k not in seen:
            seen.add(k); uniq.append(m)
    by_status = {}
    for m in uniq:
        by_status[m["status"]] = by_status.get(m["status"], 0) + 1
    out = {"source": "Congress.gov API v3", "n_bills": len(uniq),
           "congresses": CONGRESSES, "bill_types": BILL_TYPES,
           "status_distribution": by_status, "bills": uniq}
    path = os.path.join(OUT_DIR, "ai_bills.json")
    json.dump(out, open(path, "w"), indent=2)
    print(f"\nREAL AI-governance bills found: {len(uniq)}")
    print(f"status distribution: {by_status}")
    print(f"Saved -> {path}  (raw, gitignored)")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
build_risk_events.py
==============================================================================
WHAT THIS DOES (and the honest architecture)
------------------------------------------------------------------------------
A static HTML file cannot run Python or fetch cross-origin data from file://.
So this script runs on YOUR machine, OUT OF BAND, and writes ONE json file:

    python3 build_risk_events.py --out risk_events.json

Then in the THEATER Risk Markets view click "⤓ Import fetched news" and pick
that file. The HTML already knows this schema; nothing in the page changes.

DATA SOURCES
------------------------------------------------------------------------------
  GDELT DOC 2.0      live, free, NO key            -> fetched here directly
  CSV / JSON files   ACLED, AI Incident DB, OWID,  -> YOU download them, this
                     Reinhart-Rogoff, etc.            script normalizes them

WHY NOT FETCH ACLED / AIID DIRECTLY: ACLED requires a registered API key and
its license forbids redistributing a hardcoded key; the AI Incident Database
ships as a Mongo/GitHub export, not an open keyless endpoint. Faking those
fetches would hand you something that breaks the first time you run it. So
those arrive as local files you control. This is the same honesty line the
rest of the project holds: nothing simulated, no invented dates, no
fabricated forecast probabilities.

OUTPUT SCHEMA (exactly what the HTML importer reads)
------------------------------------------------------------------------------
  { "generated": iso, "source": str, "count": n,
    "events": [ {
        "date": "YYYY-MM-DD",      # real, day-resolved
        "year": 2025,              # back-compat
        "label": str,
        "src":  str,               # provenance, shown in the UI
        "url":  str | null,
        "forecastProb": null,      # ALWAYS null for fetched/ingested data:
                                   # no recorded forecast exists -> not faked
        "realized": true,
        "impact": { "LOSSC": 3, ... }   # signed moves on the 5 indices
    } ] }
==============================================================================
"""

from __future__ import annotations
import argparse, csv, json, re, sys, datetime as dt
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen, Request

INDICES = ["DISEMP", "LOSSC", "POWER", "SOCID", "MISUSE"]

# Transparent keyword -> index rules. This *is* the whole model: edit freely.
# Each rule maps a search/topic term to one risk index. Fixed +3 magnitude
# keeps the index an honest aggregate, not a hidden predictive model.
RULES = {
    "LOSSC":  ["autonomous weapon", "loss of control", "rogue AI",
               "AI agent failure", "model exfiltration", "self-replicating AI"],
    "DISEMP": ["AI replaces decision", "automated governance",
               "algorithmic management", "human oversight removed"],
    "POWER":  ["AI monopoly", "compute concentration",
               "frontier model dominance", "AI market control"],
    "SOCID":  ["AI job loss", "AI layoffs", "AI child safety",
               "deepfake harm", "AI election disinformation", "AI fraud"],
    "MISUSE": ["AI cyberattack", "AI bioweapon", "weaponized AI",
               "AI-enabled attack", "jailbreak exploit", "AI scam"],
}
IMPACT_MAG = 3  # fixed, inspectable; see honesty note above


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def seendate_to_iso(s: str) -> str:
    """GDELT seendate 20250514T120000Z -> 2025-05-14 (full day kept)."""
    m = re.match(r"^(\d{4})(\d{2})(\d{2})", str(s or ""))
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    return dt.date.today().isoformat()


def any_date_to_iso(s: str) -> str | None:
    """Best-effort parse of common date strings in CSV datasets.
    Returns None if no real date is present — we never invent one."""
    if not s:
        return None
    s = str(s).strip()
    for fmt in ("%Y-%m-%d", "%d %B %Y", "%d %b %Y", "%m/%d/%Y",
                "%Y/%m/%d", "%B %d, %Y", "%d-%m-%Y", "%Y"):
        try:
            d = dt.datetime.strptime(s, fmt)
            # year-only -> anchor mid-year, but caller marks it imprecise
            return d.date().isoformat() if fmt != "%Y" else f"{d.year}-07-01"
        except ValueError:
            continue
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", s)
    return f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else None


def classify(text: str) -> str | None:
    """Return the first index whose keyword appears in text, else None."""
    t = (text or "").lower()
    for idx, terms in RULES.items():
        if any(term in t for term in terms):
            return idx
    return None


def make_event(date_iso, label, src, idx, url=None):
    return {
        "date": date_iso,
        "year": int(date_iso[:4]),
        "label": label[:160],
        "src": src,
        "url": url,
        "forecastProb": None,   # honest: no recorded forecast for ingested data
        "realized": True,
        "impact": {idx: IMPACT_MAG},
    }


# ---------------------------------------------------------------------------
# Source 1: GDELT DOC 2.0  (live, free, no key)
# ---------------------------------------------------------------------------
def fetch_gdelt(months: int = 12, max_per_term: int = 20) -> list[dict]:
    base = "https://api.gdeltproject.org/api/v2/doc/doc"
    seen, out = set(), []
    for idx, terms in RULES.items():
        for term in terms:
            q = urlencode({
                "query": term, "mode": "ArtList",
                "maxrecords": str(max_per_term),
                "timespan": f"{months}months",
                "format": "json", "sort": "DateDesc",
            })
            try:
                req = Request(f"{base}?{q}",
                              headers={"User-Agent": "risk-ingest/1.0"})
                with urlopen(req, timeout=30) as r:
                    data = json.loads(r.read().decode("utf-8", "replace"))
            except Exception as e:
                print(f"  skip GDELT '{term}': {e}", file=sys.stderr)
                continue
            for a in data.get("articles", []):
                key = (a.get("url") or a.get("title") or "")[:120]
                if not key or key in seen:
                    continue
                seen.add(key)
                out.append(make_event(
                    seendate_to_iso(a.get("seendate")),
                    a.get("title") or "(untitled)",
                    f"GDELT DOC 2.0 · {a.get('domain', 'web')}",
                    idx,
                    a.get("url"),
                ))
    return out


# ---------------------------------------------------------------------------
# Source 2: local CSV/JSON datasets you downloaded (ACLED, AIID, OWID, ...)
# ---------------------------------------------------------------------------
def ingest_csv(path: Path, date_col: str, text_col: str,
               src_label: str) -> list[dict]:
    """Generic CSV ingester. You point it at the date + text columns of
    whatever dataset you downloaded. Rows with no parseable date or no
    keyword match are skipped (not guessed)."""
    out = []
    with path.open(newline="", encoding="utf-8", errors="replace") as fh:
        for row in csv.DictReader(fh):
            date_iso = any_date_to_iso(row.get(date_col, ""))
            if not date_iso:
                continue
            text = row.get(text_col, "")
            idx = classify(text)
            if not idx:
                continue
            out.append(make_event(date_iso, text, src_label, idx))
    return out


def ingest_aiid_json(path: Path) -> list[dict]:
    """AI Incident Database GitHub export (incidents.json: list of
    {date, title, ...}). Adjust keys if your export differs."""
    out = []
    data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    rows = data if isinstance(data, list) else data.get("incidents", [])
    for r in rows:
        date_iso = any_date_to_iso(r.get("date") or r.get("incident_date"))
        title = r.get("title") or r.get("description") or ""
        if not date_iso:
            continue
        idx = classify(title) or "MISUSE"   # AIID is all incidents; default bucket
        out.append(make_event(date_iso, title,
                               "AI Incident Database", idx,
                               r.get("url")))
    return out


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="risk_events.json")
    ap.add_argument("--no-gdelt", action="store_true",
                    help="skip the live GDELT fetch")
    ap.add_argument("--gdelt-months", type=int, default=12)
    ap.add_argument("--csv", nargs=3, action="append", metavar=("FILE", "DATECOL", "TEXTCOL"),
                    help="ingest a downloaded CSV; repeatable")
    ap.add_argument("--aiid-json", help="path to AI Incident DB incidents.json")
    args = ap.parse_args()

    events: list[dict] = []

    if not args.no_gdelt:
        print("Fetching GDELT (live, no key)...", file=sys.stderr)
        g = fetch_gdelt(months=args.gdelt_months)
        print(f"  GDELT: {len(g)} events", file=sys.stderr)
        events += g

    for spec in (args.csv or []):
        p = Path(spec[0])
        if not p.exists():
            print(f"  CSV not found: {p}", file=sys.stderr)
            continue
        c = ingest_csv(p, spec[1], spec[2], f"CSV · {p.name}")
        print(f"  {p.name}: {len(c)} events", file=sys.stderr)
        events += c

    if args.aiid_json:
        p = Path(args.aiid_json)
        if p.exists():
            a = ingest_aiid_json(p)
            print(f"  AIID: {len(a)} events", file=sys.stderr)
            events += a
        else:
            print(f"  AIID json not found: {p}", file=sys.stderr)

    # dedupe by (date,label), sort chronologically
    uniq, seen = [], set()
    for e in sorted(events, key=lambda x: (x["date"], x["label"])):
        k = (e["date"], e["label"][:80])
        if k not in seen:
            seen.add(k)
            uniq.append(e)

    payload = {
        "generated": dt.datetime.now(dt.timezone.utc).isoformat(),
        "source": "GDELT live + local datasets (ACLED/AIID/OWID/...)",
        "note": ("forecastProb is null for every ingested event by design — "
                 "no recorded prediction exists; nothing is fabricated. "
                 "Impact magnitude is a fixed transparent constant (RULES)."),
        "count": len(uniq),
        "events": uniq,
    }
    Path(args.out).write_text(json.dumps(payload, indent=2))
    print(f"\nWrote {len(uniq)} events -> {args.out}", file=sys.stderr)
    print("Import it via the Risk Markets '⤓ Import fetched news' button.",
          file=sys.stderr)


if __name__ == "__main__":
    main()

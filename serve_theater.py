#!/usr/bin/env python3
"""
serve_theater.py  —  run THEATER with a live data backend
==============================================================================
WHY THIS EXISTS
------------------------------------------------------------------------------
Opened as a plain file, THEATER-2.5d.html cannot fetch live data (browsers
block cross-origin requests from file://, no server to call). Running it
THROUGH this small server removes that limit: the page calls /api/events,
this Python process fetches GDELT live + reads any local datasets you point
it at, and returns JSON the Risk Markets view ingests automatically.

It does NOT modify or rewrite the game. It serves the existing HTML as-is
and adds exactly one JSON endpoint next to it.

RUN
------------------------------------------------------------------------------
    pip install flask
    python3 serve_theater.py
    # then open the URL it prints (default http://127.0.0.1:8000/)

    # with local datasets too:
    python3 serve_theater.py --csv acled.csv event_date notes \
                             --aiid-json incidents.json

ENDPOINTS
------------------------------------------------------------------------------
    GET  /                 -> serves THEATER-2.5d.html
    GET  /api/events        -> { ...same schema the import button accepts... }
                               live GDELT + configured local datasets
    GET  /api/health        -> {"ok": true}

HONESTY (unchanged from the rest of the project)
------------------------------------------------------------------------------
  * GDELT is fetched live (free, no key). ACLED / AI Incident DB are NOT
    keyless; they are read from local files YOU provide, never faked.
  * Every returned event has forecastProb = null. No recorded forecast
    exists for scraped news; the code never invents one.
  * Impact magnitude is a fixed, transparent constant. The index is an
    honest aggregate, not a hidden predictive model.
==============================================================================
"""
from __future__ import annotations
import argparse, sys, datetime as dt
from pathlib import Path

try:
    from flask import Flask, jsonify, send_file, request
except ImportError:
    sys.exit("Flask not installed. Run:  pip install flask")

# Reuse the already-validated loader logic instead of duplicating it.
import importlib.util

HERE = Path(__file__).parent
LOADER = HERE / "build_risk_events.py"
HTML   = HERE / "THEATER-2.5d.html"

if not LOADER.exists():
    sys.exit(f"Missing {LOADER.name}; keep it next to this server file.")
if not HTML.exists():
    sys.exit(f"Missing {HTML.name}; keep it next to this server file.")

spec = importlib.util.spec_from_file_location("loader", LOADER)
loader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(loader)

app = Flask(__name__)

# datasets configured at startup (parsed from argv below)
CSV_SPECS: list[tuple[str, str, str]] = []
AIID_JSON: str | None = None
GDELT_MONTHS = 12
GDELT_ENABLED = True


@app.get("/")
def index():
    # serve the existing game file unchanged
    return send_file(HTML, mimetype="text/html")


@app.get("/api/health")
def health():
    return jsonify(ok=True, time=dt.datetime.now(dt.timezone.utc).isoformat())


@app.get("/api/events")
def api_events():
    """Live build: GDELT (unless ?nogdelt=1) + configured local datasets.
    Returns exactly the schema THEATER's importer already understands."""
    events: list[dict] = []

    want_gdelt = GDELT_ENABLED and request.args.get("nogdelt") != "1"
    if want_gdelt:
        try:
            events += loader.fetch_gdelt(months=GDELT_MONTHS)
        except Exception as e:                       # never 500 the page
            app.logger.warning("GDELT fetch failed: %s", e)

    for path, dcol, tcol in CSV_SPECS:
        p = Path(path)
        if p.exists():
            try:
                events += loader.ingest_csv(p, dcol, tcol, f"CSV · {p.name}")
            except Exception as e:
                app.logger.warning("CSV %s failed: %s", p.name, e)

    if AIID_JSON and Path(AIID_JSON).exists():
        try:
            events += loader.ingest_aiid_json(Path(AIID_JSON))
        except Exception as e:
            app.logger.warning("AIID ingest failed: %s", e)

    # dedupe + chronological, same as the file builder
    uniq, seen = [], set()
    for e in sorted(events, key=lambda x: (x["date"], x["label"])):
        k = (e["date"], e["label"][:80])
        if k not in seen:
            seen.add(k)
            uniq.append(e)

    return jsonify({
        "generated": dt.datetime.now(dt.timezone.utc).isoformat(),
        "source": "live GDELT + local datasets via serve_theater.py",
        "note": ("forecastProb null for all ingested events by design — "
                 "no recorded prediction exists; nothing fabricated."),
        "count": len(uniq),
        "events": uniq,
    })


def main():
    global CSV_SPECS, AIID_JSON, GDELT_MONTHS, GDELT_ENABLED
    ap = argparse.ArgumentParser(description=__doc__,
            formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--no-gdelt", action="store_true",
                    help="disable the live GDELT fetch")
    ap.add_argument("--gdelt-months", type=int, default=12)
    ap.add_argument("--csv", nargs=3, action="append",
                    metavar=("FILE", "DATECOL", "TEXTCOL"),
                    help="serve a downloaded CSV dataset; repeatable")
    ap.add_argument("--aiid-json", help="path to AI Incident DB incidents.json")
    a = ap.parse_args()

    CSV_SPECS = [tuple(s) for s in (a.csv or [])]
    AIID_JSON = a.aiid_json
    GDELT_MONTHS = a.gdelt_months
    GDELT_ENABLED = not a.no_gdelt

    print(f"\nTHEATER live server")
    print(f"  open:        http://{a.host}:{a.port}/")
    print(f"  events API:  http://{a.host}:{a.port}/api/events")
    print(f"  GDELT live:  {'on' if GDELT_ENABLED else 'OFF'}"
          f"  | CSVs: {len(CSV_SPECS)}  | AIID: {bool(AIID_JSON)}\n")
    app.run(host=a.host, port=a.port, debug=False)


if __name__ == "__main__":
    main()

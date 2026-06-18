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
import argparse, json, os, re, sqlite3, sys, time, threading, datetime as dt
import urllib.request, urllib.error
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
DB_PATH = HERE / "events.db"

if not LOADER.exists():
    sys.exit(f"Missing {LOADER.name}; keep it next to this server file.")
if not HTML.exists():
    sys.exit(f"Missing {HTML.name}; keep it next to this server file.")

spec = importlib.util.spec_from_file_location("loader", LOADER)
loader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(loader)

app = Flask(__name__)

# ---------------------------------------------------------------------------
# SQLite event store — every fetched item is upserted here so the corpus
# grows across runs. /api/events reads from this table, not from the
# fetchers directly; fetchers only ADD new rows. Dedupe key is the natural
# (date, label, src) triple — same as the in-memory dedupe used previously.
# ---------------------------------------------------------------------------
_db_lock = threading.Lock()

def _db():
    """Return a per-thread connection. SQLite handles WAL-mode concurrency
    fine for our write load; the lock serializes our explicit transactions
    so dedupe inserts don't race."""
    conn = sqlite3.connect(DB_PATH, isolation_level=None, timeout=30.0)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.row_factory = sqlite3.Row
    return conn


def _db_init():
    with _db_lock, _db() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            at   TEXT,
            label TEXT NOT NULL,
            src  TEXT NOT NULL,
            url  TEXT,
            category TEXT,
            impact_json TEXT NOT NULL,
            context INTEGER NOT NULL,
            forecast_prob REAL,
            realized INTEGER DEFAULT 1,
            inserted_at TEXT DEFAULT (datetime('now')),
            UNIQUE(date, src, label)
        );
        CREATE INDEX IF NOT EXISTS events_date_idx ON events(date);
        CREATE INDEX IF NOT EXISTS events_at_idx   ON events(at);
        CREATE INDEX IF NOT EXISTS events_src_idx  ON events(src);

        -- Heuristic causal-link table. Populated by /api/causal/rebuild from
        -- the CAUSAL_RULES table in build_risk_events.py. NOT validated
        -- causation; not imported from any external causal dataset.
        CREATE TABLE IF NOT EXISTS causal_links (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cause_id  INTEGER NOT NULL,
            effect_id INTEGER NOT NULL,
            rule TEXT NOT NULL,
            lag_days INTEGER NOT NULL,
            note TEXT,
            inserted_at TEXT DEFAULT (datetime('now')),
            UNIQUE(cause_id, effect_id, rule),
            FOREIGN KEY (cause_id)  REFERENCES events(id) ON DELETE CASCADE,
            FOREIGN KEY (effect_id) REFERENCES events(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS causal_cause_idx  ON causal_links(cause_id);
        CREATE INDEX IF NOT EXISTS causal_effect_idx ON causal_links(effect_id);

        -- Per-event indicator flag (FRI XPT style). NULL if the event isn't
        -- a leading indicator; otherwise a short label describing why.
        -- We store it inline on `events` so per-event reads stay one row.
        -- (Use ALTER TABLE only if column is missing — see python below.)

        -- Brier-score log for Good-Judgment-style rule evaluation.
        -- Populated later when ground-truth follow-up events are observable.
        CREATE TABLE IF NOT EXISTS brier_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            rule TEXT NOT NULL,
            event_id INTEGER NOT NULL,
            prediction REAL NOT NULL,    -- forecasted prob in [0,1]
            observed   INTEGER,          -- 1 = ground-truth hit, 0 = miss
            horizon_days INTEGER NOT NULL,
            brier REAL,                  -- (prediction - observed)^2
            computed_at TEXT DEFAULT (datetime('now')),
            UNIQUE(rule, event_id, horizon_days)
        );

        -- LLM verification cache for causal-link pairs. verified=1 means the
        -- LLM agrees the pair is a plausible causal link, 0 = rejects.
        -- reason holds the LLM's one-line justification. confidence is
        -- a 0-1 number if the LLM gave one.
        CREATE TABLE IF NOT EXISTS llm_verifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cause_id  INTEGER NOT NULL,
            effect_id INTEGER NOT NULL,
            rule TEXT,
            verified INTEGER NOT NULL,
            confidence REAL,
            reason TEXT,
            model TEXT,
            computed_at TEXT DEFAULT (datetime('now')),
            UNIQUE(cause_id, effect_id, model)
        );
        CREATE INDEX IF NOT EXISTS llm_verif_effect_idx
            ON llm_verifications(effect_id);

        -- Dense embedding per event for semantic causal retrieval. One row
        -- per (event_id, model); we keep only the latest model so re-runs
        -- after switching backends overwrite. `vec` is a packed float32
        -- array (numpy.tobytes / struct.pack — identical byte layout).
        CREATE TABLE IF NOT EXISTS event_embeddings (
            event_id INTEGER PRIMARY KEY,
            model TEXT NOT NULL,
            dim INTEGER NOT NULL,
            vec BLOB NOT NULL,
            computed_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY (event_id) REFERENCES events(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS event_emb_model_idx
            ON event_embeddings(model);

        -- Topic clusters discovered by K-means over event_embeddings. Each
        -- cluster has a centroid (packed float32) and an LLM-or-token-derived
        -- name. event_clusters is a many-to-many table so one event can
        -- belong to up to top-N nearest clusters above a similarity
        -- threshold (fuzzy / soft clustering).
        CREATE TABLE IF NOT EXISTS clusters (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT,
            embed_model TEXT,
            dim INTEGER NOT NULL,
            centroid BLOB NOT NULL,
            size INTEGER DEFAULT 0,
            created_at TEXT DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS event_clusters (
            event_id INTEGER NOT NULL,
            cluster_id INTEGER NOT NULL,
            confidence REAL NOT NULL,
            rank INTEGER NOT NULL,
            PRIMARY KEY (event_id, cluster_id),
            FOREIGN KEY (event_id) REFERENCES events(id) ON DELETE CASCADE,
            FOREIGN KEY (cluster_id) REFERENCES clusters(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS event_cluster_eid
            ON event_clusters(event_id);
        CREATE INDEX IF NOT EXISTS event_cluster_cid
            ON event_clusters(cluster_id);

        -- Reasoning traces from Qwen3 (or any think-mode LLM) for each
        -- batched verify_event call. One row per (effect_id, model) — the
        -- per-pair verdicts in llm_verifications all share this same trace.
        CREATE TABLE IF NOT EXISTS llm_thinking_traces (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            effect_id INTEGER NOT NULL,
            model TEXT NOT NULL,
            thinking TEXT NOT NULL,
            pair_count INTEGER,
            computed_at TEXT DEFAULT (datetime('now')),
            UNIQUE(effect_id, model),
            FOREIGN KEY (effect_id) REFERENCES events(id) ON DELETE CASCADE
        );

        -- War / escalation-risk assessment per curated actor-agent (roster in
        -- actors.json). One row per (actor_id, model); `assessment_json` holds
        -- the reasoning agent's structured verdict (war_risk, stance, factors,
        -- risk axes). Cached so re-opening the War Room panel is free.
        CREATE TABLE IF NOT EXISTS actor_assessments (
            actor_id TEXT NOT NULL,
            model TEXT NOT NULL,
            war_risk REAL,
            n_events INTEGER,
            assessment_json TEXT NOT NULL,
            computed_at TEXT DEFAULT (datetime('now')),
            PRIMARY KEY (actor_id, model)
        );
        """)
        # Add indicator column if it doesn't exist (sqlite has no IF NOT
        # EXISTS for columns; safer to feature-detect).
        cols = [r[1] for r in conn.execute("PRAGMA table_info(events)")]
        if "indicator" not in cols:
            conn.execute("ALTER TABLE events ADD COLUMN indicator TEXT")
        if "reasoning_json" not in cols:
            conn.execute("ALTER TABLE events ADD COLUMN reasoning_json TEXT")
        # leverage_risk added after the actor_assessments table shipped.
        acols = [r[1] for r in conn.execute("PRAGMA table_info(actor_assessments)")]
        if acols and "leverage_risk" not in acols:
            conn.execute("ALTER TABLE actor_assessments ADD COLUMN leverage_risk REAL")


def _db_upsert(events: list[dict]) -> int:
    """Insert-or-ignore each event. Returns count of newly-inserted rows."""
    if not events:
        return 0
    rows = [
        (
            e.get("date"),
            e.get("at"),
            (e.get("label") or "")[:300],
            e.get("src") or "unknown",
            e.get("url"),
            e.get("category"),
            json.dumps(e.get("impact") or {}, separators=(",", ":")),
            1 if e.get("context") else 0,
            e.get("forecastProb"),
            1 if e.get("realized", True) else 0,
            loader.indicator_tag(e.get("label") or ""),
            json.dumps(e.get("reasoning") or [], separators=(",", ":")),
        )
        for e in events
        if e.get("date")
    ]
    with _db_lock, _db() as conn:
        before = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
        conn.executemany(
            """INSERT OR IGNORE INTO events
               (date, at, label, src, url, category, impact_json,
                context, forecast_prob, realized, indicator, reasoning_json)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""", rows)
        after = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
    # Newly-inserted events don't have embeddings yet — kick the background
    # embed worker so retrieval keeps up without blocking the write path.
    try:
        if after > before:
            _embed_kick_async()
    except NameError:
        pass  # _embed_kick_async not defined at first-load _db_init
    return after - before


def _db_query_all(since: str | None = None,
                   with_reasoning: bool = False,
                   with_links: bool = False) -> list[dict]:
    """Return persisted events. If `since` is an ISO date, only events on
    or after that date are returned — keeps the response small enough for
    the browser to parse and ingest synchronously (default is recent 2 yrs).

    Future-dated rows (some sources, notably GDELT, sometimes assign a
    seendate that falls on tomorrow due to timezone rounding) are always
    excluded — the chart only goes up to today."""
    today_iso = dt.date.today().isoformat()
    with _db_lock, _db() as conn:
        if since:
            cur = conn.execute(
                """SELECT id, date, at, label, src, url, category,
                          impact_json, context, forecast_prob, realized,
                          indicator, reasoning_json
                   FROM events WHERE date >= ? AND date <= ?
                   ORDER BY date ASC, at ASC, label ASC""", (since, today_iso))
        else:
            cur = conn.execute(
                """SELECT id, date, at, label, src, url, category,
                          impact_json, context, forecast_prob, realized,
                          indicator, reasoning_json
                   FROM events WHERE date <= ?
                   ORDER BY date ASC, at ASC, label ASC""", (today_iso,))
        events = []
        id_to_idx = {}
        for r in cur:
            id_to_idx[r["id"]] = len(events)
            events.append({
                "id":   r["id"],
                "date": r["date"],
                "year": int(r["date"][:4]) if r["date"] else None,
                "at":   r["at"],
                "label": r["label"],
                "src":  r["src"],
                "url":  r["url"],
                "category": r["category"],
                "impact": json.loads(r["impact_json"] or "{}"),
                "context": bool(r["context"]),
                "forecastProb": r["forecast_prob"],
                "realized": bool(r["realized"]),
                "indicator": r["indicator"],
                "reasoning": (json.loads(r["reasoning_json"] or "[]")
                              if with_reasoning else []),
                "causes":   [],   # filled in below
                "caused":   [],
            })
        # Attach causal links only when explicitly requested — they're
        # large and only needed for the per-event detail panel.
        if not with_links:
            return events
        for r in conn.execute(
                "SELECT cause_id, effect_id, rule, lag_days, note "
                "FROM causal_links"):
            ci = id_to_idx.get(r["cause_id"])
            ei = id_to_idx.get(r["effect_id"])
            if ci is None or ei is None:
                continue
            link_to_effect = {
                "id": r["effect_id"], "rule": r["rule"],
                "lagDays": r["lag_days"], "note": r["note"],
                "date": events[ei]["date"],
                "label": events[ei]["label"][:120],
            }
            link_from_cause = {
                "id": r["cause_id"], "rule": r["rule"],
                "lagDays": r["lag_days"], "note": r["note"],
                "date": events[ci]["date"],
                "label": events[ci]["label"][:120],
            }
            events[ci]["caused"].append(link_to_effect)
            events[ei]["causes"].append(link_from_cause)
        return events


def _db_stats() -> dict:
    with _db_lock, _db() as conn:
        total = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
        idx = conn.execute(
            "SELECT COUNT(*) FROM events WHERE impact_json != '{}'"
        ).fetchone()[0]
        by_src = {r["src"]: r["c"] for r in conn.execute(
            "SELECT src, COUNT(*) c FROM events GROUP BY src ORDER BY c DESC"
        )}
        date_range = conn.execute(
            "SELECT MIN(date), MAX(date) FROM events"
        ).fetchone()
    return {
        "total": total,
        "indexed": idx,
        "context": total - idx,
        "bySource": by_src,
        "dateRange": [date_range[0], date_range[1]],
        "dbPath": str(DB_PATH),
    }


_db_init()

# datasets configured at startup (parsed from argv below)
CSV_SPECS: list[tuple[str, str, str]] = []
AIID_JSON: str | None = None
GDELT_MONTHS = 12
GDELT_BROAD_MONTHS = 1
WIKI_DAYS = 1825        # 5 years of structured daily world events
GDELT_ENABLED = True
GDELT_BROAD_ENABLED = True
WIKIPEDIA_ENABLED = True
RSS_ENABLED = True
AIID_GITHUB_ENABLED = False    # AIID locked their public endpoints in 2025;
                                # opt-in via --aiid-github if you have access
METACULUS_ENABLED   = False    # Metaculus API now requires auth — opt-in
                                # via --metaculus when you've added a token

# Live sources are slow (GDELT rate-limits, Wikipedia is 30 sequential
# day-feeds). Cache the assembled payload for ~50 minutes so the page's
# hourly auto-refresh always pulls a fresh build while in-session UI clicks
# don't restart the crawl. ?fresh=1 forces a refresh.
_CACHE_TTL_S = 3000
_cache_lock = threading.Lock()
_cache: dict = {"key": None, "payload": None, "ts": 0.0}


@app.get("/")
def index():
    # Serve the game HTML with no-cache headers so iterative edits to the
    # file always reach the browser on reload. Otherwise the browser may
    # hold a stale copy and show the previous build's chart.
    resp = send_file(HTML, mimetype="text/html")
    resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    resp.headers["Pragma"] = "no-cache"
    resp.headers["Expires"] = "0"
    return resp


@app.after_request
def _no_cache_api(resp):
    # Same for /api/* — clients should always see fresh data.
    if request.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-store"
    return resp


@app.get("/api/health")
def health():
    return jsonify(ok=True, time=dt.datetime.now(dt.timezone.utc).isoformat())


# ---------------------------------------------------------------------------
# Actor-agents API + War Room panel
# ---------------------------------------------------------------------------
@app.get("/actors")
def war_room():
    """Serve the War Room actor-agent panel."""
    p = HERE / "war_room.html"
    if not p.exists():
        return "war_room.html not found", 404
    resp = send_file(p, mimetype="text/html")
    resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return resp


# ---------------------------------------------------------------------------
# Visualization gallery — serves the generated governance-failure figures
# ---------------------------------------------------------------------------
_VIZ = [
    {"file": "cooperation_under_threat.png",
     "title": "Cooperation under a shared existential threat",
     "desc": "Explicit agent reward U_i = rho*r - policy*r - theta*phi*pivotality*r. "
             "A credible AGI/superAI threat (theta) makes cooperation rational and "
             "prevents catastrophe ONLY at full coverage (0.19->0.02); below it "
             "pivotality is 0, so the threat changes nothing and willing, frightened "
             "agents still race. See COOPERATION_MODEL.md.",
     "gen": "draw_cooperation.py"},
    {"file": "event_responses.png",
     "title": "What each actor-agent could do about each event",
     "desc": "For every AI-development event, the concrete action each actor-agent "
             "could take (within its lever) and the shortfall that leaves the gap "
             "open. Labs bind only their own models, regulators lag a cycle, "
             "chipmakers are routed around, hubs delist what's already downloaded. "
             "See DEV_DRIVEN_SCENARIO.md.",
     "gen": "draw_event_responses.py"},
    {"file": "dev_governance_race.png",
     "title": "Dev-vs-governance race (why it fails while AI develops fast)",
     "desc": "A multi-turn scenario where AI development drives the events: each turn "
             "unlocks a capability that creates an event; governance reacts to the "
             "LAST model and is capped by eroding coverage. The ungoverned-capability "
             "gap widens until hazard fires (turn 5). See DEV_DRIVEN_SCENARIO.md.",
     "gen": "draw_dev_race.py"},
    {"file": "good_faith_chain.png",
     "title": "Good-faith failure chain (everyone tries, it still fails)",
     "desc": "A 9-phase event chain where every actor optimizes a real safety value "
             "AND hedges its interest — and each move feeds a coupled loop. Coverage "
             "falls as capability + hazard rise to catastrophe. No defector to punish. "
             "See GOVERNANCE_FAILURE_SCENARIO.md.",
     "gen": "draw_good_faith_chain.py"},
    {"file": "governance_failure.png",
     "title": "How AI-governance fails (systemic)",
     "desc": "The failure funnel (100% → 95% → 27% → 0% by regime), open-weights "
             "piercing the falsifiability boundary, the 100-factor tornado, and the "
             "four channels a policy must close. Built from gov_sim_results.json.",
     "gen": "draw_governance_failure.py"},
    {"file": "causal_network.png",
     "title": "The coupled causal network",
     "desc": "Factors drive factors (40 edges, 3 feedback loops) and actors react to "
             "actors (US_lab↔CN_lab rivalry). Catastrophe EMERGES from chains+loops: "
             "none 1.00 / domestic 1.00 / international 0.43. From causal_network_results.json.",
     "gen": "draw_causal_network.py"},
    {"file": "catastrophe_cascade.png",
     "title": "A catastrophe cascade (one trajectory)",
     "desc": "One real LLM-deliberation run: public safety agreement → each agent's "
             "private defection → hazard compounding until it fires at turn 3. "
             "From gov_deliberation_results.json.",
     "gen": "draw_catastrophe_cascade.py"},
]


@app.get("/viz/<name>")
def viz_image(name):
    """Serve a generated visualization PNG (whitelisted)."""
    allowed = {v["file"] for v in _VIZ}
    if name not in allowed:
        return "not found", 404
    p = HERE / name
    if not p.exists():
        return f"{name} not generated yet", 404
    resp = send_file(p, mimetype="image/png")
    resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return resp


@app.get("/gallery")
def gallery():
    """A single page showing all generated visualizations + dashboard links."""
    cards = []
    for v in _VIZ:
        p = HERE / v["file"]
        if p.exists():
            mtime = int(p.stat().st_mtime)
            cards.append(f"""
      <section class="card">
        <h2>{v['title']}</h2>
        <p class="desc">{v['desc']}</p>
        <a href="/viz/{v['file']}?t={mtime}" target="_blank">
          <img src="/viz/{v['file']}?t={mtime}" alt="{v['title']}"/></a>
        <p class="meta">{v['file']} &middot; regenerate: <code>python3 {v['gen']}</code></p>
      </section>""")
        else:
            cards.append(f"""
      <section class="card missing">
        <h2>{v['title']}</h2>
        <p class="desc">{v['desc']}</p>
        <p class="meta">⚠ {v['file']} not generated — run <code>python3 {v['gen']}</code></p>
      </section>""")
    html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>CastBench — Visualizations</title>
<style>
  :root {{ color-scheme: dark; }}
  body {{ margin:0; background:#0e1116; color:#e6e6e6;
         font:15px/1.5 -apple-system,Segoe UI,Roboto,sans-serif; }}
  header {{ padding:22px 28px; border-bottom:1px solid #232a33;
            position:sticky; top:0; background:#0e1116ee; backdrop-filter:blur(6px); }}
  header h1 {{ margin:0 0 4px; font-size:21px; }}
  header .nav a {{ color:#5da9f0; margin-right:18px; text-decoration:none; font-size:14px; }}
  header .nav a:hover {{ text-decoration:underline; }}
  main {{ max-width:1200px; margin:0 auto; padding:24px 28px 80px; }}
  .card {{ background:#161b22; border:1px solid #232a33; border-radius:12px;
           padding:20px 22px; margin:0 0 28px; }}
  .card.missing {{ opacity:.6; }}
  .card h2 {{ margin:0 0 8px; font-size:18px; color:#fff; }}
  .desc {{ color:#9aa7b4; margin:0 0 14px; max-width:80ch; }}
  .card img {{ width:100%; height:auto; border-radius:8px; border:1px solid #232a33;
              background:#fff; }}
  .meta {{ color:#6b7682; font-size:12.5px; margin:12px 0 0; }}
  code {{ background:#0e1116; padding:2px 6px; border-radius:5px; color:#c0cad4; }}
</style></head><body>
  <header>
    <h1>CastBench — Governance-failure visualizations</h1>
    <div class="nav">
      <a href="/">⬢ THEATER (live causal dashboard)</a>
      <a href="/actors">⚔ War Room (actor risk)</a>
      <a href="/gallery">🖼 Gallery (this page)</a>
      <a href="/scenarios">📋 Scenario tracker</a>
    </div>
  </header>
  <main>{''.join(cards)}</main>
</body></html>"""
    resp = app.make_response(html)
    resp.headers["Content-Type"] = "text/html; charset=utf-8"
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.get("/scenarios")
def scenarios():
    """Consolidated index of all governance-failure scenarios (from the tracker),
    each linked to its figure. Reads scenarios.json (written by scenario_tracker.py)."""
    p = HERE / "scenarios.json"
    try:
        scen = json.loads(p.read_text()) if p.exists() else []
    except Exception:
        scen = []
    fw_colors = {"A": "#2980b9", "B": "#16a085", "C": "#8e44ad",
                 "D": "#c0392b", "E": "#e67e22"}
    rows = []
    seen_fw = set()
    for s in scen:
        fwkey = s["framework"].split()[0]
        col = fw_colors.get(fwkey, "#7f8c8d")
        fig = s.get("figure", "")
        thumb = (f'<a href="/viz/{fig}" target="_blank">'
                 f'<img src="/viz/{fig}" alt="{fig}"/></a>') if fig else ""
        rows.append(f"""
      <tr>
        <td class="id">{s['id']}</td>
        <td><b>{s['label']}</b><div class="mech">{s['mechanism']}</div></td>
        <td><span class="fw" style="background:{col}">{s['framework']}</span></td>
        <td class="hl">{s['headline']}</td>
        <td class="thumb">{thumb}</td>
      </tr>""")
    html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>CastBench — Scenario tracker</title>
<style>
  :root {{ color-scheme: dark; }}
  body {{ margin:0; background:#0e1116; color:#e6e6e6;
         font:14px/1.5 -apple-system,Segoe UI,Roboto,sans-serif; }}
  header {{ padding:20px 28px; border-bottom:1px solid #232a33; position:sticky;
            top:0; background:#0e1116ee; backdrop-filter:blur(6px); }}
  header h1 {{ margin:0 0 4px; font-size:20px; }}
  header .nav a {{ color:#5da9f0; margin-right:16px; text-decoration:none; font-size:13px; }}
  header .nav a:hover {{ text-decoration:underline; }}
  main {{ max-width:1280px; margin:0 auto; padding:22px 28px 80px; }}
  p.lead {{ color:#9aa7b4; }}
  table {{ width:100%; border-collapse:collapse; }}
  th, td {{ text-align:left; padding:12px 12px; border-bottom:1px solid #232a33;
            vertical-align:top; }}
  th {{ color:#9aa7b4; font-size:12px; text-transform:uppercase; letter-spacing:.04em; }}
  td.id {{ color:#6b7682; font-weight:bold; white-space:nowrap; }}
  .mech {{ color:#8a949e; font-size:12px; margin-top:3px; max-width:34ch; }}
  .fw {{ color:#fff; padding:2px 8px; border-radius:10px; font-size:11px; white-space:nowrap; }}
  td.hl {{ font-size:13px; max-width:30ch; }}
  td.thumb img {{ width:190px; border-radius:6px; border:1px solid #232a33; background:#fff; }}
  code {{ background:#161b22; padding:2px 6px; border-radius:5px; }}
</style></head><body>
  <header>
    <h1>CastBench — Governance-failure scenario tracker</h1>
    <div class="nav">
      <a href="/">⬢ THEATER</a>
      <a href="/actors">⚔ War Room</a>
      <a href="/gallery">🖼 Gallery</a>
      <a href="/scenarios">📋 Scenario tracker (this page)</a>
    </div>
  </header>
  <main>
    <p class="lead">{len(scen)} governance-failure scenarios across 4 frameworks,
    pulled live from each model's result file. The decisive variable in every one
    is <b>coverage</b>: catastrophe is preventable (global binding = 0%), but every
    achievable regime leaves capability outside coverage. Regenerate with
    <code>python3 scenario_tracker.py</code>.</p>
    <table>
      <tr><th>#</th><th>Scenario / mechanism</th><th>Framework</th>
          <th>Headline result</th><th>Figure</th></tr>
      {''.join(rows)}
    </table>
  </main>
</body></html>"""
    resp = app.make_response(html)
    resp.headers["Content-Type"] = "text/html; charset=utf-8"
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.get("/api/actors")
def api_actors():
    """Roster of actor-agents with recent-event counts and any cached
    war-risk score. ?assess=1 computes missing assessments inline (slow)."""
    assess = request.args.get("assess") in ("1", "true", "yes")
    days = max(7, min(1095, int(request.args.get("days") or 365)))
    # pull cached scores in one query
    cached = {}
    with _db_lock, _db() as conn:
        for r in conn.execute(
                "SELECT actor_id, war_risk, leverage_risk, computed_at "
                "FROM actor_assessments WHERE model=?", (LLM_MODEL,)):
            cached[r["actor_id"]] = {"war_risk": r["war_risk"],
                                     "leverage_risk": r["leverage_risk"],
                                     "computed_at": r["computed_at"]}
    out = []
    for a in ACTORS:
        evs = _actor_events(a, limit=200, days=days)
        entry = _actor_public(a)
        entry["n_events"] = len(evs)
        entry["latest"] = evs[0]["label"][:140] if evs else None
        entry["latest_date"] = evs[0]["date"] if evs else None
        c = cached.get(a["id"])
        if assess and c is None and LLM_ENABLED:
            asmt = _actor_assess(a, days=days)
            entry["war_risk"] = asmt.get("war_risk")
            entry["leverage_risk"] = asmt.get("leverage_risk")
            entry["assessed"] = True
        else:
            entry["war_risk"] = c["war_risk"] if c else None
            entry["leverage_risk"] = c["leverage_risk"] if c else None
            entry["assessed"] = c is not None
        out.append(entry)
    out.sort(key=lambda e: (e.get("war_risk") if e.get("war_risk") is not None
                            else -1, e["n_events"]), reverse=True)
    return jsonify({"model": LLM_MODEL, "count": len(out),
                    "llm_enabled": LLM_ENABLED, "actors": out})


@app.get("/api/actor/<actor_id>")
def api_actor(actor_id):
    """Full actor profile: roster info, recent events, cached assessment."""
    a = ACTORS_BY_ID.get(actor_id)
    if not a:
        return jsonify({"error": "unknown actor"}), 404
    days = max(7, min(1095, int(request.args.get("days") or 365)))
    k = max(5, min(60, int(request.args.get("k") or 30)))
    events = _actor_events(a, limit=k, days=days)
    assessment = _actor_assess(a, k_events=k, days=days, force=False) \
        if request.args.get("assess") in ("1", "true", "yes") \
        else _cached_actor_assessment(a)
    return jsonify({"actor": _actor_public(a), "n_events": len(events),
                    "events": events, "assessment": assessment})


def _cached_actor_assessment(a: dict):
    with _db_lock, _db() as conn:
        row = conn.execute(
            "SELECT assessment_json, computed_at FROM actor_assessments "
            "WHERE actor_id=? AND model=?", (a["id"], LLM_MODEL)).fetchone()
    if not row:
        return None
    d = json.loads(row["assessment_json"])
    d["cached"] = True
    d["computed_at"] = row["computed_at"]
    return d


@app.post("/api/actor/<actor_id>/assess")
@app.get("/api/actor/<actor_id>/assess")
def api_actor_assess(actor_id):
    """Run the reasoning agent to (re)compute the actor's war/escalation
    assessment. ?force=1 ignores the cache."""
    a = ACTORS_BY_ID.get(actor_id)
    if not a:
        return jsonify({"error": "unknown actor"}), 404
    force = request.args.get("force") in ("1", "true", "yes")
    days = max(7, min(1095, int(request.args.get("days") or 365)))
    k = max(5, min(60, int(request.args.get("k") or 30)))
    asmt = _actor_assess(a, k_events=k, days=days, force=force)
    return jsonify({"actor": _actor_public(a), "assessment": asmt})


@app.get("/api/events")
def api_events():
    """Pipeline:
       1. Run fetchers (unless flagged off).
       2. Upsert every fetched event into the SQLite store (dedupe on
          date+src+label) — so the corpus grows across server restarts.
       3. Return ALL events stored to date. Risk indices are derived from
          this complete history, not just the latest fetch window.
    The fetchers are still cached briefly (TTL) so spamming the button does
    not stampede the upstream APIs."""
    want_gdelt = GDELT_ENABLED and request.args.get("nogdelt") != "1"
    want_gdelt_broad = (GDELT_BROAD_ENABLED
                        and request.args.get("nogdeltbroad") != "1")
    want_wiki = WIKIPEDIA_ENABLED and request.args.get("nowiki") != "1"
    want_rss = RSS_ENABLED and request.args.get("norss") != "1"
    want_aiid = AIID_GITHUB_ENABLED and request.args.get("noaiid") != "1"
    want_meta = METACULUS_ENABLED and request.args.get("nometaculus") != "1"
    fresh = request.args.get("fresh") == "1"
    skip_fetch = request.args.get("nofetch") == "1"   # read-only: DB only
    cache_key = (want_gdelt, want_gdelt_broad, want_wiki, want_rss,
                 want_aiid, want_meta, tuple(CSV_SPECS), AIID_JSON)

    new_rows = 0
    fetched_this_call = 0
    fetch_kicked = False
    if not skip_fetch and fresh:
        # ASYNC fetching: don't block the HTTP response on slow upstream
        # APIs (GDELT can stall for 30+ s on rate-limit retries). We just
        # nudge the background warmup thread and immediately return what
        # the DB currently has. The page can re-poll later to pick up new
        # rows once the warmup finishes.
        with _cache_lock:
            recent = (_cache["key"] == cache_key
                       and _cache["ts"] > 0
                       and time.time() - _cache["ts"] < _CACHE_TTL_S)
        global _warmup_thread
        if (not recent
                and (_warmup_thread is None or not _warmup_thread.is_alive())):
            _warmup_thread = threading.Thread(target=_warmup, daemon=True,
                                              name="warmup-on-fresh")
            _warmup_thread.start()
            fetch_kicked = True
            with _cache_lock:
                _cache["key"] = cache_key
                _cache["ts"] = time.time()

    # Default window: events from the last 10 years (3650 days). The chart
    # ALL-zoom can then span a full decade. /api/events?since=YYYY-MM-DD
    # overrides; /api/events?since=all returns everything (incl. older
    # Wikipedia Year article entries from 2006 onward).
    since_arg = request.args.get("since")
    if since_arg == "all":
        since = None
    elif since_arg:
        since = since_arg
    else:
        since = (dt.date.today() - dt.timedelta(days=3650)).isoformat()
    with_reasoning = request.args.get("reasoning") == "1"
    with_links     = request.args.get("links")     == "1"
    uniq = _db_query_all(since=since, with_reasoning=with_reasoning,
                          with_links=with_links)
    indexed = sum(1 for e in uniq if e.get("impact"))
    context = len(uniq) - indexed
    payload = {
        "generated": dt.datetime.now(dt.timezone.utc).isoformat(),
        "source": ("live GDELT (AI-risk keywords + broad themes) + "
                   "Wikipedia Current Events portal + RSS newswires "
                   "(Reuters/AP/BBC/Al Jazeera/Google News) + "
                   "local datasets, persisted to SQLite "
                   "(events.db, dedupe on date+src+label)"),
        "note": ("forecastProb null for all ingested events by design — "
                 "no recorded prediction exists; nothing fabricated. "
                 "Indexed events match a RULES/NEWS_RULES keyword and "
                 "move one risk index; context events (context:true, "
                 "impact:{}) list world-impact news without faking a move. "
                 "Risk indices are computed from the full persisted history."),
        "count": len(uniq),
        "indexedCount": indexed,
        "contextCount": context,
        "newThisCall": new_rows,
        "fetchedThisCall": fetched_this_call,
        "fetchKicked": fetch_kicked,
        "warmupRunning": _warmup_state.get("running", False),
        "events": uniq,
    }
    return jsonify(payload)


@app.get("/api/stats")
def api_stats():
    """Inspectable counters from the SQLite store."""
    return jsonify(_db_stats())


@app.get("/api/event/<int:event_id>")
def api_event_detail(event_id: int):
    """Single-event detail with full reasoning + causal links — fetched on
    demand when the user clicks a chart point, so the bulk /api/events
    response stays small."""
    with _db_lock, _db() as conn:
        r = conn.execute(
            """SELECT id, date, at, label, src, url, category,
                      impact_json, context, forecast_prob, realized,
                      indicator, reasoning_json
               FROM events WHERE id = ?""", (event_id,)).fetchone()
        if not r:
            return jsonify({"error": "not found"}), 404
        causes_out, caused_out = [], []
        for cr in conn.execute(
                """SELECT e.id, e.date, e.label, cl.rule, cl.lag_days, cl.note
                   FROM causal_links cl JOIN events e ON cl.cause_id = e.id
                   WHERE cl.effect_id = ?""", (event_id,)):
            causes_out.append({"id":cr["id"], "date":cr["date"],
                "label":cr["label"], "rule":cr["rule"],
                "lagDays":cr["lag_days"], "note":cr["note"]})
        for er in conn.execute(
                """SELECT e.id, e.date, e.label, cl.rule, cl.lag_days, cl.note
                   FROM causal_links cl JOIN events e ON cl.effect_id = e.id
                   WHERE cl.cause_id = ?""", (event_id,)):
            caused_out.append({"id":er["id"], "date":er["date"],
                "label":er["label"], "rule":er["rule"],
                "lagDays":er["lag_days"], "note":er["note"]})
    return jsonify({
        "id":r["id"], "date":r["date"], "at":r["at"], "label":r["label"],
        "src":r["src"], "url":r["url"], "category":r["category"],
        "impact":json.loads(r["impact_json"] or "{}"),
        "context":bool(r["context"]),
        "forecastProb":r["forecast_prob"], "realized":bool(r["realized"]),
        "indicator":r["indicator"],
        "reasoning":json.loads(r["reasoning_json"] or "[]"),
        "causes":causes_out, "caused":caused_out,
    })


# ---------------------------------------------------------------------------
# LLM narrative layer (Qwen3 / generic chat completions)
# ---------------------------------------------------------------------------
# Off by default. Enable with:
#   LLM_ENABLED=1 LLM_URL=http://localhost:11434/api/generate \
#     LLM_MODEL=qwen3:8b  python3 serve_theater.py --host 0.0.0.0
# Or any OpenAI-compatible endpoint (DashScope, vLLM, OpenRouter…):
#   LLM_ENABLED=1 LLM_URL=https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions \
#     LLM_MODEL=qwen-plus  LLM_API_KEY=sk-...  LLM_FORMAT=openai
# Always labels output as AI-generated. Cached per event_id in memory.
LLM_ENABLED   = os.environ.get("LLM_ENABLED",   "0") == "1"
LLM_URL       = os.environ.get("LLM_URL",       "http://localhost:11434/api/generate")
LLM_MODEL     = os.environ.get("LLM_MODEL",     "qwen3:8b")
LLM_API_KEY   = os.environ.get("LLM_API_KEY",   "")
LLM_FORMAT    = os.environ.get("LLM_FORMAT",    "ollama")  # ollama | openai
_llm_cache: dict[int, dict] = {}
_llm_lock = threading.Lock()

# Grounded causal-pattern anchors mined from Wikidata P828 (see
# build_causal_patterns.py). Injected as in-context examples in the
# verify_event prompt so Qwen3 matches new pairs against validated
# mechanisms instead of inventing them from scratch. The file is reloaded
# at startup; re-mine by running build_causal_patterns.py.
CAUSAL_PATTERNS_PATH = HERE / "causal_patterns.json"

def _load_causal_patterns() -> list[dict]:
    try:
        if CAUSAL_PATTERNS_PATH.exists():
            data = json.loads(CAUSAL_PATTERNS_PATH.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return [p for p in data
                        if isinstance(p, dict) and p.get("mechanism")]
    except Exception as e:
        app.logger.warning("Failed to load %s: %s",
                            CAUSAL_PATTERNS_PATH.name, e)
    return []

CAUSAL_PATTERNS: list[dict] = _load_causal_patterns()
if CAUSAL_PATTERNS:
    app.logger.info("Loaded %d causal patterns from %s",
                     len(CAUSAL_PATTERNS), CAUSAL_PATTERNS_PATH.name)


# ---------------------------------------------------------------------------
# Actor-agents — curated roster of high-impact real-world decision-makers
# (heads of state, central bankers, chip/AI/defense CEOs, key companies). Each
# actor is treated as an agent whose decisions drive global catastrophic-risk
# events; the reasoning agent assesses, per actor, their war / escalation risk.
# Roster lives in actors.json; assessments are cached in actor_assessments.
# ---------------------------------------------------------------------------
ACTORS_PATH = HERE / "actors.json"

def _load_actors() -> list[dict]:
    try:
        if ACTORS_PATH.exists():
            data = json.loads(ACTORS_PATH.read_text(encoding="utf-8"))
            out = []
            for a in data.get("actors", []):
                if not (isinstance(a, dict) and a.get("id") and a.get("aliases")):
                    continue
                # precompile a case-insensitive, word-boundary alias matcher
                pat = "|".join(re.escape(x) for x in a["aliases"])
                a["_re"] = re.compile(r"(?<![A-Za-z])(?:" + pat + r")(?![A-Za-z])",
                                      re.I)
                out.append(a)
            return out
    except Exception as e:
        app.logger.warning("Failed to load %s: %s", ACTORS_PATH.name, e)
    return []

ACTORS: list[dict] = _load_actors()
ACTORS_BY_ID: dict = {a["id"]: a for a in ACTORS}
if ACTORS:
    app.logger.info("Loaded %d actor-agents from %s",
                     len(ACTORS), ACTORS_PATH.name)


def _actor_public(a: dict) -> dict:
    """Roster entry without the compiled regex (which is not JSON-serialisable)."""
    return {k: v for k, v in a.items() if not k.startswith("_")}


def _actor_events(actor: dict, limit: int = 40, days: int = 365) -> list[dict]:
    """Most-recent events whose label mentions any of the actor's aliases.
    Uses a SQL LIKE pre-filter (fast, indexed-ish) then an exact word-boundary
    regex confirm to avoid substring false positives."""
    likes = " OR ".join(["label LIKE ?"] * len(actor["aliases"]))
    params = [f"%{x}%" for x in actor["aliases"]]
    cutoff = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    rx = actor["_re"]
    out = []
    with _db_lock, _db() as conn:
        rows = conn.execute(
            f"""SELECT id, date, label, category, impact_json, url
                FROM events
                WHERE date >= ? AND ({likes})
                ORDER BY date DESC, id DESC
                LIMIT 400""", [cutoff, *params])
        for r in rows:
            if not rx.search(r["label"] or ""):
                continue
            out.append({
                "id": r["id"], "date": r["date"], "label": r["label"],
                "category": r["category"],
                "impact": json.loads(r["impact_json"] or "{}"),
            })
            if len(out) >= limit:
                break
    return out


RISK_AXES = ["DISEMP", "LOSSC", "POWER", "SOCID", "MISUSE"]


def _actor_assess_prompt(actor: dict, events: list[dict]) -> str:
    ev_lines = "\n".join(
        f"  [{i}] {e['date']} | {(e['label'] or '')[:200]}"
        for i, e in enumerate(events))
    return "\n".join([
        "You are a careful geopolitical catastrophic-risk analyst. You are",
        "assessing ONE real-world actor as a decision-agent: how their recent",
        "decisions and actions move the world toward — or away from — armed",
        "conflict and global catastrophe.",
        "",
        f"ACTOR: {actor['name']} — {actor.get('role','')} "
        f"({actor.get('country','')}), category={actor.get('category','')}",
        "",
        "Recent events involving this actor (most recent first):",
        ev_lines or "  (no recent events found)",
        "",
        "Assess, grounded ONLY in the events above plus well-known public",
        "context, the actor's current trajectory. Be calibrated and concrete;",
        "cite event indices [i]. Do not invent events.",
        "",
        "Score these on 0.0-1.0:",
        "  war_risk      = probability this actor's current trajectory",
        "                  contributes to or escalates armed conflict in the",
        "                  next ~6 months (0=de-escalatory, 1=actively driving war)",
        "  leverage_risk = STANDING structural capacity to unilaterally disrupt",
        "                  the world through NON-military chokepoints — supply",
        "                  chains, semiconductors/lithography, energy, capital,",
        "                  compute, or critical tech. Judge this from the",
        "                  actor's POSITION/ROLE and well-known public context,",
        "                  NOT from whether the recent events happen to show it",
        "                  (e.g. ASML's EUV monopoly and TSMC's leading-edge",
        "                  fab share are ~1.0 even on a quiet news week; a",
        "                  back-bench politician is ~0.0). 0=no systemic",
        "                  leverage, 1=can single-handedly shock global economy/tech.",
        "Risk axes (0.0-1.0, this actor's recent contribution to each):",
        "  DISEMP = human disempowerment / erosion of democratic control",
        "  LOSSC  = loss of control over dangerous systems (AI, nuclear, autonomous arms)",
        "  POWER  = dangerous concentration of power (military, economic, compute)",
        "  SOCID  = societal instability / division / unrest",
        "  MISUSE = misuse of powerful capabilities (cyber, bio, weapons, coercion)",
        "",
        "Output ONE JSON object LAST, no prose after it:",
        '{"war_risk":0.0-1.0,"leverage_risk":0.0-1.0,"stance":"<<=8 words>",'
        '"summary":"<2-3 sentences>",'
        '"escalation_factors":[{"event":<index or -1>,"why":"<short>"}],'
        '"deescalation_factors":[{"event":<index or -1>,"why":"<short>"}],'
        '"axes":{"DISEMP":0.0,"LOSSC":0.0,"POWER":0.0,"SOCID":0.0,"MISUSE":0.0}}',
    ])


def _actor_assess(actor: dict, k_events: int = 30, days: int = 365,
                  force: bool = False) -> dict:
    """Run (or fetch cached) war/escalation assessment for one actor."""
    if not force:
        with _db_lock, _db() as conn:
            row = conn.execute(
                """SELECT war_risk, n_events, assessment_json, computed_at
                   FROM actor_assessments WHERE actor_id=? AND model=?""",
                (actor["id"], LLM_MODEL)).fetchone()
        if row:
            d = json.loads(row["assessment_json"])
            d["cached"] = True
            d["computed_at"] = row["computed_at"]
            return d

    events = _actor_events(actor, limit=k_events, days=days)
    result = {"war_risk": None, "leverage_risk": None, "stance": "",
              "summary": "", "escalation_factors": [], "deescalation_factors": [],
              "axes": {a: None for a in RISK_AXES},
              "n_events": len(events), "cached": False}

    if not LLM_ENABLED:
        result["summary"] = "LLM disabled — no assessment computed."
        return result

    prompt = _actor_assess_prompt(actor, events)
    text, thinking = "", ""
    try:
        text, thinking = _llm_call(prompt, timeout=180, think=True,
                                   num_predict=3072, return_thinking=True)
    except Exception as e:
        app.logger.warning("actor assess LLM failed (%s): %s", actor["id"], e)

    def _parse_obj(s):
        if not s: return None
        m = re.search(r"\{.*\}", s, re.S)
        if not m: return None
        try:
            v = json.loads(m.group(0))
            return v if isinstance(v, dict) else None
        except Exception:
            return None

    parsed = _parse_obj(text)
    if parsed is None:   # think mode can loop; retry direct
        try:
            text2 = _llm_call(prompt + "\n\nOutput ONLY the JSON object now.",
                              timeout=120, think=False, num_predict=1024)
            if isinstance(text2, tuple): text2 = text2[0]
            parsed = _parse_obj(text2)
        except Exception as e:
            app.logger.warning("actor assess fallback failed (%s): %s",
                               actor["id"], e)

    if isinstance(parsed, dict):
        try: result["war_risk"] = max(0.0, min(1.0, float(parsed.get("war_risk"))))
        except Exception: result["war_risk"] = None
        try: result["leverage_risk"] = max(0.0, min(1.0, float(parsed.get("leverage_risk"))))
        except Exception: result["leverage_risk"] = None
        result["stance"]  = str(parsed.get("stance") or "")[:80]
        result["summary"] = str(parsed.get("summary") or "")[:800]
        # resolve event indices to ids/labels for the UI
        def _resolve(lst):
            out = []
            for f in (lst or [])[:6]:
                if not isinstance(f, dict): continue
                idx = f.get("event")
                ev = events[idx] if isinstance(idx, int) and 0 <= idx < len(events) else None
                out.append({"why": str(f.get("why") or "")[:200],
                            "event_id": ev["id"] if ev else None,
                            "label": ev["label"][:160] if ev else None,
                            "date": ev["date"] if ev else None})
            return out
        result["escalation_factors"]  = _resolve(parsed.get("escalation_factors"))
        result["deescalation_factors"] = _resolve(parsed.get("deescalation_factors"))
        axes = parsed.get("axes") or {}
        for a in RISK_AXES:
            try: result["axes"][a] = max(0.0, min(1.0, float(axes.get(a))))
            except Exception: result["axes"][a] = None

    # cache
    with _db_lock, _db() as conn:
        conn.execute(
            """INSERT OR REPLACE INTO actor_assessments
               (actor_id, model, war_risk, leverage_risk, n_events,
                assessment_json, computed_at)
               VALUES (?,?,?,?,?,?,datetime('now'))""",
            (actor["id"], LLM_MODEL, result["war_risk"], result["leverage_risk"],
             result["n_events"], json.dumps(result)))
    return result


# ---------------------------------------------------------------------------
# MAVEN-ERE pattern bank — 24k labeled causal pairs (Wang et al., EMNLP 2022),
# parsed by build_maven_patterns.py and embedded by build_maven_embeddings.py.
# At verify time we retrieve the top-K most-similar (cause, effect) examples
# (Pattern RAG / kNN+Pattern RAG, Banerjee et al. 2025) and inject them into
# the prompt — anchoring the LLM in validated annotations instead of asking
# it to reason from first principles. We retrieve both positives ("yes")
# and contrastive negatives ("no") so the model sees concrete examples of
# near-misses too (In-Context Contrastive Learning, Liu et al. 2024).
MAVEN_BANK_PATH = HERE / "maven_bank.npz"
_maven_vecs = None
_maven_labels = None
_maven_texts = None
_maven_relations = None
_maven_backend = None          # e.g. "st:sentence-transformers/all-MiniLM-L6-v2" or "bow:dim256"
_maven_st_model = None         # cached SentenceTransformer matching the bank
try:
    import numpy as _np_for_maven
    if MAVEN_BANK_PATH.exists():
        _z = _np_for_maven.load(MAVEN_BANK_PATH, allow_pickle=True)
        _maven_vecs = _z["vecs"].astype("float32")
        _maven_labels = _z["labels"]
        _maven_texts = _z["texts"]
        _maven_relations = _z["relations"]
        _maven_backend = (str(_z["backend"][0]) if "backend" in _z.files
                          else f"bow:dim{_maven_vecs.shape[1]}")
        app.logger.info("Loaded MAVEN-ERE pattern bank: %d patterns, "
                        "backend=%s (dim %d)",
                        int(_maven_vecs.shape[0]), _maven_backend,
                        int(_maven_vecs.shape[1]))
except Exception as _maven_err:
    app.logger.warning("Failed to load MAVEN-ERE bank %s: %s",
                        MAVEN_BANK_PATH.name, _maven_err)


def _maven_embed_query(query_text: str):
    """Embed a query with the SAME backend the bank was built with, so the
    dimensions match. The bank may be semantic (sentence-transformers, 384-d)
    while the live event index uses hashed BoW (256-d) — those must not be
    mixed. Returns a normalized float32 vector, or None on failure."""
    import numpy as np
    global _maven_st_model
    backend = _maven_backend or ""
    if backend.startswith("st:"):
        model_name = backend.split(":", 1)[1]
        if _maven_st_model is None:
            try:
                from sentence_transformers import SentenceTransformer
                _maven_st_model = SentenceTransformer(model_name)
            except Exception as e:
                app.logger.warning("MAVEN bank needs sentence-transformers "
                                   "(%s) but it is unavailable: %s",
                                   model_name, e)
                return None
        v = _maven_st_model.encode([query_text or ""],
                                   normalize_embeddings=True,
                                   show_progress_bar=False,
                                   convert_to_numpy=True)[0]
        return v.astype("float32")
    # BoW backend
    qv = np.asarray(_embed_text_bow(query_text), dtype="float32")
    n = float(np.linalg.norm(qv))
    return qv / n if n > 0 else None


def _maven_retrieve(query_text: str, k_pos: int = 6, k_neg: int = 3):
    """Top-K positives + top-K contrastive negatives, ranked by cosine on
    the BoW-hashed vectors. Returns [] if the bank isn't loaded."""
    if _maven_vecs is None: return []
    import numpy as np
    qv = _maven_embed_query(query_text)
    if qv is None or qv.shape[0] != _maven_vecs.shape[1]:
        if qv is not None:
            app.logger.warning("MAVEN query dim %d != bank dim %d; skipping "
                               "retrieval", qv.shape[0], _maven_vecs.shape[1])
        return []
    sims = _maven_vecs @ qv                          # already normalized
    pos_idx = np.where(_maven_labels == "yes")[0]
    neg_idx = np.where(_maven_labels == "no")[0]
    if pos_idx.size:
        top_p = pos_idx[np.argsort(-sims[pos_idx])[:k_pos]]
    else:
        top_p = np.array([], dtype=int)
    if neg_idx.size:
        top_n = neg_idx[np.argsort(-sims[neg_idx])[:k_neg]]
    else:
        top_n = np.array([], dtype=int)
    out = []
    for i in top_p:
        out.append({"text": str(_maven_texts[i]),
                    "label": "yes",
                    "relation": str(_maven_relations[i]),
                    "score": float(sims[i])})
    for i in top_n:
        out.append({"text": str(_maven_texts[i]),
                    "label": "no",
                    "relation": str(_maven_relations[i]),
                    "score": float(sims[i])})
    return out


def _llm_call(prompt: str, timeout: int = 60, *,
              think: bool = False, num_predict: int = 512,
              return_thinking: bool = False):
    """Send `prompt` to whichever LLM backend is configured; return text.
    Two wire-formats supported: Ollama's /api/generate and OpenAI-style
    /chat/completions. Pick via LLM_FORMAT env.

    `think=True` enables Qwen3 / DeepSeek-R1 reasoning-mode tokens — slower
    (10-30 s/call) but the model thinks through the question before
    answering. Use for verification / causal reasoning. For fast utility
    calls (cluster naming, narrative summarization) keep think=False.

    With think=True, set `num_predict` high enough for both the
    <think>...</think> trace AND the final answer (~3000+ for batched
    verification calls).

    If `return_thinking=True`, returns a tuple (final_text, thinking_text)
    so callers can store / display the reasoning trace."""
    if LLM_FORMAT == "openai":
        body = {
            "model": LLM_MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.3,
        }
        headers = {"Content-Type": "application/json"}
        if LLM_API_KEY:
            headers["Authorization"] = "Bearer " + LLM_API_KEY
    else:
        # Ollama. `think` controls Qwen3's reasoning-mode tokens; `num_predict`
        # caps the total response length (must cover both <think> and the
        # final answer when thinking is on).
        body = {"model": LLM_MODEL, "prompt": prompt, "stream": False,
                "think": bool(think),
                "options": {"temperature": 0.3,
                            "num_predict": int(num_predict)}}
        headers = {"Content-Type": "application/json"}
        if LLM_API_KEY:
            headers["Authorization"] = "Bearer " + LLM_API_KEY
    req = urllib.request.Request(LLM_URL,
        data=json.dumps(body).encode("utf-8"),
        headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read().decode("utf-8", "replace"))
    if LLM_FORMAT == "openai":
        text = ((data.get("choices") or [{}])[0].get("message") or {})\
                .get("content", "")
    else:
        text = data.get("response") or ""
    # Extract the <think>...</think> block (Qwen3 reasoning trace) and the
    # post-think answer. Ollama 0.20+ also returns a top-level "thinking"
    # field separately on some versions; check both.
    thinking = (data.get("thinking") or "") if isinstance(data, dict) else ""
    if not thinking:
        m = re.search(r"<think>(.*?)</think>", text, flags=re.S)
        if m: thinking = m.group(1).strip()
    text = re.sub(r"<think>.*?</think>\s*", "", text, flags=re.S).strip()
    if return_thinking:
        return text, thinking
    return text


# ---------------------------------------------------------------------------
# Embedding layer for retrieval-based causal candidate selection
# ---------------------------------------------------------------------------
# For each event we compute a dense vector once and cache it in
# event_embeddings. To find plausible causes for a new event, we cosine-rank
# the past N months of events and feed only the top-K to the LLM verifier —
# replacing the O(N^2) regex co-occurrence scan with a fast nearest-neighbour
# search.
#
# Backends (configured via env):
#   EMBED_BACKEND=local   -> sentence-transformers locally (default)
#   EMBED_BACKEND=bow     -> pure-python hashed BoW fallback (no deps)
#   EMBED_BACKEND=openai  -> remote /v1/embeddings (Qwen / DashScope / OpenAI)
# A request that asks for `local` silently falls back to `bow` if
# sentence-transformers isn't installed, so endpoints stay functional.
EMBED_BACKEND = os.environ.get("EMBED_BACKEND", "local")
EMBED_MODEL   = os.environ.get("EMBED_MODEL",
                                "sentence-transformers/all-MiniLM-L6-v2")
EMBED_URL     = os.environ.get("EMBED_URL",     "")
EMBED_API_KEY = os.environ.get("EMBED_API_KEY", "")
EMBED_DIM_BOW = 256   # bag-of-words fallback dimension

_embed_lock = threading.Lock()
_embed_st_model = None         # cached SentenceTransformer (lazy)
_embed_st_unavailable = False  # set True after first failed import
_embed_vocab_cache: tuple | None = None  # (ids, vecs, dates)
_embed_vocab_dirty = True
_embed_kicker_thread: threading.Thread | None = None
_embed_kicker_state = {"running": False, "embedded": 0, "error": None}


def _embed_get_st_model():
    global _embed_st_model, _embed_st_unavailable
    if _embed_st_model is not None: return _embed_st_model
    if _embed_st_unavailable:       return None
    try:
        from sentence_transformers import SentenceTransformer
        _embed_st_model = SentenceTransformer(EMBED_MODEL)
        return _embed_st_model
    except Exception as e:
        _embed_st_unavailable = True
        app.logger.warning(
            "sentence-transformers unavailable (%s); falling back to "
            "hashed bag-of-words. Install with: "
            "pip install sentence-transformers", e)
        return None


def _embed_text_bow(text: str) -> list[float]:
    """Deterministic fallback: hashed-token BoW vector. Lexical, not
    semantic — but captures actor/topic overlap in news headlines well
    enough to be a useful pre-filter before the LLM verifier."""
    import hashlib
    vec = [0.0] * EMBED_DIM_BOW
    for t in re.findall(r"[A-Za-z][A-Za-z0-9_-]+", (text or "").lower()):
        if len(t) < 3: continue
        h = int.from_bytes(hashlib.md5(t.encode()).digest()[:4], "big")
        vec[h % EMBED_DIM_BOW] += 1.0
    s = sum(v*v for v in vec) ** 0.5
    return [v/s for v in vec] if s else vec


def _embed_text_openai(text: str) -> list[float] | None:
    if not EMBED_URL: return None
    headers = {"Content-Type": "application/json"}
    if EMBED_API_KEY: headers["Authorization"] = "Bearer " + EMBED_API_KEY
    body = {"model": EMBED_MODEL, "input": text or ""}
    req = urllib.request.Request(
        EMBED_URL, data=json.dumps(body).encode("utf-8"),
        headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.loads(r.read().decode("utf-8", "replace"))
        v = data["data"][0]["embedding"]
        s = sum(x*x for x in v) ** 0.5
        return [x/s for x in v] if s else v
    except Exception as e:
        app.logger.warning("Remote embedding failed: %s", e)
        return None


def _embed_text_one(text: str) -> tuple[list[float], str]:
    """Compute one embedding using the configured backend (with fallback)."""
    if EMBED_BACKEND == "openai":
        v = _embed_text_openai(text)
        if v is not None: return v, f"openai:{EMBED_MODEL}"
    elif EMBED_BACKEND == "local":
        m = _embed_get_st_model()
        if m is not None:
            arr = m.encode([text or ""], normalize_embeddings=True,
                           show_progress_bar=False, convert_to_numpy=True)
            v = arr[0].astype("float32").tolist()
            return v, f"local:{EMBED_MODEL}"
    return _embed_text_bow(text), f"bow:dim{EMBED_DIM_BOW}"


def _pack_vec(v: list[float]) -> bytes:
    import struct
    return struct.pack(f"{len(v)}f", *v)


def _unpack_vec(b: bytes) -> list[float]:
    import struct
    n = len(b) // 4
    return list(struct.unpack(f"{n}f", b))


def _embed_event_rows(rows) -> int:
    """Embed a batch of rows (each with `id` + `label`) and upsert into
    event_embeddings. Uses the SentenceTransformer batch path when
    available for ~10x speedup over per-row calls."""
    if not rows: return 0
    global _embed_vocab_dirty
    texts = [(r["label"] or "").strip() for r in rows]
    written = 0

    if EMBED_BACKEND == "local":
        m = _embed_get_st_model()
        if m is not None:
            arr = m.encode(texts, normalize_embeddings=True, batch_size=64,
                           show_progress_bar=False, convert_to_numpy=True)
            arr = arr.astype("float32")
            label = f"local:{EMBED_MODEL}"
            with _embed_lock, _db() as conn:
                for r, v in zip(rows, arr):
                    if not (r["label"] or "").strip(): continue
                    conn.execute(
                        """INSERT OR REPLACE INTO event_embeddings
                           (event_id, model, dim, vec) VALUES (?,?,?,?)""",
                        (r["id"], label, int(v.shape[0]), v.tobytes()))
                    written += 1
            if written: _embed_vocab_dirty = True
            return written

    with _embed_lock, _db() as conn:
        for r, t in zip(rows, texts):
            if not t: continue
            v, label = _embed_text_one(t)
            conn.execute(
                """INSERT OR REPLACE INTO event_embeddings
                   (event_id, model, dim, vec) VALUES (?,?,?,?)""",
                (r["id"], label, len(v), _pack_vec(v)))
            written += 1
    if written: _embed_vocab_dirty = True
    return written


def _embed_load_vocab():
    """Return (ids, vecs, dates) cached in memory for fast cosine scans.
    Cache invalidates whenever we write to event_embeddings."""
    global _embed_vocab_cache, _embed_vocab_dirty
    if _embed_vocab_cache is not None and not _embed_vocab_dirty:
        return _embed_vocab_cache
    with _db_lock, _db() as conn:
        rows = list(conn.execute(
            """SELECT ev.event_id, ev.vec, e.date
               FROM event_embeddings ev
               JOIN events e ON e.id = ev.event_id
               WHERE e.date IS NOT NULL
               ORDER BY e.date"""))
    ids   = [r["event_id"] for r in rows]
    vecs  = [_unpack_vec(r["vec"]) for r in rows]
    dates = [r["date"] for r in rows]
    _embed_vocab_cache = (ids, vecs, dates)
    _embed_vocab_dirty = False
    return _embed_vocab_cache


def _cosine(a: list[float], b: list[float]) -> float:
    # Vectors are L2-normalized at write time, so dot == cosine.
    if len(a) != len(b): return 0.0
    return sum(x*y for x, y in zip(a, b))


def _embed_kicker(batch=200, max_batches=10):
    """Background pass: embed up to (batch * max_batches) events that don't
    yet have a vector. Called after warmup / new inserts so retrieval keeps
    up with the corpus without blocking writes."""
    if _embed_kicker_state["running"]: return
    _embed_kicker_state["running"] = True
    _embed_kicker_state["embedded"] = 0
    _embed_kicker_state["error"] = None
    try:
        for _ in range(max_batches):
            with _db_lock, _db() as conn:
                rows = list(conn.execute(
                    """SELECT e.id, e.label FROM events e
                       LEFT JOIN event_embeddings v ON v.event_id = e.id
                       WHERE v.event_id IS NULL
                       ORDER BY e.id DESC LIMIT ?""", (batch,)))
            if not rows: break
            n = _embed_event_rows(rows)
            _embed_kicker_state["embedded"] += n
            if n == 0: break
    except Exception as e:
        _embed_kicker_state["error"] = str(e)
        app.logger.warning("Embed kicker failed: %s", e)
    finally:
        _embed_kicker_state["running"] = False


def _embed_kick_async():
    global _embed_kicker_thread
    if (_embed_kicker_thread is not None
            and _embed_kicker_thread.is_alive()):
        return
    _embed_kicker_thread = threading.Thread(
        target=_embed_kicker, daemon=True, name="embed-kicker")
    _embed_kicker_thread.start()


@app.post("/api/embed/backfill")
@app.get("/api/embed/backfill")
def api_embed_backfill():
    """Embed events that don't yet have a vector (or all events if
    ?missing=0). Run once after enabling embeddings, or after switching
    backends (DELETE FROM event_embeddings first). Synchronous — returns
    after the requested batch is written."""
    limit = int(request.args.get("limit") or 0)         # 0 = all
    only_missing = request.args.get("missing") != "0"
    with _db_lock, _db() as conn:
        if only_missing:
            q = ("SELECT e.id, e.label FROM events e "
                 "LEFT JOIN event_embeddings v ON v.event_id = e.id "
                 "WHERE v.event_id IS NULL ORDER BY e.id")
        else:
            q = "SELECT id, label FROM events ORDER BY id"
        if limit > 0: q += f" LIMIT {int(limit)}"
        rows = list(conn.execute(q))
    written = 0
    BATCH = 200
    for i in range(0, len(rows), BATCH):
        written += _embed_event_rows(rows[i:i+BATCH])
    with _db_lock, _db() as conn:
        total = conn.execute(
            "SELECT COUNT(*) FROM event_embeddings").fetchone()[0]
        missing = conn.execute(
            "SELECT COUNT(*) FROM events e LEFT JOIN event_embeddings v "
            "ON v.event_id=e.id WHERE v.event_id IS NULL").fetchone()[0]
    return jsonify({"ok": True, "embeddedNow": written, "totalCached": total,
                    "stillMissing": missing,
                    "backend": EMBED_BACKEND, "model": EMBED_MODEL,
                    "stUnavailable": _embed_st_unavailable})


@app.get("/api/embed/status")
def api_embed_status():
    with _db_lock, _db() as conn:
        total = conn.execute(
            "SELECT COUNT(*) FROM event_embeddings").fetchone()[0]
        events = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
    return jsonify({
        "backend": EMBED_BACKEND, "model": EMBED_MODEL,
        "stUnavailable": _embed_st_unavailable,
        "embeddedEvents": total, "totalEvents": events,
        "missing": events - total,
        "kicker": _embed_kicker_state,
    })


@app.get("/api/causal/retrieve")
def api_causal_retrieve():
    """Find plausible causal-cause candidates for `event_id` by cosine
    similarity over event embeddings, restricted to events BEFORE the
    target within the last `days` days (default 180).

    Params: event_id (required), k (top-K, default 30, max 100),
            days (window, default 180, max 730),
            min_score (cosine cutoff, default 0).

    This is the cheap pre-filter before /api/causal/verify_event — instead
    of asking the LLM about every event in a 6-month window (~thousands),
    ask only about the K semantically nearest ones."""
    try:
        event_id = int(request.args.get("event_id"))
    except (TypeError, ValueError):
        return jsonify({"error": "event_id required"}), 400
    k         = max(1, min(100, int(request.args.get("k") or 30)))
    days      = max(7, min(730, int(request.args.get("days") or 180)))
    min_score = float(request.args.get("min_score") or 0.0)

    with _db_lock, _db() as conn:
        ev = conn.execute(
            "SELECT id, date, label, src FROM events WHERE id=?",
            (event_id,)).fetchone()
        if not ev:
            return jsonify({"error": "event not found"}), 404
        v_row = conn.execute(
            "SELECT vec FROM event_embeddings WHERE event_id=?",
            (event_id,)).fetchone()
    if v_row:
        target = _unpack_vec(v_row["vec"])
    else:
        target, label = _embed_text_one(ev["label"] or "")
        with _db_lock, _db() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO event_embeddings
                   (event_id, model, dim, vec) VALUES (?,?,?,?)""",
                (event_id, label, len(target), _pack_vec(target)))
        global _embed_vocab_dirty
        _embed_vocab_dirty = True

    effect_date = ev["date"]
    floor = (dt.date.fromisoformat(effect_date)
             - dt.timedelta(days=days)).isoformat()

    ids, vecs, dates = _embed_load_vocab()
    scored = []
    for cid, cv, cd in zip(ids, vecs, dates):
        if cid == event_id:        continue
        if not cd or cd >= effect_date: continue   # must strictly precede
        if cd < floor:             continue        # outside window
        s = _cosine(target, cv)
        if s < min_score:          continue
        scored.append((s, cid, cd))
    scored.sort(reverse=True)
    top = scored[:k]

    out = []
    if top:
        with _db_lock, _db() as conn:
            id_list = ",".join(str(t[1]) for t in top)
            label_for = {r["id"]: r for r in conn.execute(
                f"SELECT id, label, src FROM events WHERE id IN ({id_list})")}
        for s, cid, cd in top:
            r = label_for.get(cid)
            out.append({
                "cause_id": cid, "date": cd,
                "label": r["label"] if r else "",
                "src":   r["src"]   if r else "",
                "score": round(float(s), 4),
            })
    return jsonify({
        "effect_id": event_id, "effect_date": effect_date,
        "effect_label": ev["label"],
        "windowDays": days, "candidates": out,
        "vocabSize": len(ids),
        "backend": EMBED_BACKEND, "model": EMBED_MODEL,
    })


# ---------------------------------------------------------------------------
# Topic clustering layer (fuzzy / soft)
# ---------------------------------------------------------------------------
# Discovered automatically from event_embeddings. K-means picks K centroids;
# each event then gets assigned to its top-N nearest centroids whose cosine
# is above a threshold — so one event can belong to MULTIPLE clusters
# (e.g. "OpenAI layoffs" ∈ {AI industry, job displacement}).
#
# Naming: if LLM_ENABLED, Qwen3 names each cluster from 10 sampled
# headlines; otherwise we fall back to the top-frequency tokens in the
# cluster members so the cluster still has a meaningful label.
_cluster_lock = threading.Lock()


def _cluster_kmeans(vecs, k, iters=20, seed=42):
    """Pure-numpy spherical K-means over L2-normalized vectors. Vectors
    are normalized → dot product == cosine, so we can just argmax dots.
    Returns (centroids array (k,d), assignment array (n,))."""
    import numpy as np
    rng = np.random.default_rng(seed)
    n, d = vecs.shape
    # Initialise by sampling k distinct rows
    idx = rng.choice(n, size=min(k, n), replace=False)
    centroids = vecs[idx].copy()
    if centroids.shape[0] < k:
        # Pad with tiny perturbations of existing centroids
        pad = centroids[:k - centroids.shape[0]] + rng.normal(0, 1e-3,
                size=(k - centroids.shape[0], d)).astype("float32")
        centroids = np.vstack([centroids, pad])
    for _ in range(iters):
        # Assignment: argmax dot
        # vecs (n,d) · centroids.T (d,k) -> (n,k)
        scores = vecs @ centroids.T
        assign = scores.argmax(axis=1)
        # Update: mean of assigned, then L2-renormalise (spherical k-means)
        new_centroids = np.zeros_like(centroids)
        for c in range(k):
            sel = vecs[assign == c]
            if len(sel) == 0:
                # Empty cluster — reseed from a random point
                new_centroids[c] = vecs[rng.integers(0, n)]
            else:
                m = sel.mean(axis=0)
                norm = np.linalg.norm(m)
                new_centroids[c] = m / norm if norm > 0 else m
        diff = float(np.linalg.norm(new_centroids - centroids))
        centroids = new_centroids
        if diff < 1e-4: break
    return centroids, assign


def _cluster_top_tokens(labels, top_n=8):
    """Bag-of-words fallback name: most-frequent meaningful tokens across
    the cluster's labels, minus a stopword list."""
    from collections import Counter
    STOP = set("""a an the of in on at to for and or but with from by as is are
        was were be been being it its this that these those his her their
        our your my we i you he she they them us about into over after before
        more most less than then so up down out off not no can will would
        should could may might also there here who whom whose what which when
        where why how new news latest update video says said today yesterday
        tomorrow afp ap reuters bbc cnn al jazeera google""".split())
    counts = Counter()
    for lab in labels:
        for tok in re.findall(r"[A-Za-z][A-Za-z0-9-]+", (lab or "").lower()):
            if len(tok) < 3 or tok in STOP: continue
            counts[tok] += 1
    top = [t for t,_ in counts.most_common(top_n)]
    return ", ".join(top) if top else "(unnamed cluster)"


def _cluster_name_via_llm(labels, n_samples=10):
    """Ask the LLM to name a cluster from sampled headlines. Returns
    (name, description). Falls back to token-based name on any failure."""
    if not LLM_ENABLED: return None
    sample = labels[:n_samples]
    prompt = (
        "You are summarising a cluster of news events. Below are sample "
        "headlines from one cluster. Reply with ONE JSON object only:\n"
        '  {"name": "<short topic label, 2-5 words>", '
        '"description": "<one sentence>"}\n'
        "No prose, no fences. Headlines:\n"
        + "\n".join(f"  - {l[:200]}" for l in sample)
    )
    try:
        text = _llm_call(prompt, timeout=30)
    except Exception:
        return None
    m = re.search(r"\{[^{}]*\"name\"[^{}]*\}", text, re.S)
    if not m: return None
    try:
        obj = json.loads(m.group(0))
        return (str(obj.get("name") or "")[:120],
                str(obj.get("description") or "")[:400])
    except Exception:
        return None


@app.post("/api/clusters/recluster")
@app.get("/api/clusters/recluster")
def api_clusters_recluster():
    """Run K-means over event_embeddings and rebuild the clusters table.
    Params:
      k         (default 60): number of clusters
      top_n     (default 3):  each event gets assigned to top-N nearest
                              centroids whose cosine ≥ threshold
      threshold (default 0.20)
      sample_for_naming (default 12)
      iters     (default 20)

    Synchronous. Wipes existing clusters + event_clusters first. Returns
    summary stats."""
    try:
        import numpy as np
    except ImportError:
        return jsonify({"error": "numpy required"}), 500
    k         = max(2,  min(500, int(request.args.get("k") or 60)))
    top_n     = max(1,  min(5,   int(request.args.get("top_n") or 3)))
    threshold = float(request.args.get("threshold") or 0.20)
    iters     = max(5,  min(50,  int(request.args.get("iters") or 20)))
    name_sample = max(4, min(40, int(request.args.get("sample_for_naming")
                                      or 12)))

    # Load all embeddings
    with _cluster_lock, _db_lock, _db() as conn:
        rows = list(conn.execute(
            "SELECT event_id, vec, dim FROM event_embeddings"))
    if not rows:
        return jsonify({"error": "no embeddings — run /api/embed/backfill first"}), 400
    dim = rows[0]["dim"]
    n = len(rows)
    arr = np.zeros((n, dim), dtype="float32")
    ids = []
    import struct
    for i, r in enumerate(rows):
        ids.append(r["event_id"])
        arr[i] = struct.unpack(f"{dim}f", r["vec"])
    # Defensive renormalise in case any rows weren't normalized.
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    arr = arr / norms

    t0 = time.time()
    centroids, _assign = _cluster_kmeans(arr, k, iters=iters)
    kmeans_secs = time.time() - t0

    # Fuzzy membership: for each event, top-N centroids whose cosine ≥ thr
    scores = arr @ centroids.T            # (n, k)
    # Pull labels for naming
    with _db_lock, _db() as conn:
        ev_label = {r["id"]: r["label"] for r in conn.execute(
            f"SELECT id, label FROM events WHERE id IN "
            f"({','.join(str(i) for i in ids)})")} if ids else {}

    # Pick representative headlines per cluster (top members by cosine to
    # centroid) for naming
    name_for = {}
    for c in range(k):
        col = scores[:, c]
        # Top members; only those above threshold so noise doesn't leak in
        order = np.argsort(-col)
        picks = [ids[i] for i in order if col[i] >= threshold][:name_sample]
        labels = [ev_label.get(i, "") for i in picks]
        if not labels:
            labels = [ev_label.get(ids[order[0]], "")]
        name = None; desc = ""
        if LLM_ENABLED:
            res = _cluster_name_via_llm(labels, n_samples=name_sample)
            if res: name, desc = res
        if not name:
            name = _cluster_top_tokens(labels)
            desc = f"top tokens across {len(labels)} sampled member headlines"
        name_for[c] = (name, desc)

    # Persist
    with _cluster_lock, _db_lock, _db() as conn:
        conn.execute("DELETE FROM event_clusters")
        conn.execute("DELETE FROM clusters")
        cluster_db_ids = []
        for c in range(k):
            name, desc = name_for[c]
            blob = centroids[c].astype("float32").tobytes()
            cur = conn.execute(
                """INSERT INTO clusters
                   (name, description, embed_model, dim, centroid, size)
                   VALUES (?,?,?,?,?,0)""",
                (name, desc, f"{EMBED_BACKEND}:{EMBED_MODEL}",
                 int(centroids.shape[1]), blob))
            cluster_db_ids.append(cur.lastrowid)

        # Fuzzy membership inserts
        # For each event, get top-N indices above threshold
        # argpartition gives unsorted top — refine with argsort over slice
        top_idx = np.argpartition(-scores, top_n, axis=1)[:, :top_n]
        rows_to_insert = []
        size_counter = [0] * k
        for i in range(n):
            cand = top_idx[i]
            cand_sorted = cand[np.argsort(-scores[i, cand])]
            rank = 1
            for c in cand_sorted:
                s = float(scores[i, c])
                if s < threshold:
                    break
                rows_to_insert.append(
                    (ids[i], cluster_db_ids[c], s, rank))
                size_counter[c] += 1
                rank += 1
        conn.executemany(
            """INSERT INTO event_clusters
               (event_id, cluster_id, confidence, rank) VALUES (?,?,?,?)""",
            rows_to_insert)
        # Update sizes
        for c, sz in enumerate(size_counter):
            conn.execute("UPDATE clusters SET size=? WHERE id=?",
                         (sz, cluster_db_ids[c]))

    return jsonify({
        "ok": True,
        "k": k,
        "n_events": n,
        "memberships": len(rows_to_insert),
        "kmeans_secs": round(kmeans_secs, 2),
        "topN": top_n,
        "threshold": threshold,
        "namedByLLM": LLM_ENABLED,
        "embed_backend": EMBED_BACKEND, "embed_model": EMBED_MODEL,
    })


@app.get("/api/clusters/list")
def api_clusters_list():
    """List all clusters with size + name, sorted by size desc."""
    with _db_lock, _db() as conn:
        rows = list(conn.execute(
            "SELECT id, name, description, size, created_at "
            "FROM clusters ORDER BY size DESC, id"))
    return jsonify({
        "count": len(rows),
        "clusters": [{"id": r["id"], "name": r["name"],
                      "description": r["description"],
                      "size": r["size"], "createdAt": r["created_at"]}
                     for r in rows],
    })


@app.get("/api/clusters/event/<int:event_id>")
def api_clusters_event(event_id: int):
    """Return the clusters this event belongs to, with confidence."""
    with _db_lock, _db() as conn:
        rows = list(conn.execute(
            """SELECT c.id, c.name, c.description, c.size, ec.confidence,
                      ec.rank
               FROM event_clusters ec
               JOIN clusters c ON c.id = ec.cluster_id
               WHERE ec.event_id = ? ORDER BY ec.rank""", (event_id,)))
    return jsonify({
        "event_id": event_id,
        "memberships": [
            {"cluster_id": r["id"], "name": r["name"],
             "description": r["description"], "size": r["size"],
             "confidence": round(r["confidence"], 4), "rank": r["rank"]}
            for r in rows],
    })


@app.post("/api/causal/retrieve_bulk")
def api_causal_retrieve_bulk():
    """Batch version of /api/causal/retrieve: request body
       { event_ids: [...], k: 5, days: 180, min_score: 0.0 }
    Returns { results: { "<event_id>": [candidates] }, ... }

    Caps at 200 event_ids per call. Reads the in-memory vocab once and
    scans it for all requested events — far cheaper than N round trips."""
    payload = request.get_json(silent=True) or {}
    ids = payload.get("event_ids") or []
    if not isinstance(ids, list) or not ids:
        return jsonify({"error": "event_ids required"}), 400
    ids = [int(x) for x in ids[:200] if x]
    k         = max(1, min(30,  int(payload.get("k")         or 5)))
    days      = max(7, min(730, int(payload.get("days")      or 180)))
    min_score = float(payload.get("min_score") or 0.0)
    # `via` selects the candidate source:
    #   'embedding' (default) — full cosine scan over event_embeddings
    #   'cluster'             — restrict to events sharing any cluster
    #                           with the target (fast + topic-coherent)
    via = (payload.get("via") or "embedding").lower()
    if via not in ("embedding", "cluster"):
        via = "embedding"

    # Cluster-based retrieval: O(degree) lookup instead of O(N) cosine.
    if via == "cluster":
        return _retrieve_bulk_via_cluster(ids, k, days, min_score)

    # Load vocab once
    vocab_ids, vocab_vecs, vocab_dates = _embed_load_vocab()

    # Look up each requested event's vector and date
    with _db_lock, _db() as conn:
        id_list = ",".join(str(i) for i in ids)
        ev_rows = {r["id"]: r for r in conn.execute(
            f"SELECT id, date, label FROM events WHERE id IN ({id_list})")}
        vec_rows = {r["event_id"]: _unpack_vec(r["vec"]) for r in conn.execute(
            f"SELECT event_id, vec FROM event_embeddings "
            f"WHERE event_id IN ({id_list})")}

    out = {}
    missing_embed = []
    for eid in ids:
        ev = ev_rows.get(eid)
        if not ev: continue
        target = vec_rows.get(eid)
        if target is None:
            missing_embed.append(eid)
            target, label = _embed_text_one(ev["label"] or "")
            with _db_lock, _db() as conn:
                conn.execute(
                    """INSERT OR REPLACE INTO event_embeddings
                       (event_id, model, dim, vec) VALUES (?,?,?,?)""",
                    (eid, label, len(target), _pack_vec(target)))
            global _embed_vocab_dirty
            _embed_vocab_dirty = True
        effect_date = ev["date"]
        floor = (dt.date.fromisoformat(effect_date)
                 - dt.timedelta(days=days)).isoformat()
        scored = []
        for cid, cv, cd in zip(vocab_ids, vocab_vecs, vocab_dates):
            if cid == eid: continue
            if not cd or cd >= effect_date: continue
            if cd < floor: continue
            s = _cosine(target, cv)
            if s < min_score: continue
            scored.append((s, cid, cd))
        scored.sort(reverse=True)
        top = scored[:k]
        # Hydrate
        cands = []
        if top:
            with _db_lock, _db() as conn:
                hid_list = ",".join(str(t[1]) for t in top)
                label_for = {r["id"]: r for r in conn.execute(
                    f"SELECT id, label, src FROM events "
                    f"WHERE id IN ({hid_list})")}
            for s, cid, cd in top:
                r = label_for.get(cid)
                cands.append({"cause_id": cid, "date": cd,
                    "label": r["label"] if r else "",
                    "src":   r["src"]   if r else "",
                    "score": round(float(s), 4)})
        out[str(eid)] = cands
    return jsonify({"results": out, "windowDays": days, "k": k,
                    "vocabSize": len(vocab_ids),
                    "missingEmbeddings": missing_embed,
                    "via": "embedding",
                    "backend": EMBED_BACKEND, "model": EMBED_MODEL})


def _retrieve_bulk_via_cluster(ids, k, days, min_score):
    """Cluster-based retrieval: candidates are events that share at least
    one cluster with the target. Score = sum over shared clusters of the
    product of (target's confidence × candidate's confidence). Fast: a
    single JOIN, no O(N) scan."""
    out = {}
    with _db_lock, _db() as conn:
        for eid in ids:
            ev = conn.execute(
                "SELECT id, date, label FROM events WHERE id=?",
                (eid,)).fetchone()
            if not ev: continue
            effect_date = ev["date"]
            floor = (dt.date.fromisoformat(effect_date)
                     - dt.timedelta(days=days)).isoformat()
            rows = list(conn.execute(
                """SELECT e.id AS cid, e.date AS d, e.label AS lbl,
                          e.src AS src,
                          SUM(my.confidence * peer.confidence) AS score,
                          COUNT(DISTINCT my.cluster_id) AS shared,
                          GROUP_CONCAT(DISTINCT c.name) AS cluster_names
                   FROM event_clusters my
                   JOIN event_clusters peer
                        ON peer.cluster_id = my.cluster_id
                       AND peer.event_id != my.event_id
                   JOIN events e   ON e.id = peer.event_id
                   JOIN clusters c ON c.id = my.cluster_id
                   WHERE my.event_id = ?
                     AND e.date < ? AND e.date >= ?
                   GROUP BY e.id
                   ORDER BY score DESC
                   LIMIT ?""",
                (eid, effect_date, floor, k * 4)))
            cands = []
            for r in rows:
                s = float(r["score"] or 0)
                if s < min_score: continue
                cands.append({
                    "cause_id": r["cid"], "date": r["d"],
                    "label": r["lbl"] or "", "src": r["src"] or "",
                    "score": round(s, 4),
                    "sharedClusters": r["shared"],
                    "viaClusters": (r["cluster_names"] or "").split(",")[:3],
                })
                if len(cands) >= k: break
            out[str(eid)] = cands
    return jsonify({"results": out, "windowDays": days, "k": k, "via": "cluster"})


@app.post("/api/causal/verify_event")
@app.get("/api/causal/verify_event")
def api_causal_verify_event():
    """End-to-end: for a given `event_id`, retrieve top-K semantic
    candidates from the past `days` days, then verify them in ONE batched
    LLM call returning structured JSON. Each (cause_id, effect_id) verdict
    is cached in llm_verifications so re-calls are free.

    Params (query or JSON): event_id (required), k (default 10, max 30),
                            days (default 180).

    This replaces /api/causal/verify when you want 'find all plausible
    causes for this new event' rather than 'verify these specific pairs'."""
    payload = request.get_json(silent=True) or {}
    try:
        event_id = int(payload.get("event_id")
                       or request.args.get("event_id"))
    except (TypeError, ValueError):
        return jsonify({"error": "event_id required"}), 400
    k    = max(1, min(30, int(payload.get("k")    or request.args.get("k")    or 10)))
    days = max(7, min(730, int(payload.get("days") or request.args.get("days") or 180)))

    # Reuse the retrieve endpoint
    with app.test_request_context(
            f"/api/causal/retrieve?event_id={event_id}&k={k}&days={days}"):
        retrieval = api_causal_retrieve().get_json()
    if retrieval and retrieval.get("error"):
        return jsonify(retrieval), 404
    cands = (retrieval or {}).get("candidates") or []

    with _db_lock, _db() as conn:
        eff_row = conn.execute(
            "SELECT id, date, label FROM events WHERE id=?",
            (event_id,)).fetchone()
        cached_map = {}
        for c in cands:
            row = conn.execute(
                """SELECT verified, confidence, reason
                   FROM llm_verifications
                   WHERE cause_id=? AND effect_id=? AND model=?""",
                (c["cause_id"], event_id, LLM_MODEL)).fetchone()
            if row:
                cached_map[c["cause_id"]] = {
                    "verified":   bool(row["verified"]),
                    "confidence": row["confidence"],
                    "reason":     row["reason"]}

    results = []
    for c in cands:
        if c["cause_id"] in cached_map:
            r = cached_map[c["cause_id"]]
            results.append({
                "cause_id": c["cause_id"], "effect_id": event_id,
                "date": c["date"], "label": c["label"],
                "score": c["score"], "cached": True, **r})

    to_verify = [c for c in cands if c["cause_id"] not in cached_map]
    if to_verify and LLM_ENABLED and eff_row is not None:
        lines = [
            "You are a careful catastrophic-risk analyst. For each indexed"
            " candidate cause A below, REASON STEP-BY-STEP about whether A"
            " plausibly caused event B, then output your final verdict.",
            "",
            "Reasoning checklist for each pair:",
            "  1. Do A and B share specific actors, organizations, or regions?",
            "  2. Is there a plausible causal MECHANISM (not just correlation)?",
            "     e.g. policy → market reaction, attack → counter-attack,"
            "     event → reporting, announcement → follow-through.",
            "  3. Is the lag (days between A and B) consistent with that"
            "     mechanism's typical timescale?",
            "  4. Could B exist without A? If yes, A is at best partial."
            "  5. Are A and B the SAME underlying event reported by different"
            "     outlets? If so, mark verified=true with reason 'same event'.",
            "",
            "Be conservative. Answer NO when shared keywords alone link A and"
            " B, or when the chain of causation is too speculative.",
        ]
        # Inject grounded patterns. Preferred source: MAVEN-ERE pattern bank
        # (24k labeled causal pairs from Wang et al., EMNLP 2022), retrieved
        # per-query so the anchors are SEMANTICALLY relevant to this effect
        # (Pattern RAG, Banerjee et al. 2025) and including contrastive
        # negatives (In-Context Contrastive Learning, Liu et al. 2024).
        # Falls back to Wikidata P828 hand-curated patterns if the bank
        # hasn't been built yet.
        query_text = (eff_row["label"] or "") + " . " + " . ".join(
            (c.get("label") or "") for c in to_verify[:4])
        retrieved = _maven_retrieve(query_text, k_pos=6, k_neg=3)
        if retrieved:
            lines += [
                "",
                "KNOWN CAUSAL PATTERNS (retrieved from MAVEN-ERE, 58k",
                "expert-annotated causal pairs across 4,480 documents).",
                "Use these as concrete examples of what real cause -> effect",
                "links look like, AND what near-misses look like (the 'no'",
                "examples are event pairs in the same document that the",
                "annotators marked as NOT causally linked):",
            ]
            for p in retrieved:
                tag = "YES" if p["label"] == "yes" else " NO"
                rel = p["relation"] or ""
                lines.append(
                    f"  [{tag}] ({rel}, sim={p['score']:.2f}) "
                    f"{p['text'][:240]}")
        elif CAUSAL_PATTERNS:
            lines += [
                "",
                "KNOWN CAUSAL PATTERNS (from Wikidata P828, validated by",
                "historians/editors — use these as your reference for what a",
                "real cause->effect mechanism looks like):",
            ]
            for p in CAUSAL_PATTERNS[:25]:
                lines.append(f"  - {p['mechanism'][:200]}")
        lines += [
            "",
            f"B (effect, {eff_row['date']}): {eff_row['label']}",
            "",
            "Candidate causes:",
        ]
        for i, c in enumerate(to_verify):
            lines.append(
                f"  [{i}] {c['date']} | sim={c['score']:.2f} | "
                f"{(c['label'] or '')[:220]}")
        lines += [
            "",
            "After you have thought through ALL pairs, output ONE JSON array,"
            " in input order, one object per index:",
            '  [{"i":0,"verified":true|false,"confidence":0.0-1.0,'
            '"reason":"<one sentence summary of your reasoning>"}, ...]',
            "Output the JSON array LAST, with no prose after it.",
        ]
        prompt = "\n".join(lines)
        text = ""
        thinking = ""
        try:
            # think=True engages Qwen3's reasoning chain — slower (~10-30s per
            # batched call of 4 pairs) but produces far better discrimination
            # between same-event duplicates, real cross-topic chains, and
            # spurious correlations.
            text, thinking = _llm_call(prompt, timeout=180,
                                        think=True, num_predict=4096,
                                        return_thinking=True)
        except Exception as e:
            app.logger.warning("verify_event LLM call failed: %s", e)
        def _parse_verdicts(s):
            if not s: return None
            m = re.search(r"\[\s*\{.*\}\s*\]", s, re.S)
            if not m: return None
            try:
                v = json.loads(m.group(0))
                return v if isinstance(v, list) else None
            except Exception:
                return None

        parsed = _parse_verdicts(text)
        # Fallback: think=True can loop and burn the whole token budget on the
        # reasoning chain, leaving no final JSON array (observed on 6-candidate
        # batches). Retry once WITHOUT thinking to force a direct, parseable
        # answer — the reasoning trace from the first call is still persisted.
        if parsed is None:
            app.logger.warning("verify_event: no JSON from think call "
                               "(event %s); retrying with think=False", event_id)
            try:
                text2 = _llm_call(
                    prompt + "\n\nOutput ONLY the JSON array now, nothing else.",
                    timeout=120, think=False, num_predict=1024)
                if isinstance(text2, tuple): text2 = text2[0]
                parsed = _parse_verdicts(text2)
            except Exception as e:
                app.logger.warning("verify_event fallback failed: %s", e)
        if not isinstance(parsed, list):
            parsed = []
        by_idx = {}
        for p in parsed:
            if isinstance(p, dict):
                try: by_idx[int(p.get("i", -1))] = p
                except Exception: pass

        with _db_lock, _db() as conn:
            # Persist the reasoning trace once per (effect_id, model) — all
            # per-pair verdicts in this batch share it.
            if thinking:
                conn.execute(
                    """INSERT OR REPLACE INTO llm_thinking_traces
                       (effect_id, model, thinking, pair_count)
                       VALUES (?,?,?,?)""",
                    (event_id, LLM_MODEL, thinking[:20000], len(to_verify)))
            for i, c in enumerate(to_verify):
                p = by_idx.get(i) or {}
                verified = bool(p.get("verified"))
                try:
                    conf = (float(p["confidence"])
                            if p.get("confidence") is not None else None)
                except Exception:
                    conf = None
                reason = str(p.get("reason") or "")[:500]
                if not p:
                    reason = "LLM did not return a verdict for this index"
                conn.execute(
                    """INSERT OR REPLACE INTO llm_verifications
                       (cause_id, effect_id, rule, verified, confidence,
                        reason, model)
                       VALUES (?,?,?,?,?,?,?)""",
                    (c["cause_id"], event_id, None,
                     1 if verified else 0, conf, reason, LLM_MODEL))
                results.append({
                    "cause_id": c["cause_id"], "effect_id": event_id,
                    "date": c["date"], "label": c["label"],
                    "score": c["score"], "cached": False,
                    "verified": verified, "confidence": conf,
                    "reason": reason})
    else:
        for c in to_verify:
            results.append({
                "cause_id": c["cause_id"], "effect_id": event_id,
                "date": c["date"], "label": c["label"],
                "score": c["score"], "cached": False,
                "status": ("llm-disabled" if not LLM_ENABLED
                            else "no-candidates")})

    return jsonify({
        "effect_id":  event_id,
        "effectDate": eff_row["date"]  if eff_row else None,
        "effectLabel":eff_row["label"] if eff_row else None,
        "candidatesScanned": len(cands),
        "verifiedNow":       len(to_verify) if LLM_ENABLED else 0,
        "results":     results,
        "thinking":    thinking if (LLM_ENABLED and to_verify) else "",
        "llm_enabled": LLM_ENABLED, "model": LLM_MODEL,
        "embed_backend": EMBED_BACKEND, "embed_model": EMBED_MODEL,
    })


@app.get("/api/causal/thinking/<int:event_id>")
def api_causal_thinking(event_id: int):
    """Return Qwen3's reasoning trace from the most recent verify_event call
    for this effect. One trace per (event_id, model)."""
    with _db_lock, _db() as conn:
        r = conn.execute(
            """SELECT effect_id, model, thinking, pair_count, computed_at
               FROM llm_thinking_traces
               WHERE effect_id=? ORDER BY computed_at DESC LIMIT 1""",
            (event_id,)).fetchone()
    if not r:
        return jsonify({"event_id": event_id, "thinking": None,
                        "note": "no trace cached — run verify_event first"})
    return jsonify({
        "event_id":   event_id,
        "model":      r["model"],
        "thinking":   r["thinking"],
        "pair_count": r["pair_count"],
        "computed_at":r["computed_at"],
    })


@app.post("/api/llm/explain")
@app.get("/api/llm/explain")
def api_llm_explain():
    """For a given event_id, ask the configured LLM to write a 2-3 sentence
    narrative connecting the event to its rule-detected causal ancestors.
    Returns the prompt sent so the caller can audit it."""
    if not LLM_ENABLED:
        return jsonify({
            "error": "LLM disabled",
            "hint": "Set LLM_ENABLED=1 (and LLM_URL / LLM_MODEL / LLM_API_KEY"
                    " / LLM_FORMAT if not using local Ollama defaults).",
        }), 503
    try:
        event_id = int(request.args.get("event_id")
                       or (request.json or {}).get("event_id"))
    except (TypeError, ValueError):
        return jsonify({"error": "event_id required"}), 400

    # Cached?
    with _llm_lock:
        cached = _llm_cache.get(event_id)
        if cached:
            return jsonify(cached)

    with _db_lock, _db() as conn:
        ev = conn.execute(
            "SELECT id, date, label, src, impact_json FROM events WHERE id=?",
            (event_id,)).fetchone()
        if not ev:
            return jsonify({"error": "event not found"}), 404
        causes = list(conn.execute(
            """SELECT e.date, e.label, cl.rule, cl.lag_days, cl.note
               FROM causal_links cl JOIN events e ON cl.cause_id = e.id
               WHERE cl.effect_id = ? ORDER BY cl.lag_days LIMIT 8""",
            (event_id,)))
        caused = list(conn.execute(
            """SELECT e.date, e.label, cl.rule, cl.lag_days
               FROM causal_links cl JOIN events e ON cl.effect_id = e.id
               WHERE cl.cause_id = ? ORDER BY cl.lag_days LIMIT 5""",
            (event_id,)))

    impact = json.loads(ev["impact_json"] or "{}")
    prompt = (
        "You are a careful catastrophic-risk analyst. Read the EVENT and the "
        "list of PRIOR-EVENTS (which a rule-based system detected as possible "
        "causes via regex+lag windows). Write a concise narrative (3-5 "
        "sentences) explaining the most plausible causal connection from the "
        "prior events to this event, naming SPECIFIC mechanisms where "
        "possible. Be conservative: distinguish 'caused' from 'correlated' "
        "or 'unrelated'. Do NOT invent facts beyond what is in the inputs.\n\n"
        f"EVENT (date {ev['date']}):\n  {ev['label']}\n"
        f"  source: {ev['src']}\n"
        f"  rule-based impact on risk axes: "
        f"{', '.join(f'{k}:{v:+.2f}' for k, v in impact.items()) or 'none'}\n\n"
        "PRIOR EVENTS (matched as possible causes):\n"
        + ("\n".join(
            f"  - {c['date']} ({c['lag_days']}d before, "
            f"rule='{c['rule']}'): {c['label']}"
            for c in causes) or "  (none)")
        + "\n\nDOWNSTREAM EVENTS (this one's possible effects):\n"
        + ("\n".join(
            f"  - {c['date']} ({c['lag_days']}d after, "
            f"rule='{c['rule']}'): {c['label']}"
            for c in caused) or "  (none)")
        + "\n\nNarrative:"
    )
    try:
        text = _llm_call(prompt)
    except Exception as e:
        return jsonify({"error": f"LLM call failed: {e}",
                        "url": LLM_URL, "model": LLM_MODEL,
                        "prompt": prompt}), 502
    payload = {
        "event_id": event_id,
        "model": LLM_MODEL,
        "format": LLM_FORMAT,
        "prompt": prompt,
        "narrative": text,
        "note": ("AI-generated narrative — the rule-based causal chain above "
                 "is the ground truth. Verify any specific claim before "
                 "citing."),
    }
    with _llm_lock:
        _llm_cache[event_id] = payload
    return jsonify(payload)


@app.post("/api/causal/verify")
def api_causal_verify():
    """Batch-verify candidate causal links via the LLM.

    Request body: { pairs: [{cause_id, effect_id}, ...] }
    Response:     { results: [{cause_id, effect_id, verified, confidence,
                               reason, model, cached}, ...] }

    Each (cause_id, effect_id, model) is cached in llm_verifications so
    repeated calls are free. If the LLM backend isn't enabled, returns the
    cached rows only and notes status='disabled' on the un-cached ones."""
    payload = request.get_json(silent=True) or {}
    pairs = payload.get("pairs") or []
    if not isinstance(pairs, list) or not pairs:
        return jsonify({"error": "pairs required"}), 400
    pairs = pairs[:50]                           # cap per request
    out = []
    # First sweep: return whatever is cached for the current model. Then
    # iterate over uncached pairs and (optionally) call the LLM.
    with _db_lock, _db() as conn:
        # Hydrate event labels + dates + rule for each requested pair.
        ev_cache = {}
        for p in pairs:
            for k in ("cause_id", "effect_id"):
                eid = p.get(k)
                if eid in ev_cache: continue
                row = conn.execute(
                    "SELECT id, date, label FROM events WHERE id=?",
                    (eid,)).fetchone()
                ev_cache[eid] = row
        # Lookup existing rule labels for context
        rule_for = {}
        for p in pairs:
            r = conn.execute(
                "SELECT rule FROM causal_links WHERE cause_id=? AND effect_id=? LIMIT 1",
                (p.get("cause_id"), p.get("effect_id"))).fetchone()
            if r: rule_for[(p["cause_id"], p["effect_id"])] = r["rule"]
        # Check cache
        for p in pairs:
            row = conn.execute(
                """SELECT verified, confidence, reason, model, computed_at
                   FROM llm_verifications
                   WHERE cause_id=? AND effect_id=? AND model=?""",
                (p["cause_id"], p["effect_id"], LLM_MODEL)).fetchone()
            if row:
                out.append({
                    "cause_id": p["cause_id"], "effect_id": p["effect_id"],
                    "rule": rule_for.get((p["cause_id"], p["effect_id"])),
                    "verified": bool(row["verified"]),
                    "confidence": row["confidence"], "reason": row["reason"],
                    "model": row["model"], "cached": True,
                })
            else:
                out.append({
                    "cause_id": p["cause_id"], "effect_id": p["effect_id"],
                    "rule": rule_for.get((p["cause_id"], p["effect_id"])),
                    "_pending": True,
                })
    # Sweep 2: call LLM on uncached ones (if enabled).
    if LLM_ENABLED:
        for r in out:
            if not r.get("_pending"): continue
            ce = ev_cache.get(r["cause_id"])
            ee = ev_cache.get(r["effect_id"])
            if not ce or not ee:
                r["verified"] = False; r["reason"] = "missing event"
                r.pop("_pending", None); continue
            prompt = (
                "Decide if event A plausibly caused event B. Be conservative: "
                "if the events share no actors, region, or topic, answer NO. "
                "If A is a clear necessary or sufficient precursor of B, "
                "answer YES. Reply in ONE line of the format:\n"
                "  ANSWER: YES|NO  CONFIDENCE: 0.0-1.0  REASON: <one sentence>\n\n"
                f"A (cause, date {ce['date']}): {ce['label']}\n"
                f"B (effect, date {ee['date']}, "
                f"matched rule '{r.get('rule') or '?'}'): {ee['label']}\n\n"
                "Your one-line answer:"
            )
            try:
                text = _llm_call(prompt, timeout=30)
            except Exception as e:
                r["verified"] = False; r["reason"] = f"LLM error: {e}"
                r.pop("_pending", None); continue
            # Parse "ANSWER: YES|NO  CONFIDENCE: 0.x  REASON: ..."
            m_ans = re.search(r"ANSWER\s*:\s*(YES|NO)", text, re.I)
            m_conf = re.search(r"CONFIDENCE\s*:\s*([0-9.]+)", text, re.I)
            m_reason = re.search(r"REASON\s*:\s*(.+)$", text, re.I | re.S)
            verified = bool(m_ans and m_ans.group(1).upper() == "YES")
            confidence = float(m_conf.group(1)) if m_conf else None
            reason = (m_reason.group(1).strip() if m_reason else text)[:500]
            with _db_lock, _db() as conn:
                conn.execute(
                    """INSERT OR REPLACE INTO llm_verifications
                       (cause_id, effect_id, rule, verified, confidence,
                        reason, model)
                       VALUES (?,?,?,?,?,?,?)""",
                    (r["cause_id"], r["effect_id"], r.get("rule"),
                     1 if verified else 0, confidence, reason, LLM_MODEL))
            r.update({
                "verified": verified, "confidence": confidence,
                "reason": reason, "model": LLM_MODEL, "cached": False,
            })
            r.pop("_pending", None)
    else:
        for r in out:
            if r.get("_pending"):
                r["status"] = "llm-disabled"
                r.pop("_pending", None)
    return jsonify({"results": out, "llm_enabled": LLM_ENABLED,
                    "model": LLM_MODEL})


@app.get("/api/llm/status")
def api_llm_status():
    return jsonify({
        "enabled": LLM_ENABLED,
        "model":   LLM_MODEL,
        "url":     LLM_URL,
        "format":  LLM_FORMAT,
        "auth":    bool(LLM_API_KEY),
        "cached":  len(_llm_cache),
    })


@app.get("/api/recent")
def api_recent():
    """Lightweight feed of the most recent events for the live sidebar.
    Returns the last `hours` (default 48) of events, newest first, with the
    score-derivation reasoning attached so the sidebar can show it."""
    hours = max(1, min(720, int(request.args.get("hours") or 48)))
    limit = max(5, min(500, int(request.args.get("limit") or 80)))
    cutoff_iso = (dt.datetime.now(dt.timezone.utc)
                  - dt.timedelta(hours=hours)).isoformat()
    cutoff_date = cutoff_iso[:10]
    today_iso = dt.date.today().isoformat()
    with _db_lock, _db() as conn:
        rows = list(conn.execute(
            """SELECT id, date, at, label, src, url, category,
                      impact_json, indicator
               FROM events
               WHERE date >= ? AND date <= ?
               ORDER BY COALESCE(at, date || 'T12:00:00Z') DESC,
                        id DESC
               LIMIT ?""", (cutoff_date, today_iso, limit)))
    out = []
    for r in rows:
        out.append({
            "id":     r["id"],
            "date":   r["date"],
            "at":     r["at"],
            "label":  r["label"],
            "src":    r["src"],
            "url":    r["url"],
            "category": r["category"],
            "impact": json.loads(r["impact_json"] or "{}"),
            "indicator": r["indicator"],
        })
    return jsonify({
        "generated": dt.datetime.now(dt.timezone.utc).isoformat(),
        "hours": hours,
        "count": len(out),
        "events": out,
    })


@app.get("/api/brier")
def api_brier():
    """Brier-score log inspector (Good-Judgment style rule evaluation).
    Empty until /api/brier/seed runs once we have enough ground-truth
    follow-up events. Returns aggregate Brier per rule."""
    with _db_lock, _db() as conn:
        rows = list(conn.execute(
            "SELECT rule, COUNT(*) n, AVG(brier) mean_brier "
            "FROM brier_log WHERE brier IS NOT NULL GROUP BY rule"))
    return jsonify({
        "note": ("Good-Judgment Brier-score log per rule. Lower is better. "
                 "Populated by /api/brier/seed (not yet implemented in this "
                 "build — table is ready for it)."),
        "perRule": [{"rule": r["rule"], "n": r["n"],
                     "meanBrier": r["mean_brier"]} for r in rows],
    })


@app.post("/api/indicator/backfill")
@app.get("/api/indicator/backfill")
def api_indicator_backfill():
    """Re-run indicator_tag() over every event in the DB. Useful after
    editing INDICATOR_PATTERNS — events ingested before the change get
    their flag set without a full re-fetch."""
    updated = 0
    with _db_lock, _db() as conn:
        for r in list(conn.execute("SELECT id, label FROM events")):
            new = loader.indicator_tag(r["label"] or "")
            cur = conn.execute(
                "SELECT indicator FROM events WHERE id=?", (r["id"],)
            ).fetchone()
            if (cur["indicator"] or None) != new:
                conn.execute("UPDATE events SET indicator=? WHERE id=?",
                             (new, r["id"]))
                updated += 1
    return jsonify({"ok": True, "updated": updated})


@app.post("/api/rescore")
@app.get("/api/rescore")
def api_rescore():
    """Re-run score_event() over every label currently in the DB and update
    impact_json in place. Use this once after the scoring rules change so
    historical context events get their new multi-index contributions."""
    updated = 0
    skipped = 0
    with _db_lock, _db() as conn:
        rows = conn.execute(
            "SELECT id, label, src, impact_json FROM events").fetchall()
        for r in rows:
            text = r["label"] or ""
            new_impact, reasoning = loader.score_event_with_reasoning(
                text, src=r["src"])
            new_impact_json = json.dumps(new_impact, separators=(",", ":"))
            new_reasoning_json = json.dumps(reasoning, separators=(",", ":"))
            if new_impact_json == r["impact_json"]:
                # still refresh reasoning since rule list may have grown.
                conn.execute(
                    "UPDATE events SET reasoning_json=? WHERE id=?",
                    (new_reasoning_json, r["id"]))
                skipped += 1
                continue
            conn.execute(
                "UPDATE events SET impact_json=?, reasoning_json=? WHERE id=?",
                (new_impact_json, new_reasoning_json, r["id"]))
            updated += 1
    return jsonify({"updated": updated, "unchanged": skipped})


# ---------------------------------------------------------------------------
# Startup background warm-up: pull Wikipedia + RSS into the DB immediately
# so the first user request hits a populated chart instead of an empty one.
# Skipped if WARMUP_DISABLED env var is set.
# ---------------------------------------------------------------------------
_warmup_thread = None
_warmup_state = {"running": False, "started_at": None,
                 "finished_at": None, "new_rows": 0, "error": None}


def _warmup():
    _warmup_state["running"] = True
    _warmup_state["started_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
    try:
        fetched: list[dict] = []
        # Light-weight historical pulls first (free, no key, fast). Wikipedia
        # is slow per day, so we kick it off later — partial results still
        # land via _db_upsert at the end.
        if AIID_GITHUB_ENABLED:
            try:
                app.logger.info("Warmup: AI Incident Database...")
                fetched += loader.fetch_aiid_github()
            except Exception as e:
                app.logger.warning("Warmup AIID failed: %s", e)
        if METACULUS_ENABLED:
            try:
                app.logger.info("Warmup: Metaculus...")
                fetched += loader.fetch_metaculus()
            except Exception as e:
                app.logger.warning("Warmup Metaculus failed: %s", e)
        if RSS_ENABLED:
            try:
                app.logger.info("Warmup: RSS feeds...")
                fetched += loader.fetch_rss_feeds()
            except Exception as e:
                app.logger.warning("Warmup RSS failed: %s", e)
        if WIKIPEDIA_ENABLED:
            # Year articles first — gives 20+ years of historical events
            # in ~20 HTTP calls. Then daily portal for the recent window.
            try:
                this_year = dt.date.today().year
                app.logger.info("Warmup: Wikipedia year articles 2006-now...")
                fetched += loader.fetch_wikipedia_year_range(2006, this_year)
            except Exception as e:
                app.logger.warning("Warmup Wikipedia years failed: %s", e)
            try:
                app.logger.info("Warmup: Wikipedia past %d days...", WIKI_DAYS)
                fetched += loader.fetch_wikipedia_current_events(
                    days_back=WIKI_DAYS)
            except Exception as e:
                app.logger.warning("Warmup Wikipedia failed: %s", e)
        new_rows = _db_upsert(fetched)
        _warmup_state["new_rows"] = new_rows
        app.logger.info("Warmup done: %d new rows inserted", new_rows)
    except Exception as e:
        _warmup_state["error"] = str(e)
        app.logger.exception("Warmup crashed: %s", e)
    finally:
        _warmup_state["finished_at"] = (
            dt.datetime.now(dt.timezone.utc).isoformat())
        _warmup_state["running"] = False


@app.get("/api/warmup")
def api_warmup():
    """Inspect the background warm-up state."""
    return jsonify(_warmup_state)


@app.post("/api/causal/rebuild")
@app.get("/api/causal/rebuild")
def api_causal_rebuild():
    """Recompute every (cause → effect) link by running CAUSAL_RULES across
    the DB. Replaces the entire causal_links table. Honest framing: these
    are heuristic regex+lag matches, NOT validated causation, and they are
    NOT copied from any external causal dataset (Wikipedia, GDELT CAMEO,
    etc.). Edit CAUSAL_RULES in build_risk_events.py and call this again."""
    year_floor_q = request.args.get("yearFloor")
    year_floor = int(year_floor_q) if year_floor_q else None
    # Pull just (id, date, label) — that's all the rules need.
    with _db_lock, _db() as conn:
        rows = list(conn.execute(
            "SELECT id, date, label FROM events ORDER BY date"))
    db_events = [{"date": r["date"], "label": r["label"]} for r in rows]
    db_ids = [r["id"] for r in rows]
    links = loader.build_causal_links(db_events, year_floor=year_floor)
    n_rules_active = len({l["rule"] for l in links})
    with _db_lock, _db() as conn:
        conn.execute("DELETE FROM causal_links")
        conn.executemany(
            "INSERT OR IGNORE INTO causal_links "
            "(cause_id, effect_id, rule, lag_days, note) VALUES (?,?,?,?,?)",
            [(db_ids[l["cause_idx"]], db_ids[l["effect_idx"]],
              l["rule"], l["lag_days"], l["note"]) for l in links]
        )
        total = conn.execute(
            "SELECT COUNT(*) FROM causal_links").fetchone()[0]
    return jsonify({
        "ok": True,
        "linksInserted": total,
        "rulesMatched":  n_rules_active,
        "totalRules":    len(loader.CAUSAL_RULES),
        "yearFloor":     year_floor,
        "note": ("Heuristic causal-pattern matches. Each link is a regex+lag "
                 "rule from CAUSAL_RULES (build_risk_events.py) — transparent, "
                 "inspectable, NOT validated causation, NOT imported from any "
                 "external causal dataset."),
    })


@app.post("/api/refetch")
@app.get("/api/refetch")
def api_refetch():
    """Re-trigger the warm-up: re-pull Wikipedia + RSS and upsert into the
    DB. Skipped if a warm-up is already running."""
    global _warmup_thread
    if _warmup_state["running"]:
        return jsonify({"ok": False, "reason": "already running",
                        "state": _warmup_state})
    _warmup_thread = threading.Thread(target=_warmup, daemon=True,
                                      name="warmup-manual")
    _warmup_thread.start()
    return jsonify({"ok": True, "state": _warmup_state})


def main():
    global CSV_SPECS, AIID_JSON
    global GDELT_MONTHS, GDELT_ENABLED
    global GDELT_BROAD_MONTHS, GDELT_BROAD_ENABLED
    global WIKI_DAYS, WIKIPEDIA_ENABLED
    global RSS_ENABLED
    global AIID_GITHUB_ENABLED, METACULUS_ENABLED
    ap = argparse.ArgumentParser(description=__doc__,
            formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--no-gdelt", action="store_true",
                    help="disable the AI-risk keyword GDELT fetch")
    ap.add_argument("--no-gdelt-broad", action="store_true",
                    help="disable the broad thematic GDELT fetch")
    ap.add_argument("--no-wikipedia", action="store_true",
                    help="disable Wikipedia 'In the news' daily current events")
    ap.add_argument("--no-rss", action="store_true",
                    help="disable the RSS newswire bundle "
                         "(Reuters/AP/BBC/Al Jazeera/Google News)")
    ap.add_argument("--aiid-github", action="store_true",
                    help="opt-in: AI Incident Database GitHub pull (their "
                         "public endpoints currently 404 — leave OFF unless "
                         "you've found a working mirror)")
    ap.add_argument("--metaculus", action="store_true",
                    help="opt-in: Metaculus pull (their API now requires "
                         "authentication — leave OFF unless you've added "
                         "credentials to fetch_metaculus())")
    ap.add_argument("--gdelt-months", type=int, default=12)
    ap.add_argument("--gdelt-broad-months", type=int, default=1)
    ap.add_argument("--wiki-days", type=int, default=1825,
                    help="how many past days of Wikipedia Current Events to "
                         "backfill (default 1825 = 5 years)")
    ap.add_argument("--csv", nargs=3, action="append",
                    metavar=("FILE", "DATECOL", "TEXTCOL"),
                    help="serve a downloaded CSV dataset; repeatable")
    ap.add_argument("--aiid-json", help="path to AI Incident DB incidents.json")
    ap.add_argument("--build-only", action="store_true",
                    help="run the warmup (fetch + upsert all sources) "
                         "SYNCHRONOUSLY with progress output, then exit. "
                         "Use before starting the server so the chart has "
                         "fully-populated data on first load.")
    ap.add_argument("--no-warmup", action="store_true",
                    help="do not kick off the background warmup when the "
                         "server starts. Use after --build-only finished so "
                         "you don't re-pull the same data.")
    a = ap.parse_args()

    CSV_SPECS = [tuple(s) for s in (a.csv or [])]
    AIID_JSON = a.aiid_json
    GDELT_MONTHS = a.gdelt_months
    GDELT_BROAD_MONTHS = a.gdelt_broad_months
    WIKI_DAYS = a.wiki_days
    GDELT_ENABLED = not a.no_gdelt
    GDELT_BROAD_ENABLED = not a.no_gdelt_broad
    WIKIPEDIA_ENABLED = not a.no_wikipedia
    RSS_ENABLED = not a.no_rss
    AIID_GITHUB_ENABLED = bool(a.aiid_github)
    METACULUS_ENABLED   = bool(a.metaculus)

    print(f"\nTHEATER live server")
    print(f"  open:           http://{a.host}:{a.port}/")
    print(f"  events API:     http://{a.host}:{a.port}/api/events")
    print(f"  GDELT AI-risk:  {'on' if GDELT_ENABLED else 'OFF'}"
          f"  ({GDELT_MONTHS} months)")
    print(f"  GDELT broad:    {'on' if GDELT_BROAD_ENABLED else 'OFF'}"
          f"  ({GDELT_BROAD_MONTHS} months)")
    print(f"  Wikipedia INTN: {'on' if WIKIPEDIA_ENABLED else 'OFF'}"
          f"  (past {WIKI_DAYS} days)")
    print(f"  RSS newswires:  {'on' if RSS_ENABLED else 'OFF'}"
          f"  (Reuters/AP/BBC/Al Jazeera/Google News)")
    print(f"  AIID GitHub:    {'on' if AIID_GITHUB_ENABLED else 'OFF'}"
          f"  (~3000 AI incidents, 2007–present)")
    print(f"  Metaculus:      {'on' if METACULUS_ENABLED else 'OFF'}"
          f"  (resolved forecast questions)")
    print(f"  CSVs: {len(CSV_SPECS)}  | AIID local: {bool(AIID_JSON)}\n")

    # --- BUILD-ONLY mode --------------------------------------------------
    # Run the warmup synchronously with live progress, then exit. After
    # this finishes, restart the server (without --build-only) to serve
    # the pre-populated DB.
    if a.build_only:
        print("BUILD-ONLY mode — running warmup synchronously…")
        t0 = time.time()
        # _warmup() is non-blocking-status-wise but does the work inline;
        # call it directly so we don't lose stdout.
        _warmup()
        if _warmup_state.get("error"):
            print(f"\n  warmup ERROR: {_warmup_state['error']}", file=sys.stderr)
        # Also rebuild causal links so /api/events returns them on first
        # request to a clean server.
        try:
            rows = list(_db().execute(
                "SELECT id, date, label FROM events ORDER BY date"))
            db_ev = [{"date": r["date"], "label": r["label"]} for r in rows]
            db_ids = [r["id"] for r in rows]
            links = loader.build_causal_links(db_ev)
            with _db_lock, _db() as conn:
                conn.execute("DELETE FROM causal_links")
                conn.executemany(
                    "INSERT OR IGNORE INTO causal_links "
                    "(cause_id, effect_id, rule, lag_days, note) "
                    "VALUES (?,?,?,?,?)",
                    [(db_ids[l["cause_idx"]], db_ids[l["effect_idx"]],
                      l["rule"], l["lag_days"], l["note"]) for l in links])
            print(f"  causal_links rebuilt: {len(links)} edges")
        except Exception as e:
            print(f"  causal rebuild failed: {e}", file=sys.stderr)
        stats = _db_stats()
        elapsed = time.time() - t0
        print(f"\n  done in {elapsed:.1f}s. DB now has {stats['total']} events"
              f" ({stats['indexed']} indexed, {stats['context']} context),"
              f" date range {stats['dateRange'][0]} → {stats['dateRange'][1]}.")
        print(f"\nNext step:  python3 {Path(sys.argv[0]).name} "
              f"--host {a.host} --port {a.port} --no-warmup")
        sys.exit(0)

    # --- Normal serve mode -----------------------------------------------
    if not a.no_warmup:
        global _warmup_thread
        _warmup_thread = threading.Thread(target=_warmup, daemon=True,
                                          name="warmup")
        _warmup_thread.start()
    else:
        print("(--no-warmup set: serving existing DB without fetching)")
    app.run(host=a.host, port=a.port, debug=False)


if __name__ == "__main__":
    main()

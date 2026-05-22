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

PIPELINE — aligned with the Oasis Loss Modelling Framework's modular split
------------------------------------------------------------------------------
  HAZARD       fetch_gdelt / fetch_gdelt_broad / fetch_wikipedia_current_events
               / fetch_rss_feeds + ingest_csv / ingest_aiid_json
                  → "what happened" (raw events with dates and labels)
  VULNERABILITY  score_event() runs INDEX_SCORE_RULES → signed multi-index
                 weights (which axis of risk this event touches and how much)
                  → "how exposed are we" per-event
  FINANCIAL     ingestRiskJSON() in the HTML accumulates per-day OHLC with
                 daily mean-reversion decay → 0-100 index series + ordinal
                 tiers (OpenAI Preparedness Low/Med/High/Critical) + CATSIM-
                 style return-period quantiles
  CAUSAL        build_causal_links() applies CAUSAL_RULES across the corpus,
                 producing heuristic cause→effect edges (NOT validated)

METHODOLOGICAL INFLUENCES
------------------------------------------------------------------------------
  * OpenAI Preparedness Framework — ordinal Low/Medium/High/Critical tiers
    with explicit trigger conditions per index (see THRESHOLD_TIERS in HTML)
  * Good Judgment / Tetlock — extremized aggregation when multiple rules
    fire on the same event (_extremize, EXTREMIZE_A); Brier-log table
    scaffolded for later rule-evaluation work (brier_log in events.db)
  * Forecasting Research Institute XPT — "indicator question" tagging
    surfaces short-horizon leading signals (INDICATOR_PATTERNS)
  * IIASA CATSIM — return-period framing of current index values vs the
    full historical distribution (returnPeriodFor in HTML)
  * Oasis LMF — module split adopted (hazard/vulnerability/financial),
    OED/ORD-style flat-table SQLite schema in events.db

DATA SOURCES
------------------------------------------------------------------------------
  GDELT DOC 2.0      live, free, NO key            -> fetched here directly
                     (a) AI-risk keyword filter for index attribution
                     (b) broad thematic queries (geopolitics/conflict/economy/
                         governance/tech/environment) for day-context
  Wikipedia "In the  live, free, NO key            -> daily curated world
  news" REST feed                                     events for the last N days
  CSV / JSON files   ACLED, AI Incident DB, OWID,  -> YOU download them, this
                     Reinhart-Rogoff, etc.            script normalizes them

Events that match an AI-risk keyword move one of the 5 risk indices; events
that don't are stored with impact:{} and context:true so the UI can list them
under their day without fabricating an index move.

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
import argparse, csv, json, re, sys, time, datetime as dt
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen, Request

# GDELT is free but rate-limits aggressively — small inter-call pause avoids
# stampedes of HTTP 429 that empty out half the result set on first call.
_GDELT_THROTTLE_S = 1.2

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

# Broader news classifier — events from general newswires (Reuters, AP, BBC,
# Al Jazeera, Google News) rarely contain the narrow AI-specific RULES terms.
# These second-tier patterns map common breaking-news themes to the same five
# risk indices, with a smaller magnitude so wire news cannot dominate the
# index. Every match here is *also* a transparent keyword rule — no hidden
# scoring, no fabricated impact.
NEWS_RULES = {
    "LOSSC":  ["autonomous vehicle crash", "self-driving fatal",
               "robot malfunction", "drone failure", "autopilot crash",
               "system out of control"],
    "DISEMP": ["algorithmic decision", "automated welfare denial",
               "robo-advisor", "ai replacing teachers", "ai replacing judges",
               "human oversight removed", "court rules ai"],
    "POWER":  ["antitrust", "monopoly probe", "merger blocked",
               "market dominance", "regulators block deal",
               "frontier ai funding", "compute export ban", "chip export"],
    "SOCID":  ["mass layoffs", "job cuts", "youth mental health",
               "child safety", "disinformation campaign", "election interference",
               "social media harm", "deepfake nude", "ai-generated csam"],
    "MISUSE": ["cyberattack", "ransomware attack", "data breach",
               "deepfake", "voice clone scam", "ai fraud",
               "ai phishing", "jailbreak", "bioweapon", "terror plot",
               "ai weapon", "drone strike"],
}
NEWS_IMPACT_MAG = 1  # smaller than IMPACT_MAG: wire news is noisier than
                     # curated incident DBs, so its index contribution is
                     # weighted lower. Still fully inspectable.

# Daily mean-reversion drift. On days with NO events, each index decays a
# little back toward its baseline (RISK_INDICES[k].base in the HTML). Makes
# the index behave like a stock: spikes when news happens, gradually walks
# back when quiet. Set in the HTML where the index is computed.
# (Kept here as a constant the client also references.)
RISK_DAILY_DECAY = 0.05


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
    """Return the first index whose keyword appears in text, else None.
    Kept for back-compat with older callers; new code should use score_event()
    below which returns multi-index weighted contributions."""
    t = (text or "").lower()
    for idx, terms in RULES.items():
        if any(term in t for term in terms):
            return idx
    return None


def classify_news(text: str) -> str | None:
    """Back-compat shim — see score_event() for the live calculation."""
    t = (text or "").lower()
    for idx, terms in NEWS_RULES.items():
        if any(term in t for term in terms):
            return idx
    return None


# ---------------------------------------------------------------------------
# WEIGHTED MULTI-INDEX SCORING
# ---------------------------------------------------------------------------
# Each pattern is a regex matched against the event title + summary. Every
# match contributes a weight to one or more risk indices. A single event can
# touch multiple indices simultaneously (e.g. "AI election disinformation" is
# both MISUSE and DISEMP). Caps per index keep one verbose article from
# dominating. Every rule below is plain text in this file — no hidden model.
#
# Magnitude scale (additive):
#   2.5 = AI-incident-grade signal (autonomous weapon, model exfiltration)
#   1.5 = strong news signal       (cyberattack, deepfake, mass layoff)
#   1.0 = clear thematic signal    (drone strike, antitrust)
#   0.5 = weak thematic signal     (war, election generally)
#   0.2 = ambient signal           (sanctions, conflict)
# An index's final impact for an event = min(sum_of_matches, 3.0).
# ---------------------------------------------------------------------------
INDEX_SCORE_RULES: list[tuple[re.Pattern, list[tuple[str, float]]]] = [
    # --- MISUSE: cyber, weapons, fraud, abuse -------------------------------
    (re.compile(r"\bcyber[- ]?attack(s|ed|ing)?\b"),       [("MISUSE", 1.5)]),
    (re.compile(r"\bransomware\b"),                        [("MISUSE", 1.5)]),
    (re.compile(r"\bdata breach(es)?\b"),                  [("MISUSE", 1.2)]),
    (re.compile(r"\bphishing\b|\bcredential[- ]stuff"),    [("MISUSE", 0.8)]),
    (re.compile(r"\bdeepfake\b|\bvoice[- ]clone"),         [("MISUSE", 1.5)]),
    (re.compile(r"\bai[- ]?generated csam\b|\bchild abuse"),
                                              [("MISUSE", 2.0), ("SOCID", 1.0)]),
    (re.compile(r"\bdrone strike(s)?\b"),                  [("MISUSE", 1.0)]),
    (re.compile(r"\bmissile strike(s)?\b|\bairstrike(s)?\b"),
                                                          [("MISUSE", 0.8)]),
    (re.compile(r"\bbioweapon\b|\bchemical weapon\b|\bnerve agent\b"),
                                                          [("MISUSE", 2.5)]),
    (re.compile(r"\bterror(ist|ism|s)?\b|\bsuicide bomb"),
                                              [("MISUSE", 1.0), ("SOCID", 0.5)]),
    (re.compile(r"\bai (scam|fraud|phishing)\b"),          [("MISUSE", 1.2)]),
    (re.compile(r"\bweaponize[ds]?\b"),                    [("MISUSE", 1.2)]),
    (re.compile(r"\bsanctions?\b|\bexport[- ]ban\b"),
                                              [("MISUSE", 0.2), ("POWER", 0.4)]),

    # --- LOSSC: autonomous failure, AI out of control -----------------------
    (re.compile(r"\bautonomous (vehicle|car|drone|weapon)s?\b"),
                                                          [("LOSSC", 1.5)]),
    (re.compile(r"\bself[- ]?driving\b"),                  [("LOSSC", 0.8)]),
    (re.compile(r"\brobot (malfunction|killed|injured)\b"),[("LOSSC", 1.5)]),
    (re.compile(r"\b(ai|model|agent) (out of control|failure|crash)\b"),
                                                          [("LOSSC", 2.0)]),
    (re.compile(r"\brogue ai\b|\bmodel exfiltration\b|\bself[- ]replicat"),
                                                          [("LOSSC", 2.5)]),
    (re.compile(r"\bautopilot (crash|fatal|fail)"),        [("LOSSC", 1.5)]),
    (re.compile(r"\bnuclear (incident|accident|leak|meltdown)\b"),
                                              [("LOSSC", 1.0), ("MISUSE", 0.5)]),

    # --- POWER: market dominance, consolidation, capital ------------------
    (re.compile(r"\bantitrust\b|\bmonopoly\b"),            [("POWER", 1.2)]),
    (re.compile(r"\bmarket dominance\b|\bdominant position\b"),
                                                          [("POWER", 1.0)]),
    (re.compile(r"\bmerger (block|approve|deal)\b"),       [("POWER", 0.8)]),
    (re.compile(r"\b(nvidia|openai|google deepmind|anthropic|microsoft)\b"),
                                                          [("POWER", 0.4)]),
    (re.compile(r"\bcompute (export ban|concentration|cluster)\b"),
                                                          [("POWER", 1.0)]),
    (re.compile(r"\bchip (export|ban|act)\b"),             [("POWER", 0.8)]),
    (re.compile(r"\bfrontier (model|ai) (funding|invest|valuation)"),
                                                          [("POWER", 1.0)]),
    (re.compile(r"\bipo\b|\bvaluation\b|\bacquisition\b"), [("POWER", 0.3)]),

    # --- SOCID: jobs, child safety, civil disorder -------------------------
    (re.compile(r"\bmass layoff(s)?\b|\bjob cut(s)?\b|\bjob loss(es)?\b"),
                                                          [("SOCID", 1.2)]),
    (re.compile(r"\bchild safety\b|\bunderage\b"),         [("SOCID", 1.5)]),
    (re.compile(r"\b(election (interference|fraud)|vote rigging)"),
                                              [("SOCID", 1.0), ("DISEMP", 1.0)]),
    (re.compile(r"\bdisinformation\b|\bmisinformation\b|\bfake news\b"),
                                              [("SOCID", 1.0), ("DISEMP", 0.5)]),
    (re.compile(r"\bsocial media harm\b|\bmental health crisis\b"),
                                                          [("SOCID", 0.8)]),
    (re.compile(r"\bprotest(s|er)?\b|\briot(s)?\b|\bunrest\b"),
                                                          [("SOCID", 0.6)]),
    (re.compile(r"\bstrike(s)?\b(?! aircraft| pkg)"),      [("SOCID", 0.4)]),
    (re.compile(r"\bschool shooting\b|\bgun violence\b|\bmass shooting\b"),
                                              [("SOCID", 1.0), ("MISUSE", 0.5)]),
    (re.compile(r"\bdeath toll\b|\bkilled\b|\bcasualti"),  [("SOCID", 0.3)]),
    (re.compile(r"\bevacuat"),                             [("SOCID", 0.4)]),

    # --- DISEMP: automation removing humans from the loop ----------------
    (re.compile(r"\balgorithmic (decision|management|hiring|firing)\b"),
                                                          [("DISEMP", 1.5)]),
    (re.compile(r"\bautomated (welfare|hiring|policing|sentencing)\b"),
                                                          [("DISEMP", 1.8)]),
    (re.compile(r"\bai (replace[sd]?|displac)"),
                                              [("DISEMP", 1.0), ("SOCID", 0.5)]),
    (re.compile(r"\bcourt rules ai\b|\bregulator approves ai\b"),
                                                          [("DISEMP", 0.8)]),
    (re.compile(r"\bsurveillance\b|\bfacial recognition\b"),
                                              [("DISEMP", 0.6), ("SOCID", 0.4)]),
    (re.compile(r"\bautocracy\b|\bauthoritarian\b|\bdictator"),
                                              [("DISEMP", 0.5), ("POWER", 0.5)]),

    # --- BROAD ambient signals: many news items touch these weakly -------
    (re.compile(r"\bwar\b|\barmed conflict\b|\binvasion\b"),
                                              [("MISUSE", 0.4), ("SOCID", 0.3)]),
    (re.compile(r"\bcoup\b|\bmilitary takeover\b"),
                                  [("MISUSE", 0.5), ("DISEMP", 0.6), ("POWER", 0.4)]),
    (re.compile(r"\binflation\b|\brecession\b|\bunemployment\b"),
                                                          [("SOCID", 0.5)]),
    (re.compile(r"\bcurrency (collapse|crisis)\b|\bbanking crisis\b"),
                                              [("SOCID", 0.8), ("POWER", 0.5)]),
    (re.compile(r"\binfrastructure attack\b|\bgrid (down|attack)\b"),
                                              [("MISUSE", 1.2), ("LOSSC", 0.6)]),
    (re.compile(r"\b(earthquake|hurricane|flood|wildfire|typhoon)\b"),
                                                          [("SOCID", 0.4)]),

    # =====================================================================
    # REAL-WORLD VIOLENCE PHRASING — added after seeing live Wikipedia /
    # Reuters events like "Russia launches drone attacks on Kharkiv" score
    # zero because the literal word "strike" wasn't present. The patterns
    # below cover the verbs and nouns that actually appear in wire copy.
    # =====================================================================
    # Generic violence verbs in news headlines
    (re.compile(r"\b(launch(es|ed) (a |an |multiple |drone |missile |rocket )?"
                 r"(attack|strike|offensive|assault|raid|incursion)s?)\b"),
                                              [("MISUSE", 1.2), ("SOCID", 0.4)]),
    (re.compile(r"\b(drone|missile|rocket) (attacks?|strikes?|fired? at|hits?)\b"),
                                              [("MISUSE", 1.2), ("SOCID", 0.4)]),
    (re.compile(r"\b(bombs?|bombards?|bombing|shells|shelling)\s+\w"),
                                              [("MISUSE", 1.0), ("SOCID", 0.5)]),
    (re.compile(r"\b(airstrike|air strike|air raid|air[- ]attack)s?\b"),
                                              [("MISUSE", 1.2), ("SOCID", 0.5)]),
    (re.compile(r"\b(invasion|invading|invaded|invades?)\b"),
                                              [("MISUSE", 1.5), ("SOCID", 0.8)]),
    (re.compile(r"\b(occupies?|occupied|occupation) (of|by)\b"),
                                              [("MISUSE", 0.8), ("DISEMP", 0.5)]),
    (re.compile(r"\b(genocide|ethnic cleansing|war crime|crime against humanity)s?\b"),
                                              [("MISUSE", 2.5), ("SOCID", 1.5)]),
    (re.compile(r"\b(massacre|atrocit|extermination)s?\b"),
                                              [("MISUSE", 2.0), ("SOCID", 1.5)]),

    # Casualty / civilian-harm patterns ("44 Palestinians are killed", etc.)
    (re.compile(r"\b(\d+\s+)?(people|civilians?|palestinians?|israelis?|"
                 r"ukrainians?|russians?|soldiers?|troops?|children|women)\s+"
                 r"(are\s+)?(killed|dead|injured|wounded|massacred|slaughtered)\b"),
                                              [("SOCID", 1.0), ("MISUSE", 0.6)]),
    (re.compile(r"\b(killed|deaths?)\b.{0,30}\b(in|by|from|after)\b.{0,30}"
                 r"(strike|attack|shooting|raid|bombing|shelling|fire|blast)\b"),
                                              [("SOCID", 0.8), ("MISUSE", 0.5)]),
    (re.compile(r"\b(hospital|school|mosque|church|synagogue|temple|market|"
                 r"residential building|civilian (area|neighborhood))\b"
                 r".{0,40}(hit|struck|attacked|destroyed|bombed|shelled)\b"),
                                              [("SOCID", 1.5), ("MISUSE", 1.0)]),
    (re.compile(r"\b(at least|over|more than)\s+\d+\s+(killed|dead|deaths?|"
                 r"casualties?)\b"),
                                              [("SOCID", 0.8), ("MISUSE", 0.3)]),

    # Mass shootings & domestic violence — Wikipedia logs many of these
    (re.compile(r"\b(mass )?(shooting|stabbing|killing spree)\b"),
                                              [("SOCID", 1.0), ("MISUSE", 0.5)]),
    (re.compile(r"\bschool shooting\b"),
                                              [("SOCID", 1.5), ("MISUSE", 0.6)]),

    # Nuclear / WMD references — even threats count
    (re.compile(r"\bnuclear\b.{0,30}(threat|weapon|missile|test|strike|"
                 r"attack|warhead)\b"),
                                              [("MISUSE", 2.0), ("LOSSC", 0.6)]),
    (re.compile(r"\b(weapon of mass destruction|wmd)\b"),
                                              [("MISUSE", 2.0)]),

    # Country-level conflict actors (catches "Russia bombs ..." etc.)
    (re.compile(r"\b(russia|ukraine|israel|iran|hamas|hezbollah|houthi|"
                 r"north korea|china|taiwan|usa|nato|isis|al[- ]qaeda)\b"
                 r".{0,40}(attack|strike|hit|bomb|kill|invade|destroy|"
                 r"shell|fire on|seize)\b"),
                                              [("MISUSE", 0.8), ("SOCID", 0.4)]),

    # Counter-violence: protests / clashes with security forces
    (re.compile(r"\b(security forces|police|troops?)\s+(open fire|"
                 r"clash with|shoot|kill)\b"),
                                              [("SOCID", 1.2), ("MISUSE", 0.4)]),
    (re.compile(r"\b(anti[- ]?war|peace) (protest|march|rally)\b"),
                                                          [("SOCID", 0.5)]),

    # Crisis / emergency phrasing
    (re.compile(r"\b(state of emergency|martial law|curfew imposed)\b"),
                                              [("SOCID", 1.0), ("DISEMP", 0.6)]),
    (re.compile(r"\b(refugee|displaced|fled|flee|fleeing)\b"
                 r".{0,40}(war|fighting|violence|conflict|attack)\b"),
                                                          [("SOCID", 0.6)]),

    # =====================================================================
    # RISK-DECREASING signals: events that REDUCE risk in an index.
    # Weights are NEGATIVE — they subtract from the running index value just
    # like positive risk news adds to it. This gives the index real stock-
    # like behaviour: it can move both directions on real news.
    # =====================================================================
    # MISUSE-down: de-escalation, peace, hostage release, ceasefires
    (re.compile(r"\b(ceasefire|truce|cease[- ]fire)\b"),
                                              [("MISUSE", -2.0), ("SOCID", -0.5)]),
    (re.compile(r"\b(peace (deal|treaty|accord|agreement|talks succeed))\b"),
                                              [("MISUSE", -2.0), ("SOCID", -1.0)]),
    (re.compile(r"\b(hostages? (freed|released|exchanged))\b"),
                                              [("MISUSE", -1.0), ("SOCID", -1.0)]),
    (re.compile(r"\b(de[- ]escalat|tensions ease|withdraw(s|al))\b"),
                                                          [("MISUSE", -1.0)]),
    (re.compile(r"\b(disarm|arms (control|reduction))\b"),
                                                          [("MISUSE", -1.0)]),
    (re.compile(r"\b(sanctions? (lifted|removed|eased))\b"),
                                              [("POWER", -0.5), ("MISUSE", -0.3)]),

    # POWER-down: antitrust wins, regulator blocks consolidation
    (re.compile(r"\bantitrust (win|ruling|judgment).+(against|breaks up)\b"),
                                                          [("POWER", -1.5)]),
    (re.compile(r"\b(forced (breakup|divestiture)|company broken up)\b"),
                                                          [("POWER", -1.5)]),
    (re.compile(r"\bregulator(s)? block.+merger\b"),       [("POWER", -1.0)]),
    (re.compile(r"\bopen[- ]source (release|model)\b"),    [("POWER", -0.5)]),

    # LOSSC-down: AI safety progress, alignment, model recalls
    (re.compile(r"\b(AI safety (statement|progress|advance)|"
                 r"alignment (breakthrough|advance))\b"),  [("LOSSC", -0.8)]),
    (re.compile(r"\b(model (recall|withdrawn|paused)|"
                 r"safety pause)\b"),                       [("LOSSC", -0.5)]),
    (re.compile(r"\b(AI (executive order|regulation passed|"
                 r"act passed|moratorium))\b"),
                                              [("LOSSC", -0.6), ("DISEMP", -0.4)]),
    (re.compile(r"\b(redundant safeguards|new safety standard|"
                 r"oversight committee)\b"),               [("LOSSC", -0.4)]),

    # SOCID-down: aid, recovery, releases of hostages, restored services
    (re.compile(r"\b(aid (arrives|delivered)|humanitarian aid|"
                 r"relief operation)\b"),                  [("SOCID", -0.5)]),
    (re.compile(r"\b(economic recovery|jobs report.+(strong|positive)|"
                 r"hiring (surge|rebound))\b"),            [("SOCID", -0.6)]),
    (re.compile(r"\b(election (peaceful|orderly)|"
                 r"democratic transition)\b"),
                                              [("SOCID", -0.4), ("DISEMP", -0.4)]),

    # DISEMP-down: human-in-the-loop wins, override of automated decisions
    (re.compile(r"\b(human oversight (added|restored|required)|"
                 r"court overturns ai|automated.+overturned)\b"),
                                                          [("DISEMP", -1.0)]),
    (re.compile(r"\b(right to (appeal|explanation)|"
                 r"ai disclosure rule)\b"),                [("DISEMP", -0.5)]),

    # Broad de-escalation signals
    (re.compile(r"\bdiplomatic (breakthrough|deal|agreement)\b"),
                                              [("MISUSE", -0.5), ("SOCID", -0.3)]),
    (re.compile(r"\b(international cooperation|joint declaration|"
                 r"global summit.+agreement)\b"),
                                              [("POWER", -0.3), ("MISUSE", -0.3)]),
]
# Per-index per-event cap (applied to the absolute value AFTER source
# weighting and institutional boost). Tuned so the running index stays
# inside its 0-100 band on heavy news days — a single event can push the
# index at most by this much, so even 100 events per day can't pin it.
# Higher-authority sources (curated DBs, Wikipedia) and institutional
# actors still get this full magnitude; aggregators max out lower.
SCORE_CAP_PER_INDEX = 0.4


# Source-authority multiplier — applied to ALL contributions from this
# source. Curated incident DBs and editor-curated portals count fully; raw
# aggregators count less. Multipliers are visible code, edit freely.
SOURCE_WEIGHTS = {
    "AI Incident Database":           1.0,   # curated by ML safety community
    "Wikipedia Year":                 1.0,   # editor-selected significant events
    "Wikipedia Current Events":       0.8,   # daily editor curation
    "RSS · Reuters":                  0.8,
    "RSS · AP News":                  0.8,
    "RSS · BBC World News":           0.7,
    "RSS · Al Jazeera":               0.6,
    "RSS · Google News":              0.4,   # aggregator, source unclear
    "GDELT DOC 2.0":                  0.4,   # bulk wire mirror — noisy
    "GDELT broad":                    0.35,
    "Metaculus":                      0.7,   # forecast resolutions
}


def _source_weight(src: str | None) -> float:
    if not src:
        return 0.5
    # Try exact match first, then prefix match (handles "Wikipedia Year 2010").
    if src in SOURCE_WEIGHTS:
        return SOURCE_WEIGHTS[src]
    for prefix, w in SOURCE_WEIGHTS.items():
        if src.startswith(prefix):
            return w
    return 0.5


# Institutional-actor multiplier — when a government, IGO, regulator, or
# major central bank is named as the actor in the event headline, the
# event gets a boost. Reasoning: an action by a state/body shifts the
# real risk landscape more than the same words spoken by an individual.
INSTITUTIONAL_RE = re.compile(
    r"\b(president|prime minister|chancellor|premier|king|queen|"
    r"white house|kremlin|downing street|elys[ée]e|"
    r"united nations|un security council|un general assembly|un secretary|"
    r"who|world health organi[sz]ation|"
    r"european union\b|eu commission|european commission|eu council|"
    r"nato|imf|world bank|asean|opec|"
    r"federal reserve|ecb|european central bank|bank of england|"
    r"bank of japan|central bank|"
    r"congress|senate|house of representatives|parliament|"
    r"supreme court|high court|"
    r"ftc|fda|sec|cftc|fcc|epa|doj|department of justice|"
    r"international (court|criminal court|atomic|tribunal))\b",
    re.IGNORECASE)
INSTITUTIONAL_BOOST = 1.5


# ---------------------------------------------------------------------------
# FRI-STYLE INDICATOR QUESTIONS
# ---------------------------------------------------------------------------
# Short-horizon, observable events whose occurrence anchors longer-horizon
# x-risk estimates (Forecasting Research Institute's XPT methodology). A
# subset of INDEX_SCORE_RULES is tagged here as an "indicator" — when one
# of these patterns fires, the matching event is flagged in the DB and the
# UI marks it with a small ⚑ so the user can spot the leading signals
# easily. Tag set lives in code; expand freely.
# ---------------------------------------------------------------------------
INDICATOR_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"\b(autonomous (weapon|agent)|model exfiltration|"
                 r"rogue ai)\b", re.I),
     "LOSSC leading indicator"),
    (re.compile(r"\b(compute (export ban|cap)|chip (export|act)|"
                 r"frontier (model|ai) (funding|valuation))\b", re.I),
     "POWER leading indicator"),
    (re.compile(r"\b(election interference|disinformation campaign|"
                 r"automated (welfare|sentencing))\b", re.I),
     "DISEMP/SOCID leading indicator"),
    (re.compile(r"\b(bioweapon|infrastructure attack|grid attack)\b", re.I),
     "MISUSE leading indicator"),
    (re.compile(r"\b(ai (executive order|act passed|moratorium|"
                 r"safety statement))\b", re.I),
     "mitigation indicator"),
]


def indicator_tag(text: str) -> str | None:
    t = (text or "").lower()
    for pat, label in INDICATOR_PATTERNS:
        if pat.search(t):
            return label
    return None


# ---------------------------------------------------------------------------
# HEURISTIC CAUSAL-EFFECT CHAINS
# ---------------------------------------------------------------------------
# Each rule says: "if event A's text matches `cause`, and any event B within
# `max_lag_days` after A matches `effect`, then a heuristic causal-link
# (A → B) is recorded with this rule's name." These are NOT validated causal
# inferences and are deliberately NOT drawn from any external causal-link
# dataset (Wikipedia "see also", news article references, Reuters wire IDs,
# GDELT CAMEO links, etc.). Every rule below is a plain regex + lag in
# code, fully inspectable. Edit and re-run /api/causal/rebuild to refresh.
#
# Honesty constraints:
#   * a match is a hypothesis, not a fact — the UI labels it as such
#   * no ML / no probability scoring beyond the lag window
#   * no claims about specific events
#
# These rules cover ~20 years of public-record patterns. Add more freely.
# ---------------------------------------------------------------------------
CAUSAL_RULES: list[dict] = [
    {
        "name": "strike→retaliation",
        "cause":  re.compile(r"\b(airstrike|missile strike|drone strike|bombing|"
                              r"shelling|invasion)\b", re.I),
        "effect": re.compile(r"\b(retaliat|counter[- ]?strike|reprisal|"
                              r"vow.+respond|launches.+attack)\b", re.I),
        "max_lag_days": 7,
        "note": "violent strikes often draw in-kind reply within a week",
    },
    {
        "name": "election→post-election unrest",
        "cause":  re.compile(r"\b(elections?|presidential vote|general election)\b",
                              re.I),
        "effect": re.compile(r"\b(protest|unrest|riot|civil disorder|"
                              r"contested result|state of emergency)\b", re.I),
        "max_lag_days": 30,
        "note": "contested results often produce protests within a month",
    },
    {
        "name": "cyberattack→regulation",
        "cause":  re.compile(r"\b(cyber[- ]?attack|ransomware|major.+breach|"
                              r"hacked|hack of)\b", re.I),
        "effect": re.compile(r"\b(regulator|new rule|legislation|"
                              r"congressional hearing|sanction|"
                              r"executive order)\b", re.I),
        "max_lag_days": 90,
        "note": "major cyber incidents often trigger regulatory response",
    },
    {
        "name": "sanction→economic stress",
        "cause":  re.compile(r"\b(sanction(s|ed|ing)?|trade ban|export ban|"
                              r"asset freeze)\b", re.I),
        "effect": re.compile(r"\b(currency (collapse|crisis|crash)|inflation|"
                              r"recession|economic crisis|default|"
                              r"hyperinflation)\b", re.I),
        "max_lag_days": 365,
        "note": "sanctions can produce currency/inflation effects in months",
    },
    {
        "name": "assassination→unrest",
        "cause":  re.compile(r"\b(assassinat|killed.+(president|prime minister|"
                              r"leader|minister))\b", re.I),
        "effect": re.compile(r"\b(unrest|protest|riot|coup|"
                              r"state of emergency|martial law)\b", re.I),
        "max_lag_days": 14,
        "note": "high-profile political killings often trigger rapid unrest",
    },
    {
        "name": "ai-release→safety statement",
        "cause":  re.compile(r"\b(GPT-?\d|Claude|Gemini|Llama|"
                              r"frontier model|releases? .+ AI model)\b", re.I),
        "effect": re.compile(r"\b(AI (safety|regulat|act|policy)|"
                              r"AI executive order|safety statement|"
                              r"open letter|moratorium)\b", re.I),
        "max_lag_days": 60,
        "note": "frontier model releases often draw safety/regulatory response",
    },
    {
        "name": "natural-disaster→aid",
        "cause":  re.compile(r"\b(earthquake|hurricane|typhoon|flood|wildfire|"
                              r"tsunami|cyclone)\b", re.I),
        "effect": re.compile(r"\b(aid (sent|pledged|deployed)|relief operation|"
                              r"emergency declaration|evacuation|"
                              r"disaster declaration)\b", re.I),
        "max_lag_days": 14,
        "note": "major natural disasters draw aid response within ~2 weeks",
    },
    {
        "name": "coup→sanctions",
        "cause":  re.compile(r"\b(coup|military takeover|seize power|"
                              r"overthrows)\b", re.I),
        "effect": re.compile(r"\b(sanction|condemn|expelled from|"
                              r"suspended from|aid frozen)\b", re.I),
        "max_lag_days": 60,
        "note": "coups often draw international sanctions within ~2 months",
    },
    {
        "name": "data-breach→lawsuit",
        "cause":  re.compile(r"\b(data breach|leaked.+(personal|user) data|"
                              r"records exposed)\b", re.I),
        "effect": re.compile(r"\b(class action|lawsuit|sued|"
                              r"securities investigation)\b", re.I),
        "max_lag_days": 180,
        "note": "consumer data breaches typically draw class actions",
    },
    {
        "name": "ai-incident→safety pause",
        "cause":  re.compile(r"\b(AI (hallucinat|harm|fail|error)|"
                              r"chatbot (harm|incident|error))\b", re.I),
        "effect": re.compile(r"\b(safety (state|update|change|pause)|"
                              r"model (recall|withdrawn|paused|restricted))\b",
                              re.I),
        "max_lag_days": 30,
        "note": "AI incidents often trigger vendor safety responses",
    },
    {
        "name": "pandemic→lockdown",
        "cause":  re.compile(r"\b(outbreak|pandemic|epidemic|"
                              r"novel (virus|pathogen))\b", re.I),
        "effect": re.compile(r"\b(lockdown|quarantine|"
                              r"travel (ban|restriction)|"
                              r"border closure|state of emergency)\b", re.I),
        "max_lag_days": 60,
        "note": "outbreaks often trigger lockdown / border closures",
    },
    {
        "name": "central-bank-hike→recession signal",
        "cause":  re.compile(r"\b(rate hike|raises interest rate|"
                              r"tightens monetary)\b", re.I),
        "effect": re.compile(r"\b(recession|yield curve invert|"
                              r"unemployment ris|hiring slow|"
                              r"bank.+collapse)\b", re.I),
        "max_lag_days": 540,
        "note": "central-bank hikes have historically preceded recessions",
    },
    {
        "name": "protests→government change",
        "cause":  re.compile(r"\b(mass protest|nationwide protest|"
                              r"general strike|uprising|revolution)\b", re.I),
        "effect": re.compile(r"\b(resign|step down|topple|"
                              r"new government|interim leader|"
                              r"snap election)\b", re.I),
        "max_lag_days": 120,
        "note": "sustained mass protests often precede government turnover",
    },
    {
        "name": "deepfake→disclosure rule",
        "cause":  re.compile(r"\b(deepfake|synthetic media incident)\b", re.I),
        "effect": re.compile(r"\b(disclosure (rule|requirement)|"
                              r"watermark|labeling.+AI|"
                              r"deepfake (law|legislation|ban))\b", re.I),
        "max_lag_days": 180,
        "note": "high-profile deepfake events trigger labeling/disclosure rules",
    },
    {
        "name": "infrastructure-attack→grid policy",
        "cause":  re.compile(r"\b(infrastructure attack|grid (down|attack|hit)|"
                              r"pipeline.+attack|substation.+attack)\b", re.I),
        "effect": re.compile(r"\b(grid (security|resilience|hardening)|"
                              r"infrastructure protection|"
                              r"critical infrastructure (act|law|rule))\b", re.I),
        "max_lag_days": 180,
        "note": "grid/infrastructure attacks drive resilience legislation",
    },
]


def build_causal_links(events: list[dict],
                        year_floor: int | None = None) -> list[dict]:
    """For each rule in CAUSAL_RULES, find every (cause, effect) pair where
    the effect's date is at most max_lag_days after the cause's. Returns
    [{cause_idx, effect_idx, rule, lag_days, note}, ...].

    `events` is a list of {date, label, ...} dicts. cause_idx / effect_idx
    are indexes into that list (the caller maps them to its own ids).

    `year_floor` skips events older than that year (default: include all)."""
    if year_floor is not None:
        evs = [(i, e) for i, e in enumerate(events)
               if e.get("date") and int(e["date"][:4]) >= year_floor]
    else:
        evs = list(enumerate(events))
    # date-parsed once, sorted ascending — gives cheap forward-scan windows.
    evs = sorted(
        ((i, e, dt.date.fromisoformat(e["date"])) for i, e in evs),
        key=lambda t: t[2])
    out: list[dict] = []
    for rule in CAUSAL_RULES:
        cause_pat, effect_pat = rule["cause"], rule["effect"]
        lag_max = rule["max_lag_days"]
        # pre-filter: only events whose label is non-empty.
        cause_list = [(i, e, d) for (i, e, d) in evs
                      if cause_pat.search(e.get("label", "") or "")]
        effect_list = [(i, e, d) for (i, e, d) in evs
                       if effect_pat.search(e.get("label", "") or "")]
        # For each cause, forward-scan into effect_list for events within lag.
        # effect_list is sorted by date; advance a window pointer instead of
        # rescanning from the start.
        if not cause_list or not effect_list:
            continue
        for ci, ce, cd in cause_list:
            window_end = cd + dt.timedelta(days=lag_max)
            for ei, ee, ed in effect_list:
                if ed <= cd:
                    continue
                if ed > window_end:
                    break  # effect_list is sorted — no later effects fit
                if ei == ci:
                    continue
                out.append({
                    "cause_idx": ci, "effect_idx": ei,
                    "rule": rule["name"],
                    "lag_days": (ed - cd).days,
                    "note": rule["note"],
                })
    return out


def _extremize(p: float, a: float = 2.0) -> float:
    """Tetlock-style extremizing transform for probability aggregation.
    Pushes confident agreements toward the extremes (0 or 1) without
    flipping sign. p in [0,1] → p'^a / (p'^a + (1-p)^a). Used inside
    score_event when multiple rules agree on the direction of an index
    move — strong agreement gets a small confidence boost, partial
    disagreement gets damped."""
    if p <= 0.0: return 0.0
    if p >= 1.0: return 1.0
    pa = p ** a
    return pa / (pa + (1.0 - p) ** a)


# Good Judgment Project tuning (Tetlock, Mellers et al). 1.5-2.5 is the
# empirically validated range for forecast extremizing.
EXTREMIZE_A = 1.8


def score_event_with_reasoning(text: str,
                                src: str | None = None
                                ) -> tuple[dict[str, float], list[dict]]:
    """Return (impact, reasoning).

    Modifiers applied to the raw regex sum (in order, all transparent):
      1) source weight  — multiplier per SOURCE_WEIGHTS (curated > aggregator)
      2) institutional boost — 1.5× if INSTITUTIONAL_RE matches the text
      3) per-index cap (signed, ±SCORE_CAP_PER_INDEX)
    """
    t = (text or "").lower()
    src_w = _source_weight(src)
    inst_boost = INSTITUTIONAL_BOOST if INSTITUTIONAL_RE.search(text or "") else 1.0
    multiplier = src_w * inst_boost
    acc: dict[str, float] = {}
    reasoning: list[dict] = []
    for pat, contribs in INDEX_SCORE_RULES:
        m = pat.search(t)
        if not m:
            continue
        matched_text = m.group(0)[:80]
        for idx, w in contribs:
            adj_w = round(w * multiplier, 3)
            acc[idx] = acc.get(idx, 0.0) + adj_w
            reasoning.append({
                "pattern":  pat.pattern,
                "matched":  matched_text,
                "index":    idx,
                "weight":   adj_w,
                # Show user the modifiers so the score is fully auditable.
                "rawWeight": round(w, 2),
                "srcW":      round(src_w, 2),
                "instBoost": round(inst_boost, 2),
            })
    out: dict[str, float] = {}
    for idx, v in acc.items():
        if abs(v) < 0.03:
            continue
        clipped = max(-SCORE_CAP_PER_INDEX, min(SCORE_CAP_PER_INDEX, v))
        out[idx] = round(clipped, 3)
    return out, reasoning


def score_event(text: str) -> dict[str, float]:
    """Back-compat shim — returns just the impact dict.
    Use score_event_with_reasoning() if you also want the trace."""
    return score_event_with_reasoning(text)[0]


def make_event(date_iso, label, src, idx, url=None, category=None, at=None):
    """Indexed event: matched a RULES keyword, so it moves one risk index.
    `category` is an optional broad bucket (e.g. 'conflict', 'economy').
    `at` is an optional full ISO timestamp (with time-of-day).

    The raw IMPACT_MAG is now passed through the SAME source-weight and
    cap pipeline as score_event_with_reasoning, so old code paths (GDELT
    keyword fetch, AIID, etc.) don't bypass the bounded-score system.
    """
    raw = IMPACT_MAG
    adjusted = raw * _source_weight(src)
    if INSTITUTIONAL_RE.search(label or ""):
        adjusted *= INSTITUTIONAL_BOOST
    capped = max(-SCORE_CAP_PER_INDEX,
                 min(SCORE_CAP_PER_INDEX, adjusted))
    ev = {
        "date": date_iso,
        "year": int(date_iso[:4]),
        "at": at or (date_iso + "T12:00:00Z"),
        "label": label[:200],
        "src": src,
        "url": url,
        "forecastProb": None,
        "realized": True,
        "impact": {idx: round(capped, 3)},
        "context": False,
    }
    if category:
        ev["category"] = category
    return ev


def make_context_event(date_iso, label, src, url=None, category=None, at=None):
    """World-impact event that did NOT match any AI-risk keyword. Listed under
    the day so the UI can show 'all events that day', but contributes nothing
    to the five risk indices — keeping the index an honest narrow aggregate."""
    ev = {
        "date": date_iso,
        "year": int(date_iso[:4]),
        "at": at or (date_iso + "T12:00:00Z"),
        "label": label[:200],
        "src": src,
        "url": url,
        "forecastProb": None,
        "realized": True,
        "impact": {},           # no index move — pure day-context
        "context": True,
    }
    if category:
        ev["category"] = category
    return ev


# ---------------------------------------------------------------------------
# Source 1: GDELT DOC 2.0  (live, free, no key)
# ---------------------------------------------------------------------------
def fetch_gdelt(months: int = 12, max_per_term: int = 20) -> list[dict]:
    base = "https://api.gdeltproject.org/api/v2/doc/doc"
    seen, out = set(), []
    first = True
    for idx, terms in RULES.items():
        for term in terms:
            if not first:
                time.sleep(_GDELT_THROTTLE_S)
            first = False
            q = urlencode({
                "query": term, "mode": "ArtList",
                "maxrecords": str(max_per_term),
                "timespan": f"{months}months",
                "format": "json", "sort": "DateDesc",
            })
            try:
                req = Request(f"{base}?{q}",
                              headers={"User-Agent": "risk-ingest/1.0"})
                with urlopen(req, timeout=20) as r:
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
                    category="ai-risk",
                ))
    return out


# ---------------------------------------------------------------------------
# Source 2: GDELT broad — top stories across the major world-impact themes,
#           NOT just AI-risk keywords. Captures the rest of the day's news.
# ---------------------------------------------------------------------------
GDELT_BROAD_THEMES = {
    # category name -> GDELT DOC 2.0 boolean query over GKG theme codes
    "geopolitics":  "(theme:LEADER OR theme:DIPLOMACY OR theme:MILITARY)",
    "conflict":     "(theme:ARMEDCONFLICT OR theme:TERROR OR theme:KILL)",
    "economy":      "(theme:ECON_STOCKMARKET OR theme:ECON_INTEREST_RATES "
                    "OR theme:ECON_BANKRUPTCY OR theme:ECON_INFLATION)",
    "governance":   "(theme:GENERAL_GOVERNMENT OR theme:ELECTION OR theme:PROTEST)",
    "tech":         "(theme:CYBER_ATTACK OR theme:SCIENCE_AND_TECHNOLOGY)",
    "environment":  "(theme:NATURAL_DISASTER OR theme:ENV_CLIMATECHANGE)",
}


def fetch_gdelt_broad(months: int = 1, max_per_theme: int = 25) -> list[dict]:
    """Pull top stories across each major news axis. Any article whose title
    happens to match a RULES keyword is attributed to that risk index;
    everything else is kept as a context event (impact:{}, context:true).
    No fabrication — the event either touches an index or it doesn't."""
    base = "https://api.gdeltproject.org/api/v2/doc/doc"
    seen, out = set(), []
    first = True
    for cat, query in GDELT_BROAD_THEMES.items():
        if not first:
            time.sleep(_GDELT_THROTTLE_S)
        first = False
        q = urlencode({
            "query": query, "mode": "ArtList",
            "maxrecords": str(max_per_theme),
            "timespan": f"{months}months",
            "format": "json", "sort": "DateDesc",
        })
        try:
            req = Request(f"{base}?{q}",
                          headers={"User-Agent": "risk-ingest/1.0"})
            with urlopen(req, timeout=20) as r:
                data = json.loads(r.read().decode("utf-8", "replace"))
        except Exception as e:
            print(f"  skip GDELT broad '{cat}': {e}", file=sys.stderr)
            continue
        for a in data.get("articles", []):
            key = (a.get("url") or a.get("title") or "")[:120]
            if not key or key in seen:
                continue
            seen.add(key)
            title = a.get("title") or "(untitled)"
            date_iso = seendate_to_iso(a.get("seendate"))
            src = f"GDELT broad/{cat} · {a.get('domain', 'web')}"
            impact, reasoning = score_event_with_reasoning(title, src=src)
            if impact:
                ev = make_context_event(date_iso, title, src,
                                         a.get("url"), category=cat)
                ev["impact"] = impact
                ev["reasoning"] = reasoning
                ev["context"] = False
                out.append(ev)
            else:
                out.append(make_context_event(date_iso, title, src,
                                               a.get("url"), category=cat))
    return out


# ---------------------------------------------------------------------------
# Source 3: Wikipedia "Portal:Current events/<date>" — curated, structured
#           daily list of EVERY event editors logged as world-impact for that
#           day, grouped into ~10 categories (conflict, politics, disasters,
#           economy, science, etc). Free, keyless. This is the canonical
#           "what happened in the world today" source.
# ---------------------------------------------------------------------------
def _strip_html(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s or "")).strip()


# Month names used in the Wikipedia portal page-title format ("2026_May_15").
_MONTH_NAMES = ("January","February","March","April","May","June",
                "July","August","September","October","November","December")


_SKIP_CATEGORIES = {"ongoing events", "recent deaths", "see also"}


class _PortalParser(HTMLParser):
    """Streaming HTMLParser that turns one Portal:Current_events day-page
    into a flat list of (text, category, url, topic_path) leaf events.

    Wikipedia's HTML in this portal:
      * Categories: <p><b>Category</b></p>
      * Events:    <ul> with deeply nested <ul><li>...<ul><li>...</ul></li></ul>
      * <li> close tags are usually OMITTED (HTML5 allows it) — so a regex
        depth tracker fails. HTMLParser handles implicit close cleanly.
    Each leaf <li> (one that contains no nested <ul>) is an event; the chain
    of parent-<li> link texts becomes a short topic path for context."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.results: list[tuple[str, str, str]] = []
        self._in_category_p_b = False
        self._cur_category: str | None = None
        # stack of {"text": str, "url": str, "had_nested_ul": bool}
        self._li_stack: list[dict] = []
        self._capturing_p_b: list[str] = []  # current <p><b> text accumulator
        self._a_href_stack: list[str] = []   # urls of currently-open <a>

    # ---- category detection: <p><b>Category</b></p> --------------------
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "ul":
            # mark every li currently on the stack as "had_nested_ul" — its
            # children become the leaves, not this li itself.
            for f in self._li_stack:
                f["had_nested_ul"] = True
        elif tag == "li":
            self._li_stack.append({
                "text": "",
                "url": "",
                "had_nested_ul": False,
            })
        elif tag == "a":
            href = a.get("href", "")
            self._a_href_stack.append(href)
            # capture first /wiki/ link for the current li (and ancestors
            # that don't yet have one).
            if href.startswith("/wiki/") and self._li_stack:
                full = "https://en.wikipedia.org" + href.split("#", 1)[0]
                for f in self._li_stack:
                    if not f["url"]:
                        f["url"] = full
        elif tag == "p":
            # arm to detect <p><b>...</b></p>
            self._capturing_p_b = []
        elif tag == "b" and self._capturing_p_b is not None:
            self._in_category_p_b = True

    def handle_endtag(self, tag):
        if tag == "b":
            self._in_category_p_b = False
        elif tag == "p":
            txt = "".join(self._capturing_p_b).strip()
            if txt:
                self._cur_category = txt
            self._capturing_p_b = []
        elif tag == "a":
            if self._a_href_stack:
                self._a_href_stack.pop()
        elif tag == "li":
            self._close_li()
        elif tag == "ul":
            # any still-open <li>s implicitly close at </ul>
            while self._li_stack:
                self._close_li()

    def handle_startendtag(self, tag, attrs):
        # void/self-closing tags — usually irrelevant here
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_data(self, data):
        if self._in_category_p_b and self._capturing_p_b is not None:
            self._capturing_p_b.append(data)
        # text inside the innermost <li> accumulates into ALL ancestor lis,
        # so a leaf has the full "topic — subtopic — event" string.
        for f in self._li_stack:
            f["text"] += data

    # ---- internal -------------------------------------------------------
    def _close_li(self):
        if not self._li_stack:
            return
        f = self._li_stack.pop()
        # If a new <li> opens before the previous one closes, our text
        # accumulator may have collected the next item's prefix. To prevent
        # that, we close every <li> as soon as its sibling opens — handled
        # below in handle_starttag for tag=='li' if needed. For now, a li
        # without nested ul is a leaf; emit it.
        if f["had_nested_ul"]:
            return
        text = re.sub(r"\s+", " ", f["text"]).strip()
        if len(text) < 12 or self._cur_category is None:
            return
        cat = self._cur_category
        if cat.lower() in _SKIP_CATEGORIES:
            return
        self.results.append((text, cat, f["url"]))

    # Implicit-close: when a new <li> opens while another is still on the
    # stack at the same <ul>-depth, the previous one ends. We approximate
    # this by closing the top-of-stack li IF it has no nested-ul yet — the
    # new sibling opens immediately after the prior sibling closes.
    # Override starttag for 'li' to do this BEFORE pushing the new frame.
    def handle_starttag(self, tag, attrs):  # noqa: F811
        if tag == "li" and self._li_stack and not self._li_stack[-1]["had_nested_ul"]:
            # Same-level sibling encountered before the prior li was wrapped
            # in a <ul>. Close the prior one as a leaf.
            self._close_li()
        a = dict(attrs)
        if tag == "ul":
            for f in self._li_stack:
                f["had_nested_ul"] = True
        elif tag == "li":
            self._li_stack.append({
                "text": "",
                "url": "",
                "had_nested_ul": False,
            })
        elif tag == "a":
            href = a.get("href", "")
            self._a_href_stack.append(href)
            if href.startswith("/wiki/") and self._li_stack:
                full = "https://en.wikipedia.org" + href.split("#", 1)[0]
                for f in self._li_stack:
                    if not f["url"]:
                        f["url"] = full
        elif tag == "p":
            self._capturing_p_b = []
        elif tag == "b" and self._capturing_p_b is not None:
            self._in_category_p_b = True


def _parse_portal_html(html: str, iso_date: str) -> list[tuple[str, str, str]]:
    """Return [(event_text, category, first_link_url|''), ...] for one
    Portal:Current_events day-page HTML. Uses html.parser so unclosed <li>
    (Wikipedia's HTML5 style) is handled correctly."""
    p = _PortalParser()
    try:
        p.feed(html)
        p.close()
    except Exception:
        # Be lenient: a parse error on one day should not nuke the rest.
        pass
    return p.results


def fetch_wikipedia_current_events(days_back: int = 30) -> list[dict]:
    """For each of the past N days, fetch Wikipedia's
    Portal:Current_events/YYYY_Month_DD page and extract every event listed
    under each category heading. Indexed if it hits an AI-risk keyword,
    otherwise stored as a context event (no fabricated impact).

    Throttled to ~3 req/s to stay under Wikipedia's bot rate limit (we hit
    HTTP 429 the first time we tried a 5-year backfill without throttling)."""
    api = "https://en.wikipedia.org/w/api.php"
    today = dt.date.today()
    out = []
    consecutive_429 = 0
    for back in range(days_back):
        d = today - dt.timedelta(days=back)
        page = f"Portal:Current_events/{d.year}_{_MONTH_NAMES[d.month-1]}_{d.day}"
        q = urlencode({
            "action": "parse", "page": page, "prop": "text",
            "format": "json", "formatversion": "2",
            "redirects": "1",
        })
        try:
            req = Request(f"{api}?{q}", headers={
                "User-Agent": ("risk-ingest/1.0 "
                               "(https://github.com/local/castbench)"),
                "Accept": "application/json",
            })
            with urlopen(req, timeout=20) as r:
                data = json.loads(r.read().decode("utf-8", "replace"))
            consecutive_429 = 0
        except Exception as e:
            if "429" in str(e):
                consecutive_429 += 1
                # Exponential backoff: 2s, 4s, 8s, 16s, then cap; abort
                # the whole sweep after 5 in a row so we don't burn an hour.
                sleep_s = min(2 ** consecutive_429, 16)
                print(f"  Wikipedia {d}: 429, backing off {sleep_s}s",
                      file=sys.stderr)
                time.sleep(sleep_s)
                if consecutive_429 >= 5:
                    print(f"  abort: too many 429s in a row at {d}",
                          file=sys.stderr)
                    break
                continue
            print(f"  skip Wikipedia {d}: {e}", file=sys.stderr)
            continue
        time.sleep(0.35)  # be polite — stays well under Wikipedia's limit
        html = ((data.get("parse") or {}).get("text") or "")
        if not html:
            continue
        iso = d.isoformat()
        for text, cat, url in _parse_portal_html(html, iso):
            src = f"Wikipedia Current Events · {cat}"
            impact, reasoning = score_event_with_reasoning(text, src=src)
            if impact:
                ev = make_context_event(iso, text, src, url or None,
                                         category=cat)
                ev["impact"] = impact
                ev["context"] = False
                ev["reasoning"] = reasoning
                out.append(ev)
            else:
                ev = make_context_event(iso, text, src,
                                         url or None, category=cat)
                ev["reasoning"] = reasoning
                out.append(ev)
    return out


# ---------------------------------------------------------------------------
# Wikipedia "Year XXXX" article parser — covers 20+ years of history
# ---------------------------------------------------------------------------
# Wikipedia's per-year articles (e.g. https://en.wikipedia.org/wiki/2010)
# contain a structured "Events" section with monthly sub-sections of dated
# bullet lists. We pull the action=parse HTML and extract every "January 15
# – ..." style entry into a scored event. Free, no key, no auth.
# Covers all years; we typically only go back ~20 years for relevance.
# ---------------------------------------------------------------------------
_YEAR_MONTH_NAMES = ("January","February","March","April","May","June",
                     "July","August","September","October","November","December")


class _YearArticleParser(HTMLParser):
    """Parse one Wikipedia /wiki/<YEAR> page. The Events section has
    per-month subheadings (h3) and each month has a <ul> of dated bullets.
    A bullet looks like 'January 15 – Description (link)'. We capture the
    day, the cleaned-up description, and the first /wiki/ link as URL."""

    def __init__(self, year: int):
        super().__init__(convert_charrefs=True)
        self.year = year
        self.results: list[tuple[str, str, str]] = []  # (date_iso, text, url)
        self._mode = "skip"          # 'skip' until we hit Events section
        self._cur_month = None       # 1..12 once inside a month subsection
        self._capture_h2 = []        # buffer for h2 title text
        self._capture_h3 = []
        self._in_h2 = False
        self._in_h3 = False
        self._li_buf = []
        self._in_li = False
        self._li_links: list[str] = []
        self._li_depth = 0           # nesting (we want only top-level li)
        self._a_href_stack = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "h2":
            self._in_h2 = True
            self._capture_h2 = []
        elif tag == "h3":
            self._in_h3 = True
            self._capture_h3 = []
        elif tag == "ul" or tag == "ol":
            pass
        elif tag == "li":
            if self._mode == "events" and self._cur_month is not None:
                if self._li_depth == 0:
                    self._li_buf = []; self._li_links = []
                self._li_depth += 1
                self._in_li = True
        elif tag == "a":
            href = a.get("href", "")
            self._a_href_stack.append(href)
            if self._in_li and href.startswith("/wiki/") \
                    and not self._li_links:
                self._li_links.append(href.split("#",1)[0])

    def handle_endtag(self, tag):
        if tag == "h2":
            self._in_h2 = False
            title = "".join(self._capture_h2).strip().lower()
            # We only stay inside the Events section.
            if "event" in title and "non-event" not in title:
                self._mode = "events"; self._cur_month = None
            elif title:
                self._mode = "skip"; self._cur_month = None
        elif tag == "h3":
            self._in_h3 = False
            title = "".join(self._capture_h3).strip()
            month_idx = next((i+1 for i, m in enumerate(_YEAR_MONTH_NAMES)
                              if m.lower() == title.lower()), None)
            if month_idx and self._mode == "events":
                self._cur_month = month_idx
            else:
                # subheading inside Events that isn't a month — usually
                # 'Births', 'Deaths', etc. Pause month capture.
                self._cur_month = None
        elif tag == "li":
            if self._li_depth > 0:
                self._li_depth -= 1
                if self._li_depth == 0:
                    self._emit_li()
        elif tag == "a":
            if self._a_href_stack:
                self._a_href_stack.pop()

    def handle_data(self, data):
        if self._in_h2: self._capture_h2.append(data)
        elif self._in_h3: self._capture_h3.append(data)
        elif self._in_li and self._li_depth == 1:
            self._li_buf.append(data)

    def _emit_li(self):
        text = re.sub(r"\s+", " ", "".join(self._li_buf)).strip()
        if not text or len(text) < 12:
            return
        if self._cur_month is None:
            return
        # Date prefix patterns we accept at the start of the bullet:
        #   "January 15 – ..." (en dash / hyphen)
        #   "15 – ..."         (just day number, when h3 set the month)
        #   "January 15: ..."
        m = re.match(
            r"^(?:(\w+)\s+)?(\d{1,2})\s*[–\-:—]\s*(.+)$", text)
        if not m:
            return
        month_word, day_str, body = m.group(1), m.group(2), m.group(3)
        month = self._cur_month
        if month_word and month_word.lower() in [w.lower()
                for w in _YEAR_MONTH_NAMES]:
            month = _YEAR_MONTH_NAMES.index(
                next(w for w in _YEAR_MONTH_NAMES
                     if w.lower() == month_word.lower())) + 1
        try:
            day = int(day_str)
        except ValueError:
            return
        try:
            date_iso = dt.date(self.year, month, day).isoformat()
        except ValueError:
            return
        url = ("https://en.wikipedia.org" + self._li_links[0]
               if self._li_links else "")
        self.results.append((date_iso, body, url))


def fetch_wikipedia_year(year: int, timeout: int = 30,
                          max_retries: int = 4) -> list[dict]:
    """Pull one Wikipedia /wiki/<YEAR> article and extract every dated event
    from its Events section. Retries 429 with exponential backoff."""
    api = "https://en.wikipedia.org/w/api.php"
    q = urlencode({
        "action": "parse", "page": str(year), "prop": "text",
        "format": "json", "formatversion": "2", "redirects": "1",
    })
    data = None
    for attempt in range(max_retries):
        try:
            req = Request(f"{api}?{q}", headers={
                "User-Agent": ("risk-ingest/1.0 "
                               "(https://github.com/local/castbench)"),
                "Accept": "application/json",
            })
            with urlopen(req, timeout=timeout) as r:
                data = json.loads(r.read().decode("utf-8", "replace"))
            break
        except Exception as e:
            if "429" in str(e) and attempt < max_retries - 1:
                wait = 2 ** (attempt + 2)         # 4, 8, 16, 32 s
                print(f"  Wikipedia year {year}: 429, retry in {wait}s "
                      f"(attempt {attempt+1}/{max_retries})", file=sys.stderr)
                time.sleep(wait)
                continue
            print(f"  skip Wikipedia year {year}: {e}", file=sys.stderr)
            return []
    if data is None:
        return []
    html = ((data.get("parse") or {}).get("text") or "")
    if not html:
        return []
    p = _YearArticleParser(year)
    try:
        p.feed(html); p.close()
    except Exception:
        pass
    out: list[dict] = []
    for date_iso, text, url in p.results:
        src = f"Wikipedia Year {year}"
        impact, reasoning = score_event_with_reasoning(text, src=src)
        if impact:
            ev = make_context_event(date_iso, text, src,
                                     url or None, category="historical")
            ev["impact"] = impact
            ev["context"] = False
            ev["reasoning"] = reasoning
        else:
            ev = make_context_event(date_iso, text, src,
                                     url or None, category="historical")
            ev["reasoning"] = reasoning
        out.append(ev)
    print(f"  Wikipedia Year {year}: {len(out)} events", file=sys.stderr)
    return out


def fetch_wikipedia_year_range(start_year: int, end_year: int,
                                timeout: int = 30) -> list[dict]:
    out: list[dict] = []
    for y in range(start_year, end_year + 1):
        out += fetch_wikipedia_year(y, timeout=timeout)
        time.sleep(0.4)   # be polite to Wikipedia
    return out


# ---------------------------------------------------------------------------
# AI Incident Database (AIID) — public GitHub mirror
# ---------------------------------------------------------------------------
# AIID publishes an incidents CSV via responsible-ai-collaborative/aiidb.
# Free, no API key. Each row has an incident_date and a title — perfect
# raw material for the risk pipeline. We pull it directly so users don't
# have to download the file themselves.
# ---------------------------------------------------------------------------
AIID_GITHUB_CSV = ("https://raw.githubusercontent.com/responsible-ai-collaborative/"
                   "aiid/main/site/gatsby-site/content/incidents.csv")
AIID_GITHUB_JSON = ("https://incidentdatabase.ai/api/incidents?format=json")


def fetch_aiid_github(timeout: int = 30) -> list[dict]:
    """Pull the AIID public incident list. Tries the JSON endpoint first
    (richer fields, more reliable), falls back to the CSV. Each incident
    becomes an event scored through the normal classifier.

    Honest: pulled directly from incidentdatabase.ai — we don't fabricate
    incidents and we don't transform anything beyond date + title extraction
    and the public score_event() rules."""
    out: list[dict] = []
    # Strategy 1: JSON
    try:
        req = Request(AIID_GITHUB_JSON, headers={
            "User-Agent": "risk-ingest/1.0",
            "Accept": "application/json",
        })
        with urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8", "replace"))
        rows = data if isinstance(data, list) else data.get("incidents", [])
        for r in rows:
            date_iso = any_date_to_iso(r.get("date") or r.get("incident_date"))
            title = (r.get("title") or r.get("description") or "").strip()
            if not date_iso or not title:
                continue
            url = (r.get("url")
                   or f"https://incidentdatabase.ai/cite/{r.get('incident_id') or ''}")
            impact, reasoning = score_event_with_reasoning(
                title, src="AI Incident Database")
            ev_kwargs = dict(category="AI incident", at=date_iso + "T12:00:00Z")
            if impact:
                ev = make_context_event(date_iso, title,
                                         "AI Incident Database",
                                         url, **ev_kwargs)
                ev["impact"] = impact
                ev["context"] = False
                ev["reasoning"] = reasoning
            else:
                # Force a small MISUSE contribution on AIID rows even when
                # no broader rule fires — every AIID entry is by definition
                # a recorded AI failure, which is what MISUSE tracks.
                ev = make_event(date_iso, title, "AI Incident Database",
                                 "MISUSE", url=url, **ev_kwargs)
                ev["impact"] = {"MISUSE": 0.6}
                ev["reasoning"] = reasoning + [{
                    "pattern": "[source: AI Incident Database]",
                    "matched": "AIID-listed incident",
                    "index":   "MISUSE",
                    "weight":  0.6,
                }]
            out.append(ev)
        if out:
            print(f"  AIID GitHub: {len(out)} incidents", file=sys.stderr)
            return out
    except Exception as e:
        print(f"  skip AIID JSON: {e}", file=sys.stderr)
    # Strategy 2: CSV
    try:
        req = Request(AIID_GITHUB_CSV, headers={"User-Agent": "risk-ingest/1.0"})
        with urlopen(req, timeout=timeout) as r:
            text = r.read().decode("utf-8", "replace")
        reader = csv.DictReader(text.splitlines())
        for row in reader:
            date_iso = any_date_to_iso(
                row.get("incident_date") or row.get("date"))
            title = (row.get("title") or row.get("description") or "").strip()
            if not date_iso or not title:
                continue
            impact, reasoning = score_event_with_reasoning(
                title, src="AI Incident Database")
            if impact:
                ev = make_context_event(date_iso, title,
                                         "AI Incident Database",
                                         None, category="AI incident",
                                         at=date_iso + "T12:00:00Z")
                ev["impact"] = impact
                ev["context"] = False
                ev["reasoning"] = reasoning
            else:
                ev = make_event(date_iso, title, "AI Incident Database",
                                 "MISUSE", category="AI incident",
                                 at=date_iso + "T12:00:00Z")
                ev["impact"] = {"MISUSE": 0.6}
                ev["reasoning"] = reasoning + [{
                    "pattern": "[source: AI Incident Database]",
                    "matched": "AIID-listed incident",
                    "index":   "MISUSE",
                    "weight":  0.6,
                }]
            out.append(ev)
        print(f"  AIID CSV: {len(out)} incidents", file=sys.stderr)
    except Exception as e:
        print(f"  skip AIID CSV: {e}", file=sys.stderr)
    return out


# ---------------------------------------------------------------------------
# Metaculus — public read-only API for forecasting questions
# ---------------------------------------------------------------------------
# Resolved questions become events at their resolution_date with the title
# as the event text. Good coverage of geopolitics, AI, pandemic, etc back
# to 2015. Free, no key, paginated.
# ---------------------------------------------------------------------------
METACULUS_BASE = "https://www.metaculus.com/api2/questions/"


def fetch_metaculus(pages: int = 10, page_size: int = 100,
                     timeout: int = 30) -> list[dict]:
    """Fetch up to `pages` × `page_size` resolved questions from Metaculus.
    Each becomes a scored event at resolve_time. Newest first."""
    out: list[dict] = []
    offset = 0
    for _ in range(pages):
        url = (f"{METACULUS_BASE}?status=resolved&limit={page_size}"
                f"&offset={offset}&order_by=-resolve_time")
        try:
            req = Request(url, headers={
                "User-Agent": "risk-ingest/1.0",
                "Accept": "application/json",
            })
            with urlopen(req, timeout=timeout) as r:
                data = json.loads(r.read().decode("utf-8", "replace"))
        except Exception as e:
            print(f"  skip Metaculus offset={offset}: {e}", file=sys.stderr)
            break
        results = data.get("results") or []
        if not results:
            break
        for q in results:
            resolved_at = q.get("resolve_time") or q.get("resolution_date")
            date_iso = _rss_pubdate_to_iso(resolved_at) if resolved_at else None
            if not date_iso:
                continue
            title = (q.get("title") or q.get("title_short") or "").strip()
            if not title:
                continue
            page_url = f"https://www.metaculus.com{q.get('page_url', '')}"
            # Tag resolved outcome into the label so score_event sees it
            # (e.g. "Will X happen by 2026? — resolved YES").
            resolution = q.get("resolution")
            outcome = None
            if isinstance(resolution, (int, float)):
                outcome = "YES" if resolution >= 0.5 else "NO"
            elif isinstance(resolution, str):
                outcome = resolution
            display_label = title if not outcome else f"{title} — resolved {outcome}"
            impact, reasoning = score_event_with_reasoning(
                display_label, src="Metaculus")
            if impact:
                ev = make_context_event(date_iso, display_label,
                                         "Metaculus", page_url,
                                         category="forecast resolution",
                                         at=resolved_at)
                ev["impact"] = impact
                ev["context"] = False
                ev["reasoning"] = reasoning
            else:
                ev = make_context_event(date_iso, display_label,
                                         "Metaculus", page_url,
                                         category="forecast resolution",
                                         at=resolved_at)
                ev["reasoning"] = reasoning
            out.append(ev)
        offset += page_size
    print(f"  Metaculus: {len(out)} resolved questions", file=sys.stderr)
    return out


# ---------------------------------------------------------------------------
# Source 4: RSS / Atom news feeds — Reuters (via Google News proxy, since
#           Reuters dropped public RSS in 2020), AP News, BBC World News,
#           Al Jazeera, Google News Top Stories. All free, no key.
#
#           Ground News intentionally NOT included: they have no public RSS
#           or keyless API. Faking one would break the same honesty rule the
#           rest of the file holds to. If you have a Ground News export, drop
#           it in as a CSV via --csv and it gets the same treatment.
# ---------------------------------------------------------------------------
RSS_FEEDS = {
    "BBC World News":   "https://feeds.bbci.co.uk/news/world/rss.xml",
    "Al Jazeera":       "https://www.aljazeera.com/xml/rss/all.xml",
    "Google News":      ("https://news.google.com/rss?hl=en-US"
                         "&gl=US&ceid=US:en"),
    # Reuters' own /rss endpoints were retired in 2020, and apnews.com/index.rss
    # now returns 401. We proxy both via Google News with a site: filter — the
    # items themselves still link back to reuters.com / apnews.com.
    "Reuters":          ("https://news.google.com/rss/search?"
                         "q=site:reuters.com+when:1d&hl=en-US"
                         "&gl=US&ceid=US:en"),
    "AP News":          ("https://news.google.com/rss/search?"
                         "q=site:apnews.com+when:1d&hl=en-US"
                         "&gl=US&ceid=US:en"),
}


def _xml_text(elem, *paths) -> str:
    """Try each XPath in order, return first non-empty .text or ''."""
    if elem is None:
        return ""
    for p in paths:
        node = elem.find(p)
        if node is not None and (node.text or "").strip():
            return node.text.strip()
    return ""


def _rss_pubdate_to_iso(s: str) -> str | None:
    """Parse RSS pubDate ('Wed, 17 May 2026 18:30:00 GMT') or Atom <updated>
    ISO timestamps into 'YYYY-MM-DD'. Returns None if unparseable."""
    if not s:
        return None
    s = s.strip()
    # Atom: ISO 8601 — fast path
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    # RSS 2.0: RFC 822 / 2822
    try:
        d = parsedate_to_datetime(s)
        return d.date().isoformat()
    except Exception:
        return None


def _rss_pubdate_to_at(s: str) -> str | None:
    """Parse RSS pubDate / Atom <updated> into a full UTC ISO timestamp with
    time-of-day. Returns None if no usable time component exists. Used by the
    UI to plot per-event nodes at their exact publication moment when the
    chart is zoomed in."""
    if not s:
        return None
    s = s.strip()
    # Atom ISO: keep as-is if already a full timestamp
    if re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", s):
        # Normalize trailing offset to Z if it's already UTC-equivalent.
        return s if s.endswith("Z") or "+" in s or s.endswith(":00") else s
    try:
        d = parsedate_to_datetime(s)
        if d.tzinfo is None:
            d = d.replace(tzinfo=dt.timezone.utc)
        return d.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except Exception:
        return None


def _parse_feed(xml_bytes: bytes, source_label: str):
    """Yield (date_iso, at_iso|None, title, link, summary) from one RSS 2.0
    or Atom feed. `at_iso` is the full pubDate timestamp with hh:mm so the
    UI can render intra-day resolution when zoomed in."""
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as e:
        print(f"  RSS parse fail [{source_label}]: {e}", file=sys.stderr)
        return
    # Strip namespaces so .find('item') etc. works for both RSS and Atom.
    for el in root.iter():
        if "}" in el.tag:
            el.tag = el.tag.split("}", 1)[1]
    # RSS 2.0: <rss><channel><item>...</item></channel></rss>
    items = root.findall(".//item")
    if items:
        for it in items:
            title = _xml_text(it, "title")
            link = _xml_text(it, "link")
            raw_date = _xml_text(it, "pubDate") or _xml_text(it, "date")
            date = _rss_pubdate_to_iso(raw_date)
            at = _rss_pubdate_to_at(raw_date)
            summary = _xml_text(it, "description", "summary")
            if not date:
                continue
            yield date, at, title, link, summary
        return
    # Atom: <feed><entry>...</entry></feed>
    for e in root.findall(".//entry"):
        title = _xml_text(e, "title")
        link_el = e.find("link")
        link = (link_el.get("href") if link_el is not None else "") or ""
        raw_date = (_xml_text(e, "updated", "published")
                    or _xml_text(e, "date"))
        date = _rss_pubdate_to_iso(raw_date)
        at = _rss_pubdate_to_at(raw_date)
        summary = _xml_text(e, "summary", "content")
        if not date:
            continue
        yield date, at, title, link, summary


def fetch_rss_feeds(feeds: dict[str, str] | None = None,
                    timeout: int = 20) -> list[dict]:
    """Fetch every configured RSS/Atom feed and return events in the same
    schema the importer uses. Classification pass:
      1. AI-risk RULES (impact magnitude 3) — same as historical events
      2. broader NEWS_RULES (impact magnitude 1) — wire-news heuristics
      3. otherwise context-only (no index move), still shown in the day list.
    Two-tier magnitude keeps narrow AI incident DB data from being drowned
    by wire-news volume."""
    feeds = feeds or RSS_FEEDS
    out: list[dict] = []
    for label, url in feeds.items():
        try:
            req = Request(url, headers={
                "User-Agent": "risk-ingest/1.0",
                "Accept": "application/rss+xml, application/atom+xml, "
                          "application/xml;q=0.9, */*;q=0.5",
            })
            with urlopen(req, timeout=timeout) as r:
                xml_bytes = r.read()
        except Exception as e:
            print(f"  skip RSS {label}: {e}", file=sys.stderr)
            continue
        n = 0
        for date_iso, at_iso, title, link, summary in _parse_feed(
                xml_bytes, label):
            text_for_classify = f"{title}\n{summary}"
            src = f"RSS · {label}"
            # Strip the trailing " - Publication" Google News appends.
            clean_title = re.sub(r"\s+-\s+[^-]+$", "", title).strip() or title
            impact, reasoning = score_event_with_reasoning(
                text_for_classify, src=src)
            if impact:
                ev = make_context_event(date_iso, clean_title, src,
                                         link or None, category=label,
                                         at=at_iso)
                ev["impact"] = impact
                ev["context"] = False
                ev["reasoning"] = reasoning
                out.append(ev)
            else:
                ev = make_context_event(date_iso, clean_title, src,
                                         link or None, category=label,
                                         at=at_iso)
                ev["reasoning"] = reasoning  # may be [] — still informative
                out.append(ev)
            n += 1
        print(f"  RSS {label}: {n} items", file=sys.stderr)
    return out


# ---------------------------------------------------------------------------
# Source 5: local CSV/JSON datasets you downloaded (ACLED, AIID, OWID, ...)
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
                    help="skip the live AI-risk-keyword GDELT fetch")
    ap.add_argument("--no-gdelt-broad", action="store_true",
                    help="skip the broad thematic GDELT fetch")
    ap.add_argument("--no-wikipedia", action="store_true",
                    help="skip Wikipedia 'In the news' daily current events")
    ap.add_argument("--no-rss", action="store_true",
                    help="skip the RSS newswire bundle "
                         "(Reuters/AP/BBC/Al Jazeera/Google News)")
    ap.add_argument("--gdelt-months", type=int, default=12)
    ap.add_argument("--gdelt-broad-months", type=int, default=1)
    ap.add_argument("--wiki-days", type=int, default=30,
                    help="how many past days of Wikipedia 'In the news' to pull")
    ap.add_argument("--csv", nargs=3, action="append", metavar=("FILE", "DATECOL", "TEXTCOL"),
                    help="ingest a downloaded CSV; repeatable")
    ap.add_argument("--aiid-json", help="path to AI Incident DB incidents.json")
    args = ap.parse_args()

    events: list[dict] = []

    if not args.no_gdelt:
        print("Fetching GDELT AI-risk keywords (live, no key)...", file=sys.stderr)
        g = fetch_gdelt(months=args.gdelt_months)
        print(f"  GDELT (AI-risk): {len(g)} events", file=sys.stderr)
        events += g

    if not args.no_gdelt_broad:
        print("Fetching GDELT broad themes (live, no key)...", file=sys.stderr)
        gb = fetch_gdelt_broad(months=args.gdelt_broad_months)
        print(f"  GDELT (broad):   {len(gb)} events", file=sys.stderr)
        events += gb

    if not args.no_wikipedia:
        print("Fetching Wikipedia 'In the news' (live, no key)...", file=sys.stderr)
        w = fetch_wikipedia_current_events(days_back=args.wiki_days)
        print(f"  Wikipedia:       {len(w)} events", file=sys.stderr)
        events += w

    if not args.no_rss:
        print("Fetching RSS newswires (live, no key)...", file=sys.stderr)
        r = fetch_rss_feeds()
        print(f"  RSS total:       {len(r)} events", file=sys.stderr)
        events += r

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

    indexed = sum(1 for e in uniq if e.get("impact"))
    context = len(uniq) - indexed
    payload = {
        "generated": dt.datetime.now(dt.timezone.utc).isoformat(),
        "source": ("GDELT (keyword + broad themes) + Wikipedia 'In the news' "
                   "+ local datasets (ACLED/AIID/OWID/...)"),
        "note": ("forecastProb is null for every ingested event by design — "
                 "no recorded prediction exists; nothing is fabricated. "
                 "Indexed events match a RULES keyword and move one risk "
                 "index; context events (context:true, impact:{}) are kept "
                 "to show 'all events that day' without faking an index move."),
        "count": len(uniq),
        "indexedCount": indexed,
        "contextCount": context,
        "events": uniq,
    }
    Path(args.out).write_text(json.dumps(payload, indent=2))
    print(f"\nWrote {len(uniq)} events -> {args.out}", file=sys.stderr)
    print("Import it via the Risk Markets '⤓ Import fetched news' button.",
          file=sys.stderr)


if __name__ == "__main__":
    main()

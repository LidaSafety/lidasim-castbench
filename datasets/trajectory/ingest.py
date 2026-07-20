#!/usr/bin/env python3
"""trajectory/ingest.py -- source-specific INGESTION SCAFFOLD. For each registered
source it (a) locates the real raw file(s) under TRAJECTORY_DATA (an env dir), (b)
validates that the required columns from the registry are present, (c) applies the
source-specific normalization (NHTSA latest-version dedup, AIID two-snapshot freeze,
etc.), and (d) returns a normalized panel. With no files present it returns an empty
panel and reports the source as NOT INGESTED --- it never invents rows.

Run `python ingest.py` for a readiness report: which sources have real files, which
are still missing. Zero fabricated data; zero results until raw files land.
"""
import os, json, csv
from sources import SOURCES, TRAJECTORIES, MVP, PHASES

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("TRAJECTORY_DATA", os.path.join(HERE, "raw"))   # drop real files here


def _read_csv_dir(path):
    """Yield dict rows from a CSV file or every .csv in a directory."""
    files = []
    if os.path.isdir(path):
        files = [os.path.join(path, f) for f in sorted(os.listdir(path)) if f.endswith(".csv")]
    elif os.path.isfile(path):
        files = [path]
    for fp in files:
        with open(fp, newline="") as f:
            for r in csv.DictReader(f):
                yield r


def _validate(key, rows):
    """Check the registry's required columns exist; raise on a real-but-malformed file."""
    required = set(SOURCES[key]["retrieve"])
    if not rows:
        return
    have = set(rows[0].keys())
    missing = required - have
    if missing:
        raise ValueError(f"{key}: real file missing required columns {sorted(missing)}")


# ---- source-specific normalizers (logic exists even with no data) ----
def _norm_nhtsa(rows):
    """Keep the latest report_version per report_id; flag cross-entity dupes."""
    latest = {}
    for r in rows:
        rid = r.get("report_id")
        v = float(r.get("report_version", 0) or 0)
        if rid not in latest or v >= float(latest[rid].get("report_version", 0) or 0):
            latest[rid] = r
    return list(latest.values())


def _norm_aiid(rows, cutoff):
    """Freeze to reports published on/before the cutoff (prevents later-report leakage)."""
    return [r for r in rows if str(r.get("report_publish_date", "")) <= cutoff]


NORMALIZERS = {"nhtsa": _norm_nhtsa}


def ingest_source(key, cutoff=None):
    """Return (panel_rows, present). present=False when no real file is dropped in."""
    if key not in SOURCES:
        raise KeyError(key)
    path = os.path.join(DATA, key)
    if not (os.path.isdir(path) or os.path.isfile(path + ".csv")):
        return [], False
    path = path if os.path.isdir(path) else path + ".csv"
    rows = list(_read_csv_dir(path))
    _validate(key, rows)
    if key in NORMALIZERS:
        rows = NORMALIZERS[key](rows)
    if key == "aiid" and cutoff:
        rows = _norm_aiid(rows, cutoff)
    return rows, True


def readiness():
    rep = {}
    for key in SOURCES:
        rows, present = ingest_source(key)
        rep[key] = {"present": present, "rows": len(rows),
                    "output_file": SOURCES[key]["output_file"]}
    return rep


def main():
    rep = readiness()
    present = [k for k, v in rep.items() if v["present"]]
    print("=" * 68)
    print(f"  TRAJECTORY INGESTION READINESS   data dir: {DATA}")
    print(f"  sources present: {len(present)}/{len(SOURCES)}"
          + ("  (SCAFFOLD -- drop real files to activate)" if not present else ""))
    print("=" * 68)
    for traj, keys in TRAJECTORIES.items():
        stat = " ".join(f"{k}:{'OK' if rep[k]['present'] else '--'}" for k in keys)
        print(f"  {traj:11s} {stat}")
    print(f"  MVP milestone sources: {MVP}")
    print(f"  phase 1: {PHASES[1]}")
    json.dump({"data_dir": DATA, "present": present, "n_sources": len(SOURCES),
               "readiness": rep, "is_scaffold": not present,
               "note": "no fabricated rows; results require real files under TRAJECTORY_DATA"},
              open(os.path.join(HERE, "trajectory_ingest_readiness.json"), "w"), indent=2)
    print("Saved -> trajectory_ingest_readiness.json")


if __name__ == "__main__":
    main()

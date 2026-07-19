"""GPS-Bench flagship historical-trajectory reconstruction (scaffold).

Five headline trajectories (employment, innovation, prices, safety, trade) plus
worker mobility and domestic supply chain, each grounded in a public dataset with
an exact field spec, panel unit, validation target, frozen-snapshot rule, and
classification concordance. This package is a SPECIFICATION + INGESTION HARNESS: it
ships with NO data and produces NO trajectory results until real source files are
present under $TRAJECTORY_DATA. See sources.py (registry), crosswalks.py (mapping
schema), ingest.py (readiness + normalizers). Scored by ../stage3_backtest.py.
"""

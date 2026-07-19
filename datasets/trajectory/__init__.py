"""Builder for the Governance Trajectory Benchmark (GTB) -- GPS-Bench's flagship
asset (scaffold). The GTB does not exist as a download: it is CONSTRUCTED by linking
authoritative public sources (Congress.gov + BTOS + QCEW + PatentsView + PPI + AIID +
Comtrade + ...) into entries of `policy -> actors -> world state -> observed
trajectory`. Building that linked asset is the contribution.

Five headline trajectories (employment, innovation, prices, safety, trade) plus worker
mobility and domestic supply chain, each with an exact field spec, panel unit,
validation target, frozen-snapshot rule, and concordance. Labels come two ways: A =
own DiD on raw panels; B = a harvested published causal estimate (citation required).
This package is SPECIFICATION + INGESTION HARNESS: NO data, NO results until real files
land under $TRAJECTORY_DATA. See sources.py (registry), crosswalks.py (mapping schema),
ingest.py (readiness + normalizers), readiness.py (state ladder). Scored by
../stage3_backtest.py.
"""

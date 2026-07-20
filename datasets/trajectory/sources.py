#!/usr/bin/env python3
"""trajectory/sources.py -- the SOURCE REGISTRY for the Governance Trajectory
Benchmark (GTB), GPS-Bench's flagship asset. The GTB does NOT exist as a download:
there is no dataset that already contains policy -> actors -> world state ->
outcomes. It is CONSTRUCTED by linking authoritative public sources (Congress.gov +
BTOS + QCEW + PatentsView + PPI + AIID + Comtrade + ...) -- building that linked
asset is the contribution.

This registry is a SPECIFICATION: for each source it fixes the exact fields to
retrieve, the panel unit, the validation targets, the output panel, the evidence
tier, the frozen-snapshot / dedup rule, and the concordance needed to join it to
policy text. Trajectory labels come by two paths: A = own DiD/event-study on raw
panels (expensive); B = a harvested published causal estimate from the economics /
policy-evaluation literature (easier; Tier-3; citation required). Contains NO data
and produces NO results. Emits trajectory_sources.json.
"""
import os, json

HERE = os.path.dirname(os.path.abspath(__file__))

# tier 1 = official admin statistic / register; tier 2 = government survey / DB
SOURCES = {
 # ---------------- AI-adoption treatment (links proposal -> outcome) ----------------
 "btos": {
   "name": "Census Business Trends and Outlook Survey (AI-use supplement)", "agency": "Census", "tier": 2,
   "role": "treatment",
   "retrieve": ["state", "sector_naics", "period", "ai_use_rate", "ai_use_planned",
                "firm_size_class"],
   "unit": "state x NAICS x size class x period",
   "targets": ["ai_adoption_treatment_intensity"],       # a TREATMENT, not an outcome
   "output_file": "adoption_treatment.parquet",
   "concordance": "policy_provision -> NAICS sector",
   "caveat": "aggregate (state-industry-size), not firm-level; adoption exposure = "
             "treatment risk, not observed job loss",
   "access": "Census BTOS AI-use supplement tables",
 },
 # ---------------- COMPANY actor (learned from filings) ----------------
 "sec_edgar": {
   "name": "SEC EDGAR XBRL financial facts", "agency": "SEC", "tier": 1,
   "role": "actor",
   "retrieve": ["cik", "company", "concept", "period", "value", "unit"],
   "unit": "company (CIK) x financial concept x period",
   "targets": ["company_state: revenue, R&D, assets, exposure -> support/comply/relocate/redesign"],
   "output_file": "sec_edgar_facts.parquet",
   "concordance": "company name -> CIK (company_tickers.json); CIK -> LDA/PatentsView",
   "caveat": "learns the COMPANY actor state; foreign-exposure needs 10-K text parsing (segments)",
   "access": "data.sec.gov XBRL frames + companyfacts (keyless, User-Agent required)",
 },
 # ---------------- POLITICAL-COMPANY actor (lobbying behavior) ----------------
 "lda_lobbying": {
   "name": "Senate LDA lobbying disclosures", "agency": "US Senate", "tier": 1,
   "role": "actor",
   "retrieve": ["filing_uuid", "registrant", "client", "year", "period", "income", "expenses"],
   "unit": "client/registrant x issue x quarter",
   "targets": ["political behavior: lobby? on what? support/oppose; intensity ($)"],
   "output_file": "lda_lobbying.parquet",
   "concordance": "client name -> SEC CIK (company crosswalk)",
   "caveat": "learns the political behavior of the COMPANY actor; income/expenses often null",
   "access": "lda.senate.gov/api/v1 (keyless, rate-limited)",
 },
 # ---------------- employment & wages ----------------
 "qcew": {
   "name": "BLS Quarterly Census of Employment and Wages", "agency": "BLS", "tier": 1,
   "retrieve": ["area_fips", "own_code", "industry_code", "year", "qtr", "qtrly_estabs",
                "month1_emplvl", "month2_emplvl", "month3_emplvl",
                "total_qtrly_wages", "avg_wkly_wage", "disclosure_code"],
   "unit": "state/county FIPS x NAICS x quarter",
   "targets": ["employment_level", "employment_growth", "total_payroll",
               "avg_weekly_wage", "establishment_entry_exit"],
   "output_file": "employment_panel.parquet",
   "concordance": "policy_provision -> NAICS",
   "caveat": "public output is aggregated; cannot identify a firm's workers",
   "access": "downloadable quarterly single-file / by-area CSV (NAICS from 1990); "
             "open-data CSV slices cover recent ~5y",
 },
 # ---------------- worker transitions ----------------
 "qwi_j2j": {
   "name": "Census LEHD QWI + Job-to-Job Flows", "agency": "Census LEHD", "tier": 2,
   "retrieve": ["geography", "industry", "worker_group", "year", "quarter",
                "Emp", "EmpS", "HirA", "Sep", "EarnBeg", "J2J_origin", "J2J_dest", "J2JHire"],
   "unit": "state x NAICS x worker group x quarter",
   "targets": ["hires", "separations", "stable_employment", "job_creation_destruction",
               "industry_mobility", "earnings_change_around_transition"],
   "output_file": "worker_flows.parquet",
   "concordance": "SOC/O*NET occupation -> NAICS",
   "caveat": "validates the WORKER agent; QCEW validates the broader regional trajectory",
   "access": "LEHD data site + LED Extraction Tool, CSV with published schema",
 },
 # ---------------- innovation ----------------
 "patentsview": {
   "name": "USPTO PatentsView (disambiguated)", "agency": "USPTO", "tier": 2,
   "retrieve": ["patent_id", "application_id", "filing_date", "grant_date",
                "assignee_id", "assignee_name", "inventor_id", "inventor_location",
                "assignee_location", "cpc_code", "citation_backward", "citation_forward",
                "gov_interest"],
   "unit": "assignee/region x CPC family x year (or quarter)",
   "targets": ["patent_count", "citation_weighted_patents", "new_assignee_entry",
               "new_inventor_entry", "inventor_mobility", "industry_concentration",
               "cross_border_citations"],
   "output_file": "innovation_panel.parquet",
   "concordance": "organization -> PatentsView assignee (crosswalk, NOT raw name); CPC -> NAICS",
   "caveat": "patent lags are long; do NOT score innovation on a <1-2y window",
   "access": "USPTO Open Data Portal; disambiguated data through 2025-12-31; "
             "annualized + separate granted / pre-grant datasets",
 },
 "ai_patents": {
   "name": "USPTO AI Patent Dataset (AIPD)", "agency": "USPTO", "tier": 2,
   "retrieve": ["patent_id", "ai_field", "ai_score", "filing_date", "assignee_id"],
   "unit": "assignee/region x AI category x year",
   "targets": ["ai_patent_count", "ai_patent_share", "citations_to_ai_patents",
               "new_ai_assignees", "geographic_diffusion", "top_assignee_concentration"],
   "output_file": "innovation_panel.parquet",       # merged with patentsview
   "concordance": "AI category classification (document-level)",
   "caveat": "separates AI innovation from general patent growth; long lag (1-5y)",
   "access": "USPTO AI Patent Dataset (millions of classified US patent documents)",
 },
 "openalex": {
   "name": "OpenAlex scholarly works (AI research output)", "agency": "OpenAlex", "tier": 2,
   "retrieve": ["concept", "year", "works_count"],
   "unit": "AI concept x year (extendable to institution/country)",
   "targets": ["ai_publication_count", "research_growth", "diffusion"],
   "output_file": "innovation_panel.parquet",       # merged with patent innovation
   "concordance": "OpenAlex concept id; ROR/country for geo splits",
   "caveat": "publications lead patents; a research-output proxy, not commercialization",
   "access": "OpenAlex API (keyless, polite pool with mailto)",
 },
 # ---------------- prices ----------------
 "cpi": {
   "name": "BLS Consumer Price Index", "agency": "BLS", "tier": 1,
   "retrieve": ["series_id", "item_code", "area_code", "year", "period", "value"],
   "unit": "CPI item category x area x month",
   "targets": ["consumer_price_direction", "consumer_price_magnitude"],
   "output_file": "prices_panel.parquet",
   "concordance": "policy_provision -> CPI item (consumer-expenditure categories, NOT NAICS)",
   "caveat": "do NOT use aggregate CPI inflation as the label for a targeted tech policy",
   "access": "CPI databases / flat text files / BLS API (v1 no-reg low-limit, v2 registered)",
 },
 "ppi": {
   "name": "BLS Producer Price Index", "agency": "BLS", "tier": 1,
   "retrieve": ["series_id", "industry_code", "product_code", "year", "period", "value"],
   "unit": "NAICS industry or commodity x month",
   "targets": ["producer_cost", "input_price_transmission", "downstream_pass_through_rank"],
   "output_file": "prices_panel.parquet",
   "concordance": "policy_provision -> PPI industry (pc) / commodity (wp) series",
   "caveat": "PPI (NAICS) aligns with QCEW better than CPI does",
   "access": "PPI databases; pc = industry, wp = commodity; flat files + API",
 },
 # ---------------- safety ----------------
 "aiid": {
   "name": "AI Incident Database", "agency": "Responsible AI Collaborative", "tier": 2,
   "retrieve": ["incident_id", "incident_date", "report_id", "report_publish_date",
                "implicated_entities", "classifications", "harm_type", "source_url", "description"],
   "unit": "actor/sector x month/quarter",
   "targets": ["incident_occurred", "incident_category", "affected_actor",
               "affected_sector", "harm_type", "reported_mitigation", "reporting_delay"],
   "output_file": "safety_events.parquet",
   "concordance": "organization -> AIID implicated entity",
   "caveat": "curated report DB, NOT an exposure-adjusted denominator; use for "
             "occurrence/mechanism/harm/pathway, not raw-count causal safety change",
   "access": "immutable weekly snapshots (CSV/JSON/MongoDB)",
   "snapshot_rule": "FREEZE two: training = latest snapshot <= cutoff; test = later snapshot",
 },
 "nhtsa": {
   "name": "NHTSA Standing General Order ADS/ADAS crash reports", "agency": "NHTSA", "tier": 1,
   "retrieve": ["report_id", "report_version", "reporting_entity", "make", "model", "model_year",
                "system_class", "incident_date", "roadway_surface", "crash_with",
                "injury_severity", "investigation", "narrative"],
   "unit": "manufacturer/system x month",
   "targets": ["crash", "injury", "fatality", "vru_impact", "tow_away",
               "airbag_deployment", "investigation", "recall_if_linkable"],
   "output_file": "safety_events.parquet",
   "concordance": "organization -> reporting entity / make",
   "caveat": "counts are not rates; needs miles/fleet/geography denominator for per-mile",
   "access": "current ADS / Level-2 ADAS / Other CSVs + archive (pre 2025-06-16) + definitions",
   "dedup_rule": "group by report_id; keep latest report_version; flag cross-entity dupes; "
                 "mark uncertain ADS/ADAS class; preserve raw->clean mapping",
 },
 "maude": {
   "name": "FDA MAUDE / openFDA device adverse events", "agency": "FDA", "tier": 1,
   "retrieve": ["mdr_report_key", "device_name", "product_code", "manufacturer",
                "event_type", "date_received", "patient_problem", "device_problem",
                "narrative", "recall_if_linkable"],
   "unit": "device/manufacturer x month/quarter",
   "targets": ["death_reports", "serious_injury_reports", "malfunction_reports",
               "device_problem_category", "patient_problem_category", "reporting_delay", "recall"],
   "output_file": "safety_events.parquet",
   "concordance": "FDA AI-enabled-device list -> product_code/device_name/manufacturer -> MAUDE",
   "caveat": "passive surveillance: incomplete/inaccurate/delayed/biased; no causality or "
             "rate from counts alone; safety-signal trajectory only",
   "access": "monthly MDR ZIPs (base/device/patient/text/problem) OR openFDA API (CC0)",
 },
 # ---------------- trade ----------------
 "comtrade": {
   "name": "UN Comtrade bilateral merchandise trade", "agency": "UN", "tier": 2,
   "retrieve": ["reporter", "partner", "year", "month", "hs_revision", "hs_code",
                "flow", "trade_value", "net_weight", "supp_quantity", "customs_procedure"],
   "unit": "reporter x partner x HS6 x month",
   "targets": ["exports_to_restricted_destination", "exports_to_intermediary_countries",
               "destination_concentration", "unit_value_change", "quantity_change",
               "domestic_substitution", "supplier_switching", "time_to_rerouting"],
   "output_file": "trade_panel.parquet",
   "concordance": "policy_provision -> HS6 (must build a policy-specific HS concordance)",
   "caveat": "label only policy-relevant HS families as AI-compute, not all electronics",
   "access": "browser extraction + API; advanced/bulk extraction may need registration/subscription",
   "snapshot_rule": "store query params + extraction date + data version + raw + cleaned panel",
 },
 # ---------------- catastrophe analogue (mechanism library input) ----------------
 "who_don": {
   "name": "WHO Disease Outbreak News", "agency": "WHO", "tier": 2,
   "role": "analogue",
   "retrieve": ["id", "title", "publication_date", "summary"],
   "unit": "outbreak event x date",
   "targets": ["pandemic/outbreak analogue -> timeliness/coordination mechanisms (GFL)"],
   "output_file": "who_don.parquet",
   "concordance": "n/a (mechanism analogue, not a policy-effect label)",
   "caveat": "used as a MECHANISM analogue for the GFL, not a catastrophe label; "
             "EM-DAT/UCDP/GTD are token/registration-gated (not pulled)",
   "access": "who.int/api/emergencies/diseaseoutbreaknews (keyless OData)",
 },
 # ---------------- international / macro controls ----------------
 "wdi": {
   "name": "World Bank World Development Indicators", "agency": "World Bank", "tier": 2,
   "retrieve": ["country", "indicator", "year", "value"],
   "unit": "country x indicator x year",
   "targets": ["gdp", "hi_tech_exports_share", "rd_expenditure", "macro_controls"],
   "output_file": "wdi_panel.parquet",
   "concordance": "country ISO3; indicator code",
   "caveat": "macro controls / cross-country context, not a policy-effect label by itself",
   "access": "World Bank API v2 (keyless, JSON)",
 },
 # ---------------- domestic supply chain ----------------
 "bea_io": {
   "name": "BEA input-output accounts", "agency": "BEA", "tier": 1,
   "retrieve": ["industry", "commodity", "year", "use_value", "direct_requirements",
                "total_requirements"],
   "unit": "industry x industry x year",
   "targets": ["direct_exposure", "indirect_exposure", "spillover_ranking"],
   "output_file": "supply_chain.parquet",
   "concordance": "HS -> NAICS/BEA industry; policy_provision -> BEA industry",
   "caveat": "use for exposure ranking / spillover, not point price effects",
   "access": "BEA use and requirements tables",
 },
}

# the benchmark asset this package CONSTRUCTS (it is not an existing download)
BENCHMARK = "Governance Trajectory Benchmark (GTB)"

# five headline trajectories -> which OUTCOME sources feed them (treatment = btos)
TRAJECTORIES = {
 "employment": ["qcew", "qwi_j2j"],
 "innovation": ["patentsview", "ai_patents", "openalex"],
 "prices":     ["cpi", "ppi"],
 "safety":     ["aiid", "nhtsa", "maude"],
 "trade":      ["comtrade", "bea_io"],
}
TREATMENTS = ["btos"]   # AI-adoption treatment that links a proposal to its outcomes
# ACTOR-learning sources: each constructs an actor's state from real data before simulation
ACTOR_SOURCES = {"government": "congress", "company": ["sec_edgar", "lda_lobbying"],
                 "business": "btos", "workers": ["qcew", "qwi_j2j"],
                 "innovation": ["patentsview", "ai_patents", "openalex"]}

# ---- Dataset B: published causal estimates as trajectory LABELS ----
# Rather than re-running every DiD from raw panels (Dataset A, expensive), harvest
# effects already estimated in the economics / policy-evaluation literature. A
# published estimate is Tier-3 evidence (credible causal estimate from existing
# research) and is an admissible label IFF it carries a verifiable citation.
LITERATURE_ORGS = {
 "nber": "NBER working papers", "aea": "AEA journals (AER/AEJ)",
 "worldbank": "World Bank policy research", "oecd": "OECD economics/STI",
 "brookings": "Brookings", "rand": "RAND", "imf": "IMF working papers",
 "cbo": "US Congressional Budget Office",
}
# one row per harvested effect (NO fabricated estimates; every row needs a citation)
PUBLISHED_ESTIMATE_SCHEMA = ["intervention", "outcome", "population", "method",
                             "value", "unit", "ci", "horizon", "org", "citation",
                             "url", "human_verified"]

# phased order of work (from the resource map)
PHASES = {
 1: ["qcew", "ppi", "cpi", "patentsview", "aiid", "comtrade"],   # easiest, cleanest
 2: ["qwi_j2j", "ai_patents", "nhtsa", "maude", "bea_io"],       # richer but harder
 3: ["causal_episode_reconstruction"],                            # freeze -> exposure -> effect -> compare
}

# first executable milestone (narrowest defensible panel)
MVP = ["qcew", "ppi", "patentsview", "aiid", "comtrade"]   # + narrow HS semiconductor extract


def main():
    out = {
      "benchmark": BENCHMARK,
      "principle": "the GTB is CONSTRUCTED by linking authoritative sources "
                   "(Congress.gov + BTOS + QCEW + PatentsView + PPI + AIID + Comtrade "
                   "+ ...), not an existing download; every trajectory variable has a "
                   "public source, exact field spec, panel unit, validation target, "
                   "frozen-snapshot rule, and concordance; nothing is fabricated and no "
                   "result is produced until real files are present",
      "label_paths": {
        "A_raw": "raw panels -> own DiD/event-study -> trajectory (expensive)",
        "B_published": "harvested published causal estimate -> trajectory label "
                       "(easier; Tier-3; requires citation)"},
      "n_outcome_sources": len(SOURCES), "trajectories": TRAJECTORIES,
      "treatments": TREATMENTS, "literature_orgs": LITERATURE_ORGS,
      "published_estimate_schema": PUBLISHED_ESTIMATE_SCHEMA,
      "phases": PHASES, "mvp": MVP, "sources": SOURCES,
    }
    json.dump(out, open(os.path.join(HERE, "trajectory_sources.json"), "w"), indent=2)
    print(f"benchmark: {BENCHMARK}")
    print(f"sources: {len(SOURCES)}  trajectories: {len(TRAJECTORIES)}  "
          f"treatments: {TREATMENTS}  literature-orgs: {len(LITERATURE_ORGS)}  mvp: {MVP}")
    for k, s in SOURCES.items():
        snap = s.get("snapshot_rule") or s.get("dedup_rule") or ""
        print(f"  [tier{s['tier']}] {k:12s} {s['name']}")
        print(f"       unit={s['unit']}  -> {s['output_file']}")
        if snap:
            print(f"       freeze/dedup: {snap[:80]}")
    print("Saved -> trajectory_sources.json  (spec, not data)")


if __name__ == "__main__":
    main()

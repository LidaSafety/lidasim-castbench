#!/usr/bin/env python3
"""fetch_all.py -- pull REAL, targeted, keyless extracts for as many GTB sources as
possible and normalize each into the registry schema under raw/<key>/. Idempotent
(skips a source whose output already exists), robust (per-source try/except), and
honest (writes only what the API returns; no fabricated rows). Respects the BLS
public API v1 unregistered budget (~25 requests/day) by keeping series counts small.

Confirmed keyless here: QCEW (employment), BLS PPI/CPI (prices), openFDA (medical
safety), World Bank WDI (macro). Needs a key (skipped): Comtrade, PatentsView, O*NET.
Run: python fetch_all.py ; then `python ingest.py` for the SOURCE_READY count.
"""
import os, csv, json, time, urllib.request, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "raw")
UA = "GPSBench-research/1.0 (academic benchmark)"


def _get(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _get_json(url, timeout=30):
    return json.loads(_get(url, timeout))


def _write_csv(key, fname, cols, rows):
    d = os.path.join(RAW, key)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, fname), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader(); w.writerows(rows)
    return len(rows)


def _exists(key):
    d = os.path.join(RAW, key)
    return os.path.isdir(d) and any(f.endswith(".csv") for f in os.listdir(d))


# ---------------- EMPLOYMENT: QCEW ----------------
def fetch_qcew():
    inds = {"334413": "semiconductors", "334111": "computers",
            "511210": "software_publishers", "518210": "data_processing_hosting",
            "541511": "custom_programming"}
    quarters = [(y, q) for y in (2022, 2023, 2024) for q in (1, 2, 3, 4)]
    total = 0
    for naics, name in inds.items():
        for y, q in quarters:
            try:
                raw = _get(f"https://data.bls.gov/cew/data/api/{y}/{q}/industry/{naics}.csv")
            except Exception:
                continue
            text = raw.decode("utf-8", "replace").splitlines()
            rdr = list(csv.DictReader(text))
            if rdr:
                total += _write_csv("qcew", f"qcew_{naics}_{y}q{q}.csv", list(rdr[0].keys()), rdr)
            time.sleep(0.15)
    return total


# ---------------- PRICES: BLS PPI + CPI (api v1, keyless, small) ----------------
def _bls_series(series, y0, y1):
    url = f"https://api.bls.gov/publicAPI/v1/timeseries/data/{series}?startyear={y0}&endyear={y1}"
    d = _get_json(url)
    if d.get("status") != "REQUEST_SUCCEEDED":
        return []
    s = d["Results"]["series"][0]
    return [p for p in s.get("data", []) if p.get("period", "").startswith("M")]


def fetch_ppi():
    series = {"PCU334413334413": "334413", "PCU334111334111": "334111",
              "PCU511210511210": "511210", "PCU518210518210": "518210"}
    rows = []
    for sid, ind in series.items():
        try:
            for p in _bls_series(sid, 2018, 2024):
                rows.append({"series_id": sid, "industry_code": ind, "product_code": ind,
                             "year": p["year"], "period": p["period"], "value": p["value"]})
            time.sleep(0.3)
        except Exception:
            continue
    return _write_csv("ppi", "ppi_industries.csv",
                      ["series_id", "industry_code", "product_code", "year", "period", "value"], rows) if rows else 0


def fetch_cpi():
    # all-items + IT commodities/services (real CPI-U series)
    series = {"CUUR0000SA0": "SA0", "CUUR0000SEEE": "SEEE", "CUUR0000SERA": "SERA"}
    rows = []
    for sid, item in series.items():
        try:
            for p in _bls_series(sid, 2018, 2024):
                rows.append({"series_id": sid, "item_code": item, "area_code": "0000",
                             "year": p["year"], "period": p["period"], "value": p["value"]})
            time.sleep(0.3)
        except Exception:
            continue
    return _write_csv("cpi", "cpi_series.csv",
                      ["series_id", "item_code", "area_code", "year", "period", "value"], rows) if rows else 0


# ---------------- SAFETY: openFDA device adverse events (MAUDE) ----------------
def fetch_maude():
    rows = []
    # keyless openFDA caps limit at 100 without an api_key; page in 100s
    for skip in range(0, 600, 100):
        try:
            url = ("https://api.fda.gov/device/event.json?"
                   f"search=date_received:[20200101+TO+20241231]&limit=100&skip={skip}")
            d = _get_json(url)
        except Exception:
            break
        for r in d.get("results", []):
            dev = (r.get("device") or [{}])[0]
            txt = (r.get("mdr_text") or [{}])
            rows.append({
                "mdr_report_key": r.get("mdr_report_key"),
                "device_name": dev.get("brand_name") or dev.get("generic_name"),
                "product_code": dev.get("device_report_product_code"),
                "manufacturer": dev.get("manufacturer_d_name"),
                "event_type": r.get("event_type"),
                "date_received": r.get("date_received"),
                "patient_problem": ";".join(str(x) for x in (r.get("patient_problem_flag") or []) if x),
                "device_problem": ";".join(str(x) for x in (r.get("product_problems") or []) if x),
                "narrative": (txt[0].get("text", "")[:200] if txt else ""),
                "recall_if_linkable": "",
            })
        time.sleep(0.3)
    cols = ["mdr_report_key", "device_name", "product_code", "manufacturer", "event_type",
            "date_received", "patient_problem", "device_problem", "narrative", "recall_if_linkable"]
    return _write_csv("maude", "openfda_device_events.csv", cols, rows) if rows else 0


# ---------------- MACRO: World Bank WDI ----------------
def fetch_wdi():
    indicators = {"NY.GDP.MKTP.CD": "gdp_usd", "TX.VAL.TECH.MF.ZS": "hitech_exports_pct",
                  "GB.XPD.RSDV.GD.ZS": "rd_pct_gdp", "IT.NET.USER.ZS": "internet_users_pct"}
    countries = "USA;CHN;JPN;DEU;KOR;GBR;FRA;IND;TWN;NLD"
    rows = []
    for ind, name in indicators.items():
        try:
            url = (f"https://api.worldbank.org/v2/country/{countries}/indicator/{ind}"
                   f"?format=json&date=2010:2024&per_page=1000")
            d = _get_json(url)
            series = d[1] if isinstance(d, list) and len(d) > 1 and d[1] else []
            for p in series:
                if p.get("value") is not None:
                    rows.append({"country": p["countryiso3code"], "indicator": ind,
                                 "year": p["date"], "value": p["value"]})
            time.sleep(0.2)
        except Exception:
            continue
    return _write_csv("wdi", "wdi_panel.csv", ["country", "indicator", "year", "value"], rows) if rows else 0


# ---------------- INNOVATION: OpenAlex AI research output ----------------
def fetch_openalex():
    # AI-related concepts: artificial intelligence, machine learning, deep learning, NLP
    concepts = {"C154945302": "artificial_intelligence", "C119857082": "machine_learning",
                "C108583219": "deep_learning", "C204321447": "natural_language_processing"}
    rows = []
    for cid, name in concepts.items():
        try:
            url = (f"https://api.openalex.org/works?filter=concepts.id:{cid},"
                   "from_publication_date:2012-01-01&group_by=publication_year"
                   "&mailto=research@example.edu")
            d = _get_json(url)
            for g in d.get("group_by", []):
                rows.append({"concept": name, "year": g["key"], "works_count": g["count"]})
            time.sleep(0.3)
        except Exception:
            continue
    return _write_csv("openalex", "openalex_ai_works.csv",
                      ["concept", "year", "works_count"], rows) if rows else 0


# ---------------- TRADE: UN Comtrade (needs subscription key) ----------------
def _comtrade_key():
    k = os.environ.get("COMTRADE_KEY")
    if k:
        return k.strip()
    return open(os.path.expanduser("~/anthropic-key/comtrade-apikey.txt")).read().strip()


def _comtrade_call(key, freq, reporter, partner, cmd, period):
    url = (f"https://comtradeapi.un.org/data/v1/get/C/{freq}/HS?"
           f"reporterCode={reporter}&period={period}&partnerCode={partner}"
           f"&cmdCode={cmd}&flowCode=X,M")
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                               "Ocp-Apim-Subscription-Key": key})
    try:
        d = json.load(urllib.request.urlopen(req, timeout=60))
    except Exception:
        return []
    out = []
    for r in d.get("data", []):
        out.append({
            "reporter": r.get("reporterISO") or r.get("reporterDesc") or r.get("reporterCode"),
            "partner": r.get("partnerISO") or r.get("partnerDesc") or r.get("partnerCode"),
            "year": r.get("refYear"), "month": r.get("refMonth"),
            "hs_revision": "HS", "hs_code": r.get("cmdCode"),
            "flow": r.get("flowCode"), "trade_value": r.get("primaryValue"),
            "net_weight": r.get("netWgt"), "supp_quantity": r.get("qty"),
            "customs_procedure": r.get("customsCode"),
        })
    return out


def fetch_comtrade():
    key = _comtrade_key()
    cmd = "8542,8471,8523,8486"        # ICs, ADP machines, storage, semiconductor mfg equipment
    annual = "2017,2018,2019,2020,2021,2022,2023"
    partners_by = "156,490,458,704,702,484,528,410,344,392"  # CN,TW,MY,VN,SG,MX,NL,KR,HK,JP
    # global chip-supply-chain reporters (M49 codes)
    reporters = {"842": "USA", "156": "CHN", "490": "TWN", "528": "NLD",
                 "410": "KOR", "392": "JPN", "702": "SGP"}
    rows = []
    # A) full US detail: World + each key partner (rerouting)
    rows += _comtrade_call(key, "A", "842", "0", cmd, annual); time.sleep(1)
    rows += _comtrade_call(key, "A", "842", partners_by, cmd, annual); time.sleep(1)
    # B) multi-reporter detail -> global chip-supply-chain view (annual only; monthly
    #    is premium-gated on this key and returns nothing)
    for rc in reporters:
        if rc == "842":
            continue
        rows += _comtrade_call(key, "A", rc, partners_by, cmd, annual); time.sleep(1)
    # de-dupe on the natural key
    seen, uniq = set(), []
    for r in rows:
        k = (r["reporter"], r["partner"], r["year"], r["hs_code"], r["flow"])
        if k not in seen:
            seen.add(k); uniq.append(r)
    cols = ["reporter", "partner", "year", "month", "hs_revision", "hs_code",
            "flow", "trade_value", "net_weight", "supp_quantity", "customs_procedure"]
    return _write_csv("comtrade", "comtrade_ai_compute.csv", cols, uniq) if uniq else 0


# ---------------- SAFETY (vehicle): NHTSA Standing General Order ----------------
def _pick(header, *keywords):
    """Return the first header column whose lowercased name contains all keywords of any group."""
    for col in header:
        cl = col.lower()
        for group in keywords:
            if all(k in cl for k in group):
                return col
    return None


def fetch_nhtsa():
    base = "https://static.nhtsa.gov/odi/ffdd/sgo-2021-01/"
    files = {"ADS": "SGO-2021-01_Incident_Reports_ADS.csv",
             "ADAS": "SGO-2021-01_Incident_Reports_ADAS.csv",
             "OTHER": "SGO-2021-01_Incident_Reports_OTHER.csv"}
    rows = []
    for sysclass, fn in files.items():
        try:
            text = _get(base + fn).decode("utf-8", "replace").splitlines()
        except Exception:
            continue
        rdr = list(csv.DictReader(text))
        if not rdr:
            continue
        h = list(rdr[0].keys())
        c = {
            "report_id": _pick(h, ["report", "id"]),
            "report_version": _pick(h, ["report", "version"]),
            "reporting_entity": _pick(h, ["reporting", "entity"]),
            "make": _pick(h, ["make"]) or "Make",
            "model": _pick(h, ["model"]) or "Model",
            "model_year": _pick(h, ["model", "year"]),
            "incident_date": _pick(h, ["incident", "date"]),
            "roadway_surface": _pick(h, ["roadway", "surface"], ["surface"]),
            "crash_with": _pick(h, ["crash", "with"], ["contact", "area"]),
            "injury_severity": _pick(h, ["highest", "injury"], ["injury", "severity"]),
            "investigation": _pick(h, ["investigat"]),
            "narrative": _pick(h, ["narrative"]),
        }
        for r in rdr:
            rows.append({k: (r.get(src, "") if src else "") for k, src in c.items()}
                        | {"system_class": sysclass})
        time.sleep(0.3)
    cols = ["report_id", "report_version", "reporting_entity", "make", "model",
            "model_year", "system_class", "incident_date", "roadway_surface",
            "crash_with", "injury_severity", "investigation", "narrative"]
    return _write_csv("nhtsa", "nhtsa_sgo_incidents.csv", cols, rows) if rows else 0


# ---------------- WORKER TRANSITIONS: Census QWI ----------------
def _keyfile(name):
    k = os.environ.get(name.upper().replace("-", "_"))
    if k:
        return k.strip()
    return open(os.path.expanduser(f"~/anthropic-key/{name}.txt")).read().strip()


def fetch_qwi():
    key = _keyfile("census-api-key")
    inds = ["3344", "5112", "5415", "5182"]     # semiconductors, software, computer svcs, data proc
    states = ["06", "48", "53", "36", "25", "51"]   # CA, TX, WA, NY, MA, VA (state:* unsupported)
    quarters = [f"{y}-Q{q}" for y in (2022, 2023) for q in (1, 2, 3, 4)]
    rows = []
    for st in states:
        for ind in inds:
            for t in quarters:
                url = ("https://api.census.gov/data/timeseries/qwi/sa?"
                       f"get=Emp,EmpS,HirA,Sep,EarnBeg&for=state:{st}&"
                       f"time={t}&industry={ind}&ownercode=A05&seasonadj=U&sex=0&agegrp=A00"
                       f"&education=E0&race=A0&ethnicity=A0&firmage=0&firmsize=0&key={key}")
                try:
                    arr = _get_json(url)
                except Exception:
                    continue
                hdr = arr[0]
                for rec in arr[1:]:
                    d = dict(zip(hdr, rec))
                    y, q = t.split("-Q")
                    rows.append({"geography": d.get("state"), "industry": ind, "worker_group": "all",
                                 "year": y, "quarter": q, "Emp": d.get("Emp"), "EmpS": d.get("EmpS"),
                                 "HirA": d.get("HirA"), "Sep": d.get("Sep"), "EarnBeg": d.get("EarnBeg"),
                                 "J2J_origin": "", "J2J_dest": "", "J2JHire": ""})
                time.sleep(0.1)
    cols = ["geography", "industry", "worker_group", "year", "quarter", "Emp", "EmpS",
            "HirA", "Sep", "EarnBeg", "J2J_origin", "J2J_dest", "J2JHire"]
    return _write_csv("qwi_j2j", "qwi_worker_flows.csv", cols, rows) if rows else 0


# ---------------- SUPPLY CHAIN: BEA input-output ----------------
def fetch_bea_io():
    key = _keyfile("bea-api-key")
    rows = []
    # TableID 61 = Total Requirements (Industry-by-Industry, Summary); 259 = Use of Commodities
    for table, valcol in (("61", "total_requirements"), ("259", "use_value")):
        for year in ("2020", "2021", "2022"):
            url = (f"https://apps.bea.gov/api/data/?UserID={key}&method=GetData"
                   f"&datasetname=InputOutput&TableID={table}&Year={year}&ResultFormat=JSON")
            try:
                d = _get_json(url)
                res = d["BEAAPI"]["Results"]
                res = res[0] if isinstance(res, list) else res
                recs = res["Data"]
            except Exception:
                continue
            for r in recs:
                rows.append({"industry": r.get("RowCode"), "commodity": r.get("ColCode"),
                             "year": r.get("Year") or year,
                             "use_value": r.get("DataValue") if valcol == "use_value" else "",
                             "direct_requirements": "",
                             "total_requirements": r.get("DataValue") if valcol == "total_requirements" else ""})
            time.sleep(0.3)
    cols = ["industry", "commodity", "year", "use_value", "direct_requirements", "total_requirements"]
    return _write_csv("bea_io", "bea_io_tables.csv", cols, rows) if rows else 0


# ---------------- SAFETY (general): AI Incident Database snapshot ----------------
# A fixed, dated immutable snapshot (frozen-snapshot rule). Update the URL to advance.
AIID_SNAPSHOT = ("https://pub-72b2b2fc36ec423189843747af98f80e.r2.dev/"
                 "backup-20260713110347.tar.bz2")


def fetch_aiid():
    import tarfile
    d = os.path.join(RAW, "aiid")
    os.makedirs(d, exist_ok=True)
    tarp = os.path.join(d, "snapshot.tar.bz2")
    if not os.path.exists(tarp):
        try:
            data = _get(AIID_SNAPSHOT, timeout=180)
            open(tarp, "wb").write(data)
        except Exception:
            return 0
    # extract the ready-made incidents.csv from the mongodump snapshot
    member = "mongodump_full_snapshot/incidents.csv"
    with tarfile.open(tarp, "r:bz2") as t:
        f = t.extractfile(member)
        text = f.read().decode("utf-8", "replace").splitlines()
    src = list(csv.DictReader(text))
    rows = []
    for r in src:
        rows.append({
            "incident_id": r.get("incident_id"),
            "incident_date": r.get("date"),
            "report_id": (r.get("reports") or "").strip("[]").split(",")[0].strip() if r.get("reports") else "",
            "report_publish_date": "",
            "implicated_entities": " | ".join(x for x in [r.get("Alleged deployer of AI system"),
                                    r.get("Alleged developer of AI system")] if x),
            "classifications": "",
            "harm_type": r.get("Alleged harmed or nearly harmed parties"),
            "source_url": "", "description": (r.get("description") or "")[:200],
        })
    cols = ["incident_id", "incident_date", "report_id", "report_publish_date",
            "implicated_entities", "classifications", "harm_type", "source_url", "description"]
    return _write_csv("aiid", "aiid_incidents.csv", cols, rows) if rows else 0


# ---------------- COMPANY actor: SEC EDGAR ----------------
def fetch_sec_edgar():
    concepts = {"Revenues": "revenue", "ResearchAndDevelopmentExpense": "rnd",
                "Assets": "assets", "NetIncomeLoss": "net_income"}
    periods = ["CY2019", "CY2020", "CY2021", "CY2022", "CY2023"]
    rows = []
    for concept, label in concepts.items():
        for per in periods:
            url = f"https://data.sec.gov/api/xbrl/frames/us-gaap/{concept}/USD/{per}.json"
            try:
                d = _get_json(url)
            except Exception:
                continue
            for r in d.get("data", []):
                rows.append({"cik": r.get("cik"), "company": r.get("entityName"),
                             "concept": label, "period": per,
                             "value": r.get("val"), "unit": "USD"})
            time.sleep(0.2)
    return _write_csv("sec_edgar", "sec_edgar_facts.csv",
                      ["cik", "company", "concept", "period", "value", "unit"], rows) if rows else 0


# ---------------- POLITICAL-COMPANY actor: Senate LDA lobbying ----------------
def fetch_lda():
    rows = []
    for year in (2021, 2022, 2023, 2024):
        page = 1
        while page <= 12:     # fuller AI-lobbying coverage for a fair ground truth
            url = ("https://lda.senate.gov/api/v1/filings/?"
                   f"filing_year={year}&filing_specific_lobbying_issues=artificial%20intelligence"
                   f"&page_size=100&page={page}")
            try:
                d = _get_json(url)
            except Exception:
                break
            for r in d.get("results", []):
                rows.append({
                    "filing_uuid": r.get("filing_uuid"),
                    "registrant": (r.get("registrant") or {}).get("name"),
                    "client": (r.get("client") or {}).get("name"),
                    "year": year, "period": r.get("filing_period"),
                    "income": r.get("income"), "expenses": r.get("expenses")})
            if not d.get("next"):
                break
            page += 1
            time.sleep(0.4)
    return _write_csv("lda_lobbying", "lda_ai_lobbying.csv",
                      ["filing_uuid", "registrant", "client", "year", "period",
                       "income", "expenses"], rows) if rows else 0


# ---------------- catastrophe analogue: WHO Disease Outbreak News ----------------
def fetch_who():
    try:
        d = _get_json("https://www.who.int/api/emergencies/diseaseoutbreaknews")
    except Exception:
        return 0
    rows = []
    for r in d.get("value", []):
        rows.append({"id": r.get("Id"), "title": r.get("Title"),
                     "publication_date": (r.get("PublicationDateAndTime") or "")[:10],
                     "summary": (r.get("Summary") or "")[:200]})
    return _write_csv("who_don", "who_don.csv",
                      ["id", "title", "publication_date", "summary"], rows) if rows else 0


SOURCES = {"qcew": fetch_qcew, "ppi": fetch_ppi, "cpi": fetch_cpi,
           "maude": fetch_maude, "wdi": fetch_wdi, "openalex": fetch_openalex,
           "comtrade": fetch_comtrade, "nhtsa": fetch_nhtsa,
           "qwi_j2j": fetch_qwi, "bea_io": fetch_bea_io, "aiid": fetch_aiid,
           "sec_edgar": fetch_sec_edgar, "lda_lobbying": fetch_lda, "who_don": fetch_who}


def main():
    results = {}
    for key, fn in SOURCES.items():
        if _exists(key) and key != "ppi":     # ppi refresh to multi-industry
            results[key] = "exists (skipped)"
            continue
        try:
            n = fn()
            results[key] = f"{n} rows"
        except Exception as e:
            results[key] = f"ERROR {type(e).__name__}: {e}"
    print("=" * 60)
    print("  REAL DATASET PULL (keyless sources)")
    print("=" * 60)
    for k, v in results.items():
        print(f"  {k:8s}: {v}")
    json.dump(results, open(os.path.join(HERE, "fetch_all_results.json"), "w"), indent=2)
    print("Saved -> fetch_all_results.json  (raw data under raw/, gitignored)")


if __name__ == "__main__":
    main()

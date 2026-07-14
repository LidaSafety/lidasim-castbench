#!/usr/bin/env python3
"""coverage_check.py -- taxonomy-coverage / exhaustiveness test for the 7 pathways.

Concern: are the seven governance-failure pathways the *right* set, or do they
force-fit? We test this against an EXTERNAL event dataset (real AI Incident
Database incidents, each with a verbatim excerpt and URL) using a classifier
that is given an explicit escape hatch: it may answer "other" when an incident
is NOT primarily a governance-mechanism failure. We then report

  - coverage    : fraction of incidents that map to one of the 7 pathways
  - spread      : how many of the 7 pathways are actually used (none vestigial)
  - residual    : the incidents sent to "other" (what the taxonomy does not cover)

Cast's pathways are a GOVERNANCE-MECHANISM lens (which closure link failed), not
a harm-type taxonomy, so "other" is the honest and expected label for incidents
with no failed governance closure link. Deterministic escape option; LLM judge.
The AI Incident Database sample here (n=26) is the offline external set; AIAAIC
(~1009 incidents) and the OECD AI Incidents Monitor are the stated scale-up
corpora (not bulk-classified here -- reported as a cap, not silently dropped).
"""
import os, csv, json, re, urllib.request, collections

MODEL = os.environ.get("AGENT_MODEL", "claude-sonnet-4-6")
HERE = os.path.dirname(os.path.abspath(__file__))
PATHWAYS = ["foreign_free_riding", "enforcement_gap", "capability_leakage",
            "open_proliferation", "governance_lag", "rivalry_acceleration", "systemic_dependency"]
DEFS = (
 "foreign_free_riding: the decisive actor operates outside the regulating jurisdiction; "
 "enforcement_gap: a violation is observable but no authority can impose consequences; "
 "capability_leakage: a covered holder loses control of a capability to a specific uncovered actor; "
 "open_proliferation: a capability enters a public, unbounded channel so revocation cannot reach copies; "
 "governance_lag: the hazard changes faster than the institution's evaluate-and-respond cycle; "
 "rivalry_acceleration: actors cannot verify reciprocal restraint, so each accelerates; "
 "systemic_dependency: many actors converge on one shared component with no fallback, so one fault cascades."
)


def anthropic(prompt, max_tokens=200):
    body = {"model": MODEL, "max_tokens": max_tokens, "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request("https://api.anthropic.com/v1/messages",
        data=json.dumps(body).encode(),
        headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01",
                 "content-type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=120) as r:
        d = json.loads(r.read().decode("utf-8", "replace"))
    return "".join(b.get("text", "") for b in d.get("content", []))


def classify(summary, excerpt):
    p = ("You are auditing whether a governance-failure taxonomy is exhaustive. "
         "Read one real AI incident and decide which SINGLE governance-failure pathway, if any, "
         "its mechanism instantiates. The pathways (each is a distinct failed governance closure link):\n"
         f"{DEFS}\n\n"
         "IMPORTANT: answer \"other\" if the incident is NOT primarily a governance-mechanism failure "
         "-- e.g. a pure product bias/quality/privacy harm with no identifiable governance rule whose "
         "closure link failed. Do not force a fit.\n\n"
         f"Incident summary: {summary}\nVerbatim excerpt: {excerpt}\n\n"
         'Return ONLY JSON: {"pathway":"<one of the 7 or other>","why":"<short>"}.')
    o = anthropic(p)
    m = re.search(r"\{.*\}", o, re.S)
    try:
        d = json.loads(m.group(0)); lab = str(d.get("pathway", "")).lower().strip()
        return (lab if lab in PATHWAYS else "other"), d.get("why", "")
    except Exception:
        return "other", o[:100]


def main():
    rows = list(csv.DictReader(open(os.path.join(HERE, "silver_benchmark.csv"))))
    covered, results, dist = 0, [], collections.Counter()
    for r in rows:
        lab, why = classify(r["incident_summary"], r["source_excerpt"])
        dist[lab] += 1
        covered += (lab != "other")
        results.append({"id": r["source_incident_id"], "url": r["source_url"],
                        "assigned": lab, "why": why})
        print(f"  {r['source_incident_id']:>6}  {lab:20s}  {r['incident_summary'][:60]}")
    n = len(rows)
    out = {"model": MODEL, "source": "AI Incident Database (offline sample)", "n": n,
           "coverage": round(covered / n, 3), "covered": covered,
           "pathways_used": sum(1 for p in PATHWAYS if dist[p] > 0),
           "distribution": dict(dist),
           "residual_other": [x for x in results if x["assigned"] == "other"],
           "scale_up_corpora": {"AIAAIC": "~1009 incidents (Sep 2024)",
                                "OECD AI Incidents Monitor": "no bulk export; policy-curated"},
           "results": results}
    json.dump(out, open(os.path.join(HERE, "coverage_check_results.json"), "w"), indent=2)
    print(f"\ncoverage: {covered}/{n} = {out['coverage']}  (mapped to one of the 7 pathways)")
    print(f"pathways used: {out['pathways_used']}/7   distribution: {dict(dist)}")
    print(f"residual 'other': {len(out['residual_other'])}")
    print("Saved -> coverage_check_results.json")


if __name__ == "__main__":
    main()

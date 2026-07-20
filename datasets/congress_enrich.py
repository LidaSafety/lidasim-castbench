#!/usr/bin/env python3
"""congress_enrich.py -- enrich the real GTB proposal register with each bill's
sponsor, party, state, policy area, introduced date, and cosponsor count from the
Congress.gov API (the actor + timing dimensions the GTB needs). Reads the key inline
from ~/anthropic-key/congress-gov-key.txt (never printed/committed). Updates
gtb_proposal_register.json in place; no fabricated fields.
"""
import os, json, time, urllib.request, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
REGISTER = os.path.join(HERE, "gtb_proposal_register.json")
API = "https://api.congress.gov/v3"
UA = "GPSBench-research/1.0 (academic benchmark)"


def _key():
    k = os.environ.get("CONGRESS_API_KEY")
    if k:
        return k.strip()
    with open(os.path.expanduser("~/anthropic-key/congress-gov-key.txt")) as f:
        return f.read().strip()


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def main():
    key = _key()
    reg = json.load(open(REGISTER))
    bills = reg["bills"]
    enriched = 0
    for b in bills:
        if b.get("sponsor_party"):     # idempotent
            continue
        q = urllib.parse.urlencode({"format": "json", "api_key": key})
        url = f"{API}/bill/{b['congress']}/{b['type'].lower()}/{b['number']}?{q}"
        try:
            d = _get(url).get("bill", {})
        except Exception:
            continue
        sp = (d.get("sponsors") or [{}])[0]
        b["introduced_date"] = d.get("introducedDate")
        b["policy_area"] = (d.get("policyArea") or {}).get("name")
        b["sponsor"] = sp.get("fullName")
        b["sponsor_party"] = sp.get("party")
        b["sponsor_state"] = sp.get("state")
        b["cosponsor_count"] = (d.get("cosponsors") or {}).get("count")
        enriched += 1
        time.sleep(0.15)
    # summary distributions
    parties = {}
    areas = {}
    for b in bills:
        parties[b.get("sponsor_party")] = parties.get(b.get("sponsor_party"), 0) + 1
        areas[b.get("policy_area")] = areas.get(b.get("policy_area"), 0) + 1
    reg["sponsor_party_distribution"] = parties
    reg["policy_area_distribution"] = areas
    json.dump(reg, open(REGISTER, "w"), indent=2)
    print(f"enriched {enriched} bills")
    print(f"sponsor party: {parties}")
    print(f"policy areas: {dict(sorted(areas.items(), key=lambda x: -x[1])[:8])}")


if __name__ == "__main__":
    main()

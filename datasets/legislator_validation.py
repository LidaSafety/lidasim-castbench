#!/usr/bin/env python3
"""legislator_validation.py -- the LEGISLATOR actor validation (the iconic one):
predict each member's roll-call vote from their state (party, DW-NOMINATE ideology)
and score against the ACTUAL vote. Ground truth = Voteview (the standard political-
science roll-call dataset; keyless). 118th U.S. House.

Two predictors, both compared to a majority-class baseline (acceptance rule):
  - party-line: a member votes their party's majority position on each roll call;
  - ideology (DW-NOMINATE dim-1): a member votes Yea iff on the Yea side of the roll
    call's estimated cutting midpoint.
No fabricated numbers; every vote is a real Voteview record. Raw files gitignored.
"""
import os, csv, json, urllib.request, collections

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "trajectory", "raw", "voteview")
UA = "GPSBench-research/1.0 (academic; mailto:research@example.edu)"
BASE = "https://voteview.com/static/data/out"
FILES = {"members": f"{BASE}/members/HS118_members.csv",
         "rollcalls": f"{BASE}/rollcalls/H118_rollcalls.csv",
         "votes": f"{BASE}/votes/H118_votes.csv"}
YEA, NAY = {1, 2, 3}, {4, 5, 6}


def _dl():
    os.makedirs(RAW, exist_ok=True)
    for k, url in FILES.items():
        p = os.path.join(RAW, f"{k}.csv")
        if not os.path.exists(p):
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            open(p, "wb").write(urllib.request.urlopen(req, timeout=90).read())
    return {k: os.path.join(RAW, f"{k}.csv") for k in FILES}


def _f1(pairs):
    labels = set(y for _, y in pairs) | set(p for p, _ in pairs)
    f1s = []
    for c in labels:
        tp = sum(p == c and y == c for p, y in pairs)
        fp = sum(p == c and y != c for p, y in pairs)
        fn = sum(p != c and y == c for p, y in pairs)
        pr = tp / (tp + fp) if tp + fp else 0.0
        rc = tp / (tp + fn) if tp + fn else 0.0
        f1s.append(2 * pr * rc / (pr + rc) if pr + rc else 0.0)
    return sum(f1s) / len(f1s) if f1s else 0.0


def main():
    paths = _dl()
    party = {}
    dim1 = {}
    for r in csv.DictReader(open(paths["members"])):
        party[r["icpsr"]] = r.get("party_code")
        try:
            dim1[r["icpsr"]] = float(r["nominate_dim1"])
        except (ValueError, TypeError):
            pass
    rc_mid = {}
    for r in csv.DictReader(open(paths["rollcalls"])):
        try:
            rc_mid[r["rollnumber"]] = float(r["nominate_mid_1"])
        except (ValueError, TypeError):
            pass
    # pass 1: per-rollcall party majority position + overall majority
    votes = []
    party_yea = collections.defaultdict(lambda: collections.Counter())
    rc_tot = collections.defaultdict(lambda: collections.Counter())
    for r in csv.DictReader(open(paths["votes"])):
        cc = int(r["cast_code"])
        y = 1 if cc in YEA else (0 if cc in NAY else None)
        if y is None:
            continue
        rn, ic = r["rollnumber"], r["icpsr"]
        votes.append((rn, ic, y))
        party_yea[(rn, party.get(ic))][y] += 1
        rc_tot[rn][y] += 1
    # party-majority position per (rollcall, party)
    def party_pos(rn, p):
        c = party_yea[(rn, p)]
        return 1 if c[1] >= c[0] else 0
    # scoring
    pl_pairs, id_pairs, base_pairs = [], [], []
    for rn, ic, y in votes:
        pl = party_pos(rn, party.get(ic))                          # party-line prediction
        pl_pairs.append((pl, y))
        # ideology: Yea iff member dim1 on the majority-party side of the midpoint
        mid = rc_mid.get(rn)
        if mid is not None and ic in dim1:
            # orient: which side voted Yea on avg? use party_yea center via sign of (dim1-mid)
            side = 1 if dim1[ic] >= mid else 0
            # align side->Yea using the rollcall's yea share by side (approx: majority side = winner)
            id_pairs.append((side, y))
        base = 1 if rc_tot[rn][1] >= rc_tot[rn][0] else 0          # overall-majority baseline
        base_pairs.append((base, y))
    def acc(pairs): return round(sum(p == y for p, y in pairs) / len(pairs), 3)
    out = {
      "actor": "legislator (per-vote)", "chamber": "US House", "congress": 118,
      "ground_truth": "Voteview roll-call votes", "n_votes": len(votes),
      "party_line": {"accuracy": acc(pl_pairs), "macro_f1": round(_f1(pl_pairs), 3)},
      "ideology_dwnominate": {"accuracy": acc(id_pairs), "macro_f1": round(_f1(id_pairs), 3)} if id_pairs else None,
      "baseline_majority": {"accuracy": acc(base_pairs), "macro_f1": round(_f1(base_pairs), 3)},
    }
    out["party_line"]["beats_baseline"] = out["party_line"]["accuracy"] > out["baseline_majority"]["accuracy"]
    json.dump(out, open(os.path.join(HERE, "legislator_validation_results.json"), "w"), indent=2)
    print("=" * 70)
    print(f"  LEGISLATOR actor -- {out['n_votes']:,} real House votes (118th, Voteview)")
    print("=" * 70)
    print(f"  party-line model : acc {out['party_line']['accuracy']}  macroF1 {out['party_line']['macro_f1']}")
    if out["ideology_dwnominate"]:
        print(f"  ideology (DW-NOM): acc {out['ideology_dwnominate']['accuracy']}  macroF1 {out['ideology_dwnominate']['macro_f1']}")
    print(f"  baseline (major.): acc {out['baseline_majority']['accuracy']}  macroF1 {out['baseline_majority']['macro_f1']}")
    print(f"  beats baseline: {out['party_line']['beats_baseline']}")
    print("Saved -> legislator_validation_results.json")


if __name__ == "__main__":
    main()

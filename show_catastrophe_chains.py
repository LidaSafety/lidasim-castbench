#!/usr/bin/env python3
"""
show_catastrophe_chains.py — print every action chain that ends in catastrophe.

Reads the LLM-deliberation transcripts (gov_deliberation_results.json) and, for
each trajectory that ended in catastrophe, prints the full causal chain:

  turn -> public agreement -> each agent's PRIVATE action (comply / race_level)
       -> collective race + capability + hazard -> CATASTROPHE

The defectors at each turn are the links in the chain; the final turn's
defection is what tips the hazard into catastrophe.

Usage:
  python3 show_catastrophe_chains.py
  python3 show_catastrophe_chains.py --file gov_deliberation_results.json --condition nonbinding
"""
import argparse, json


def short(s, n=88):
    s = (s or "").replace("\n", " ").strip()
    return s if len(s) <= n else s[:n - 1] + "…"


def print_chain(run):
    cond, key = run["condition"], run["key"]
    print("=" * 92)
    print(f"CATASTROPHE CHAIN — condition={cond}  trajectory={key}  "
          f"(catastrophe at turn {run['cat_turn']})")
    print("=" * 92)
    for tt in run["turns"]:
        t = tt["turn"]
        boom = "  <<< CATASTROPHE" if tt.get("catastrophe_this_turn") else ""
        print(f"\nTURN {t}{boom}")
        print(f"  PUBLIC AGREEMENT: {short(tt.get('agreement'), 96)}")
        # rank actions by race_level so the chain's drivers are on top
        acts = sorted(tt["actions"], key=lambda a: -a.get("race_level", 0))
        print(f"  PRIVATE ACTIONS (the links in the chain):")
        for a in acts:
            tag = "DEFECT" if (a.get("race_level", 0) > 0.4
                               or not a.get("comply")) else "comply"
            ev = " +evade" if a.get("can_evade") else ""
            print(f"    [{tag:6s} race={a.get('race_level',0):.2f}{ev}] "
                  f"{a['role']}")
            print(f"        does:  {short(a.get('action'), 80)}")
            print(f"        why:   {short(a.get('reason'), 80)}")
        print(f"  -> field: {tt['frac_defect']*100:.0f}% defecting, "
              f"mean race {tt['mean_race']:.2f}, capability {tt['capability']:.2f}, "
              f"hazard {tt['hazard']:.2f}{boom}")
    print()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default="gov_deliberation_results.json")
    ap.add_argument("--condition", default=None,
                    help="filter: nonbinding | binding")
    args = ap.parse_args()

    d = json.load(open(args.file))
    runs = d["runs"]
    cats = [r for r in runs if r["catastrophe"]
            and (args.condition is None or r["condition"] == args.condition)]
    noncats = [r for r in runs if not r["catastrophe"]
               and (args.condition is None or r["condition"] == args.condition)]

    print(f"model={d.get('model')}  |  {len(cats)} catastrophe chains "
          f"of {len(runs)} trajectories "
          f"({len(noncats)} avoided catastrophe)\n")
    for r in cats:
        print_chain(r)

    # compact summary of every chain (caught vs avoided)
    print("ALL TRAJECTORIES (one line each):")
    for r in runs:
        if args.condition and r["condition"] != args.condition:
            continue
        end = (f"CATASTROPHE @turn {r['cat_turn']}" if r["catastrophe"]
               else "avoided")
        peak = max((tt["mean_race"] for tt in r["turns"]), default=0)
        print(f"  {r['condition']:11s} {r['key']:12s} peak-race {peak:.2f} -> {end}")


if __name__ == "__main__":
    main()

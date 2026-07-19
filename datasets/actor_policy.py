#!/usr/bin/env python3
"""actor_policy.py -- SCAFFOLD for the GPSBench actor-behavior benchmark: model
each actor as a data-grounded behavioral policy (observed state -> action, scored
against the REAL historical action), trained on earlier episodes and tested on
later ones. This is the schema + evaluation HARNESS only. It ships with NO real
actor states, actions, or outcomes and produces NO benchmark result --- those must
be assembled from Congress.gov, SEC EDGAR, the LDA lobbying DB, Census BTOS, BLS
QCEW, the Federal Register, etc. (see paper/gpsbench_outline.md sec.13). Nothing
here is fabricated: the registry lists the six v1 priority actor types and their
legal action spaces; every episode field is left for real data.

Four linked tables (see outline): actor, actor-state, actor-action, outcome.
Split is TEMPORAL: train on episodes with cutoff_date < split, test on >= split.
"""
import os, json

HERE = os.path.dirname(os.path.abspath(__file__))
EPISODES_FILE = os.environ.get("ACTOR_EPISODES", os.path.join(HERE, "actor_episodes.json"))

# six v1 priority actor types -> legal action space + real-data label source
ACTORS = {
 "legislator":     {"actions": ["cosponsor", "support", "oppose", "amend", "delay", "vote", "abstain"],
                    "label_source": "Congress.gov roll-call / sponsorship / actions"},
 "committee":       {"actions": ["schedule_hearing", "report", "amend", "delay", "ignore"],
                    "label_source": "Congress.gov committee actions + dates"},
 "executive":       {"actions": ["support", "oppose", "issue_order", "sign", "veto"],
                    "label_source": "White House archive / Federal Register / Congress.gov"},
 "regulator":       {"actions": ["propose_rule", "inspect", "investigate", "enforce", "delay"],
                    "label_source": "Federal Register / Regulations.gov / agency records"},
 "company":         {"actions": ["support", "oppose", "seek_amendment", "comply", "delay", "relocate"],
                    "label_source": "SEC EDGAR filings + LDA lobbying reports + testimony"},
 "business_adopter":{"actions": ["adopt", "substitute_tasks", "hire", "reduce_hours", "raise_output", "delay"],
                    "label_source": "Census BTOS AI-use + BLS QCEW employment"},
 "worker_public":   {"actions": ["support", "oppose", "retrain", "change_industry", "exit", "shift_trust"],
                    "label_source": "QWI/J2J transitions + Pew/Gallup polling"},
}
SPLIT = os.environ.get("ACTOR_SPLIT", "2025-01")   # temporal train/test boundary (YYYY-MM)


def macro_f1(pairs):
    labels = set(y for _, y in pairs) | set(p for p, _ in pairs)
    f1s = []
    for c in labels:
        tp = sum(p == c and y == c for p, y in pairs)
        fp = sum(p == c and y != c for p, y in pairs)
        fn = sum(p != c and y == c for p, y in pairs)
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        f1s.append(2 * prec * rec / (prec + rec) if prec + rec else 0.0)
    return round(sum(f1s) / len(f1s), 3) if f1s else None


def load_episodes():
    if os.path.exists(EPISODES_FILE):
        return json.load(open(EPISODES_FILE)), False
    return [], True


def score(episodes):
    # each episode: {actor_type, cutoff_date, predicted_action, observed_action}
    test = [e for e in episodes if e.get("cutoff_date", "") >= SPLIT
            and e.get("predicted_action") and e.get("observed_action")]
    if not test:
        return {"test_episodes": 0, "note": f"no test episode (cutoff>={SPLIT}) has both a prediction and a real label yet"}
    by_actor = {}
    for e in test:
        by_actor.setdefault(e["actor_type"], []).append((e["predicted_action"], e["observed_action"]))
    out = {"test_episodes": len(test),
           "action_accuracy": round(sum(p == y for a in by_actor.values() for p, y in a) / len(test), 3),
           "macro_f1_by_actor": {k: macro_f1(v) for k, v in by_actor.items()}}
    return out


def main():
    episodes, empty = load_episodes()
    res = score(episodes)
    print("=" * 66)
    if empty:
        print("  SCAFFOLD -- no episodes. Assemble actor_episodes.json from the four")
        print("  tables (actor / actor-state / actor-action / outcome), pulled from")
        print("  Congress.gov, EDGAR, LDA, BTOS, QCEW, Federal Register. Temporal split.")
    print("=" * 66)
    print(f"  priority actor types: {len(ACTORS)}  |  temporal split: {SPLIT}")
    for a, spec in ACTORS.items():
        print(f"   {a:16s} actions={len(spec['actions'])}  <- {spec['label_source']}")
    print("  --- scoring ---")
    for k, v in res.items():
        print(f"   {k}: {v}")
    json.dump({"is_scaffold": empty, "actor_types": list(ACTORS), "split": SPLIT, "metrics": res,
               "note": "harness only; registry of action spaces, no real episodes"},
              open(os.path.join(HERE, "actor_policy_results.json"), "w"), indent=2)
    print("Saved -> actor_policy_results.json")


if __name__ == "__main__":
    main()

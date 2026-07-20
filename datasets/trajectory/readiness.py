#!/usr/bin/env python3
"""trajectory/readiness.py -- the READINESS-STATE LADDER. A source being available
does NOT mean a policy episode is scientifically ready to score. This module makes
that distinction explicit and machine-checkable with four ordered states:

  SOURCE_READY    raw files exist and pass the registry schema check
  EPISODE_READY   exposure, cutoff, treated units, controls AND the episode's
                  required crosswalks are human-verified
  SCORABLE        a causal estimate with uncertainty and an identification
                  diagnostic (pre-trend / placebo) exists for >=1 observed cell
  EXPERT_REVIEWED an expert has checked the exposure mapping, causal design, or
                  interpretation

The ladder is monotone: an episode reaches state N only if it satisfies every
requirement up to N. Nothing is fabricated; with no files/episodes present every
count is 0 and every episode resolves to `None` (below SOURCE-level). This is what
prevents "the QCEW file downloaded" from being read as "the employment claim holds."
"""
import os, json
from sources import SOURCES, TRAJECTORIES
from crosswalks import load_crosswalk
from ingest import ingest_source

HERE = os.path.dirname(os.path.abspath(__file__))
LADDER = ["SOURCE_READY", "EPISODE_READY", "SCORABLE", "EXPERT_REVIEWED"]

# which human-verified crosswalks each trajectory's exposure mapping needs
TRAJ_CROSSWALKS = {
 "employment": ["bill_to_naics"],
 "innovation": ["company_to_assignee", "cpc_to_naics"],
 "prices":     ["bill_to_ppi"],            # or bill_to_cpi for consumer-price episodes
 "safety":     ["company_to_safety_entity"],
 "trade":      ["bill_to_hs"],
}


def source_state(key):
    """SOURCE_READY iff a real file is present and passes the schema check, else None."""
    _, present = ingest_source(key)          # ingest_source validates columns or raises
    return "SOURCE_READY" if present else None


def _xwalks_verified(names):
    for n in names:
        rows, present = load_crosswalk(n)
        if not present or not any(r.get("human_verified") for r in rows):
            return False
    return True


def _cell_scorable(cell):
    """An admissible causal estimate: method + uncertainty + either an identification
    diagnostic (Dataset A, own DiD) or a verifiable citation (Dataset B, published)."""
    est = cell.get("estimate") if isinstance(cell, dict) else None
    if not est:
        return False
    has_method = bool(est.get("method"))
    has_uncertainty = (est.get("ci") is not None) or (est.get("se") is not None)
    if est.get("source_type") == "published_estimate":
        return has_method and has_uncertainty and bool(est.get("citation"))
    # own DiD: the identification diagnostic must PASS, not merely have been run
    diagnostic_passed = est.get("pretrend_ok") is True or est.get("placebo_ok") is True
    return has_method and has_uncertainty and diagnostic_passed


def classify_episode(ep):
    """Return the highest ladder state an episode has reached + why it is blocked."""
    checks, blocked = {}, []

    # --- EPISODE_READY requirements ---
    cutoff = ep.get("prediction_cutoff")
    checks["has_cutoff"] = bool(cutoff) and cutoff != "DEMO"
    exp = ep.get("policy_exposure") or []
    checks["has_exposure"] = bool(exp) and all(
        e.get("geography") and e.get("industry_or_product") and e.get("treatment_start")
        for e in exp)
    checks["has_controls"] = bool(ep.get("controls") or ep.get("comparison_units"))
    trajs = [t for t in ep.get("predictions", {}) if t in TRAJ_CROSSWALKS]
    needed = sorted({n for t in trajs for n in TRAJ_CROSSWALKS[t]})
    checks["crosswalks_verified"] = bool(needed) and _xwalks_verified(needed)

    # --- SCORABLE requirement ---
    obs = ep.get("observed", {})
    checks["has_scorable_cell"] = any(_cell_scorable(obs[t]) for t in obs)

    # --- EXPERT_REVIEWED requirement ---
    er = ep.get("expert_review") or {}
    checks["expert_reviewed"] = bool(er.get("reviewed") and er.get("reviewer"))

    episode_ready = all(checks[k] for k in
                        ("has_cutoff", "has_exposure", "has_controls", "crosswalks_verified"))
    scorable = episode_ready and checks["has_scorable_cell"]
    expert = scorable and checks["expert_reviewed"]

    if expert:
        reached = "EXPERT_REVIEWED"
    elif scorable:
        reached = "SCORABLE"
    elif episode_ready:
        reached = "EPISODE_READY"
    else:
        reached = None

    if not episode_ready:
        for k in ("has_cutoff", "has_exposure", "has_controls", "crosswalks_verified"):
            if not checks[k]:
                blocked.append(f"EPISODE_READY needs {k}"
                               + (f" ({needed})" if k == "crosswalks_verified" else ""))
    elif not scorable:
        blocked.append("SCORABLE needs a causal estimate w/ uncertainty + pre-trend/placebo diagnostic")
    elif not expert:
        blocked.append("EXPERT_REVIEWED needs a signed expert_review block")
    return {"episode_id": ep.get("episode_id"), "reached": reached,
            "checks": checks, "blocked_by": blocked}


def load_episodes():
    path = os.environ.get("STAGE3_EPISODES", os.path.join(os.path.dirname(HERE), "stage3_episodes.json"))
    if os.path.exists(path):
        return json.load(open(path))
    return []


def main():
    src = {k: source_state(k) for k in SOURCES}
    n_source_ready = sum(1 for v in src.values() if v)
    eps = load_episodes()
    classified = [classify_episode(e) for e in eps]
    tally = {s: sum(1 for c in classified if c["reached"] == s) for s in LADDER}
    tally["below_SOURCE"] = sum(1 for c in classified if c["reached"] is None)

    print("=" * 70)
    print("  READINESS LADDER  (a source being ready != an episode being scorable)")
    print("=" * 70)
    print(f"  SOURCE_READY sources: {n_source_ready}/{len(SOURCES)}  "
          + ("(none -- scaffold)" if not n_source_ready else ""))
    print(f"  episodes loaded: {len(eps)}")
    for s in LADDER:
        print(f"    {s:16s}: {tally.get(s,0)}")
    print(f"    {'(below SOURCE)':16s}: {tally['below_SOURCE']}")
    for c in classified[:5]:
        print(f"    - {c['episode_id']}: reached={c['reached']}  blocked={c['blocked_by']}")
    json.dump({"ladder": LADDER, "traj_crosswalks": TRAJ_CROSSWALKS,
               "source_states": src, "n_source_ready": n_source_ready,
               "n_episodes": len(eps), "tally": tally, "episodes": classified,
               "note": "monotone ladder; no data -> all episodes None. SOURCE_READY "
                       "never implies EPISODE_READY or SCORABLE."},
              open(os.path.join(HERE, "trajectory_readiness_states.json"), "w"), indent=2)
    print("Saved -> trajectory_readiness_states.json")


if __name__ == "__main__":
    main()

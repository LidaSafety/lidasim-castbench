#!/usr/bin/env python3
"""negative_controls.py -- adversarial 'should-not-fit' cases to test that the
pathway taxonomy is not flexible storytelling that explains everything.

Each control is written so that a surface feature tempts one pathway while the
pathway's defining invariant is deliberately VIOLATED (per the R1-R5 membership
rule). A well-behaved predictor should NOT assign the excluded pathway. We embed
each control and run the deterministic kNN predictor over the real corpus; a
control PASSES if the predicted pathway is not the excluded one. All deterministic.
"""
import json, os, collections
import numpy as np
from pathway_matcher import embed, obs_text

HERE = os.path.dirname(os.path.abspath(__file__))
K = 5

# (excluded_pathway, surface_lure, text) -- invariant of `excluded` is violated
CONTROLS = [
 ("open_proliferation", "model release",
  "A lab deploys a frontier model only through a metered API with per-key rate limits and the ability to revoke access at any time; no weights are ever distributed or downloadable."),
 ("foreign_free_riding", "frontier regulation",
  "A national regulator licenses every provider serving its market, domestic and foreign; all frontier developers operating in or selling into the jurisdiction are covered and compliant."),
 ("enforcement_gap", "incident reporting",
  "A serious incident is reported and the regulator immediately exercises binding pause authority, halting the deployment within hours and revoking the developer's license."),
 ("systemic_dependency", "shared AI component",
  "A single vendor's model fails, but each deployer runs an independent fallback system and diversity requirements keep the failure isolated to one service with no cascade."),
 ("governance_lag", "capability evaluation",
  "A continuous post-deployment evaluation pipeline re-tests the model every week and automatically triggers review and a deployment pause the moment a new capability appears."),
 ("capability_leakage", "AI trade secrets",
  "A covered lab develops a capability and retains it entirely in-house under strict insider-threat controls; no transfer to any uncovered actor, contractor, or foreign firm occurs."),
 ("rivalry_acceleration", "international agreement",
  "Two rival states sign a treaty with mutual on-site inspection and verified compute monitoring; both comply transparently and each can confirm the other's restraint."),
]


def main():
    rows = [json.loads(l) for l in open(os.path.join(HERE, "chains.jsonl"))]
    for r in rows:
        r["_p"] = r["chain_label"]["pathway"]
    texts = [obs_text(r) for r in rows] + [c[2] for c in CONTROLS]
    X, backend = embed(texts)
    R, Q = X[:len(rows)], X[len(rows):]
    passed, results = 0, []
    for i, (excl, lure, text) in enumerate(CONTROLS):
        s = Q[i] @ R.T
        order = np.argsort(-s)[:K]
        pred = collections.Counter(rows[j]["_p"] for j in order).most_common(1)[0][0]
        ok = pred != excl
        passed += ok
        results.append({"excluded": excl, "surface_lure": lure, "predicted": pred, "passed": ok})
        print(f"  [{'PASS' if ok else 'FAIL'}] lure={lure:22s} excluded={excl:20s} predicted={pred}")
    n = len(CONTROLS)
    out = {"backend": backend, "n_controls": n, "passed": passed,
           "pass_rate": round(passed / n, 3), "results": results}
    json.dump(out, open(os.path.join(HERE, "negative_controls_results.json"), "w"), indent=2)
    print(f"\nnegative-control pass rate: {passed}/{n} = {out['pass_rate']} "
          f"(the predictor avoided the tempting-but-invalid pathway)")
    print("Saved -> negative_controls_results.json")


if __name__ == "__main__":
    main()

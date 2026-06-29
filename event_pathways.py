#!/usr/bin/env python3
"""event_pathways.py -- Event-Grounded Pathway Evaluation.

This connects Cast to real-world data of three kinds, following the AISI design of
combining (1) governance-measure sources, (2) incident/event sources, and (3)
capability/evaluation sources into ONE event-grounded pathway pipeline:

    governance measure -> actor subset -> real event -> pathway signal
                       -> Cast-variable update -> diagnosis / falsifier.

Each row is a real, publicly documented event or measure (through 2026-01),
attributed to its source family (OECD.AI Policy Navigator / IAPP Global AI Law &
Policy Tracker for policy; the AI Incident Database for harms; LawAI / compute-
governance work for compute; the FLI AI Safety Index and framework analyses for
self-governance gaps; the International AI Safety Report for capability signals; the
MIT AI Risk Repository for the risk-taxonomy backbone). These rows are AUTHOR-CURATED
from public sources, NOT a live API pull; the contribution is the schema and the
event->Cast mapping, and the pipeline is built to ingest tracker exports directly.

For each event we (i) build the pre-event regime, (ii) apply the event's Cast update
to get the post-event regime, (iii) measure the diagnostic-failure-score shift the
event causes, and (iv) run the single-link diagnosis on the post-event regime and the
falsifier that repairs the diagnosed link. Scores are relative diagnostics, not
forecasts.
"""
import argparse, json
from dataclasses import replace
import gov_sim
from gov_sim import World, run_keys, bundles, instruments
from scenarios import apply_link, LINKS, dom, intl

KEYS = [f"gen-{i}" for i in range(3)]
K = 4000


def nogov():
    return next(p for p in instruments() if p.name == "no_governance")


def cat(world, pol):
    gov_sim.FACTORS = gov_sim.FACTORS
    return run_keys(world, pol, K, KEYS)["catastrophe_rate"]


# Each event: source family, the real event/measure, actor subset, pathway, the
# Cast-variable update (encoded as the pre- and post-event regimes), the gov_sim
# direction note, and the analyst-coded bottleneck the diagnosis is checked against.
EVENTS = [
 dict(id="E1", source="IAPP/OECD policy tracker",
      event="EU AI Act (Reg 2024/1689): GPAI systemic-risk obligations at 1e25 FLOP "
            "(conformity, transparency, eval duties)",
      actor="A1 labs, A4 regulator (bloc)", pathway="foreign free-riding",
      cast="coverage->bloc; detection up (reporting); penalty up (fines)", coded="coverage",
      pre=lambda: (World(), nogov()),
      post=lambda: (World(), dom(coverage=0.55, detection=0.7, penalty=4.0,
                                 detection_decay=0.0, brake=0.0, leakage=0.0))),
 dict(id="E2", source="OECD/IAPP policy tracker",
      event="US EO 14110 (2023): mandatory training-compute reporting above 1e26 FLOP "
            "(domestic only)",
      actor="A1 labs, A2 compute, A4 regulator (domestic)", pathway="foreign free-riding",
      cast="detection up domestically, but coverage stays domestic (foreign uncovered)",
      coded="coverage",
      pre=lambda: (World(), nogov()),
      post=lambda: (World(), dom(coverage=0.5, detection=0.6, detection_decay=0.04,
                                 penalty=1.0, brake=0.0, leakage=0.0))),
 dict(id="E3", source="IAPP/OECD status change",
      event="Rescission of EO 14110 by EO 14148 (Jan 2025): reporting requirement removed",
      actor="A1 labs, A4 regulator", pathway="enforcement gap (rule withdrawn)",
      cast="detection down; penalty down (measure withdrawn) on a domestic regime",
      coded="coverage",
      pre=lambda: (World(), dom(coverage=0.5, detection=0.6, penalty=1.0,
                                detection_decay=0.04, brake=0.0, leakage=0.0)),
      post=lambda: (World(), dom(coverage=0.5, detection=0.1, penalty=0.1,
                                 detection_decay=0.04, brake=0.0, leakage=0.0))),
 dict(id="E4", source="model-release / AI Incident DB",
      event="Open-weight frontier release (Llama 3.1 405B 2024; DeepSeek-R1 weights 2025)",
      actor="A1 lab, A6 hub, A7 open-weight", pathway="open-weight proliferation",
      cast="open_weights level up (kappa_max down, leakage up)", coded="containment",
      pre=lambda: (World(), dom(coverage=0.85)),
      post=lambda: (World(levels={"open_weights": 0.5}), dom(coverage=0.85))),
 dict(id="E5", source="compute-governance / news",
      event="Frontier model trained outside US/EU at low cost (DeepSeek, Jan 2025)",
      actor="A8 foreign labs, A2 compute, A3 chips", pathway="foreign free-riding",
      cast="coverage down (decisive actor outside reach); leakage up (export-control gap)",
      coded="coverage",
      pre=lambda: (World(), dom(coverage=0.9, treaty=2.0)),
      post=lambda: (World(), dom(coverage=0.45, treaty=1.0, leakage=0.4, leakage_drift=0.05))),
 dict(id="E6", source="AI Incident Database",
      event="Recurring deployed-system operational harms (post-deployment incident class)",
      actor="A9 deployer, A10 infra/public", pathway="enforcement gap",
      cast="detection low post-deployment; no escalation authority (penalty low)",
      coded="enforcement",
      pre=lambda: (World(), intl(coverage=0.97, penalty=4.0)),
      post=lambda: (World(), intl(coverage=0.97, penalty=0.3))),
 dict(id="E7", source="FLI AI Safety Index 2025",
      event="Developers self-report dangerous-capability evals; graded weak/lenient",
      actor="A1 labs, A5 evaluators", pathway="enforcement gap",
      cast="detection from self-report (low); capture up; penalty unchanged", coded="verification",
      pre=lambda: (World(race_intensity=2.6),
                   dom(coverage=0.97, treaty=2.0, detection=0.7, detection_decay=0.0,
                       penalty=6.0, capture=0.1)),
      post=lambda: (World(race_intensity=2.6),
                    dom(coverage=0.97, treaty=2.0, detection=0.2, detection_decay=0.0,
                        penalty=6.0, capture=0.4))),
 dict(id="E8", source="Bletchley/Seoul commitments",
      event="Frontier AI Safety Commitments (Seoul 2024): voluntary, broad but non-binding",
      actor="A1 labs, A8 states", pathway="enforcement gap",
      cast="coverage broad and disclosure exists, but no binding penalty (voluntary)",
      coded="enforcement",
      pre=lambda: (World(), nogov()),
      post=lambda: (World(), intl(coverage=0.97, detection=0.7, penalty=0.1, tax=0.0,
                                  liability=0.0, treaty=0.4, capture=0.1, detection_decay=0.0))),
 dict(id="E9", source="International AI Safety Report 2025",
      event="Agentic/cyber/bio capability advancing faster than evaluation cycles",
      actor="A1 labs, A5 evaluators", pathway="governance lag",
      cast="detection_decay up (evals go stale); growth up", coded="timeliness",
      pre=lambda: (World(), intl(coverage=0.97, detection_decay=-0.06)),
      post=lambda: (World(levels={"algo_efficiency": 0.04}),
                    intl(coverage=0.97, detection_decay=0.12))),
 dict(id="E10", source="LawAI compute-threshold analysis",
      event="Fixed compute threshold erodes as efficiency improves (threshold slippage)",
      actor="A1 labs, A2 compute, A4 regulator", pathway="governance lag",
      cast="detection_decay up (capability slips below fixed threshold)", coded="timeliness",
      pre=lambda: (World(), dom(coverage=0.9, detection_decay=0.0)),
      post=lambda: (World(), dom(coverage=0.9, detection_decay=0.10))),
]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default="event_pathways_results.json")
    a = ap.parse_args()
    rows, agree = [], 0
    print(f"{'id':<4}{'source':<28}{'pathway':<24}{'pre':>6}{'post':>6}{'diag':>13}"
          f"{'fals':>6}{'coded':>13}{'ok':>3}")
    print("-" * 120)
    for e in EVENTS:
        pw, pp = e["pre"](); pre = cat(pw, pp)
        qw, qp = e["post"](); post = cat(qw, qp)
        drops = {L: round(post - cat(*apply_link(L, qw, qp)), 3) for L in LINKS}
        diag = max(drops, key=drops.get)
        ok = diag == e["coded"]; agree += int(ok)
        rows.append(dict(id=e["id"], source=e["source"], event=e["event"], actor=e["actor"],
                         pathway=e["pathway"], cast_update=e["cast"],
                         pre_event=round(pre, 3), post_event=round(post, 3),
                         event_effect=round(post - pre, 3), link_drops=drops,
                         diagnosed=diag, falsifier_drop=drops[diag],
                         coded=e["coded"], agree=ok))
        print(f"{e['id']:<4}{e['source'][:27]:<28}{e['pathway'][:23]:<24}{pre:>6.2f}{post:>6.2f}"
              f"{diag:>13}{drops[diag]:>6.2f}{e['coded']:>13}{'Y' if ok else 'N':>3}")
    n = len(EVENTS)
    json.dump(dict(K=K, n_events=n, n_agree=agree, agreement=round(agree / n, 3),
                   events=rows), open(a.out, "w"), indent=2)
    print(f"\nDiagnosed link = single repair with the largest post-event drop. "
          f"Diagnosis matches the analyst pathway code on {agree}/{n} events ({agree/n:.0%}).")
    print(f"Saved -> {a.out}")


if __name__ == "__main__":
    main()

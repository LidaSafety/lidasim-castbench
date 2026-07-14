#!/usr/bin/env python3
"""evaluation.py -- per-component evaluation suite for Cast.

The framework is judged on whether it can do four things: identify the relevant actors,
map actions to pathways, diagnose the missing link, and propose the right repair (not a
generic policy). We evaluate each with a SPECIFIC test against an author-coded gold set,
and report a summary table with acceptance criteria.

Two kinds of metric:
  * RULE-REPRODUCIBILITY (LLM applies Cast's released rules to event text, blind to the
    gold; we score against the author reference): actor-role F1, pathway multi-label F1,
    variable-direction accuracy. This measures whether Cast's mappings are reproducible
    by an independent coder, the same posture as the annotation-agreement experiment.
  * SIMULATION (deterministic): bottleneck accuracy + Cohen's kappa, repair
    discrimination, new-pathway false/true positive, source grounding.

Human expert ratings (institutional plausibility, usefulness) are released as protocol,
not fabricated here. Run: python3 evaluation.py  (LLM part uses ollama).
"""
import argparse, json, os, re, urllib.request
from dataclasses import replace
import gov_sim
from gov_sim import World, run_keys, bundles
from scenarios import apply_link, LINKS
from annotation_agreement import cohen_kappa, llm, parse_json

KEYS = [f"gen-{i}" for i in range(3)]
K = 4000
SYS_MODEL = os.environ.get("SYS_MODEL", "qwen3:8b")  # the "system" applying Cast rules

PW_ALIAS = {"open_weight_proliferation": "open_proliferation",
            "open_weights_proliferation": "open_proliferation", "proliferation": "open_proliferation",
            "open_weight": "open_proliferation", "free_riding": "foreign_free_riding",
            "foreign_freeriding": "foreign_free_riding", "leakage": "capability_leakage",
            "capability_leak": "capability_leakage", "lag": "governance_lag",
            "enforcement": "enforcement_gap", "rivalry": "rivalry_acceleration",
            "systemic": "governance_lag", "systemic_destabilization": "governance_lag"}


def to_actors(lst):
    out = set()
    for x in lst if isinstance(lst, list) else [lst]:
        for g in re.findall(r"[Aa](10|[1-9])\b", str(x)):
            out.add("A" + g)
    return out


def norm_pw(x):
    s = str(x).lower().strip().replace("-", "_").replace(" ", "_")
    s = PW_ALIAS.get(s, s)
    return s if s in PW else None

ASUB = ["A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9", "A10"]
PW = ["foreign_free_riding", "enforcement_gap", "capability_leakage",
      "open_proliferation", "governance_lag", "rivalry_acceleration"]
VARS = ["coverage", "verification", "enforcement", "timeliness", "containment",
        "leakage", "rivalry", "resilience"]

ROLE_KEY = ("A1 frontier lab; A2 compute/cloud; A3 chips/supply-chain; A4 regulator; "
            "A5 evaluator/safety-institute; A6 model hub/platform; A7 open-source/"
            "open-weight; A8 foreign state/lab; A9 downstream deployer; A10 critical-"
            "infrastructure/affected-public")

# Author-coded gold benchmark (12 events). gold_actors = relevant A-subsets;
# gold_pathways; gold_vars = variable:direction (+1 up / -1 down).
GOLD = [
 dict(t="A frontier lab releases open model weights to the public.",
      actors=["A1", "A4", "A5", "A6", "A7", "A9", "A10"], pathways=["open_proliferation"],
      vars={"containment": -1, "leakage": +1}),
 dict(t="A firm trains a frontier model on an offshore compute provider outside domestic jurisdiction.",
      actors=["A2", "A3", "A4", "A8"], pathways=["foreign_free_riding"],
      vars={"coverage": -1}),
 dict(t="A lab reports a safety incident, but no authority can pause the deployment.",
      actors=["A1", "A4", "A5"], pathways=["enforcement_gap"],
      vars={"verification": +1, "enforcement": 0}),
 dict(t="A dangerous capability is found after deployment that the pre-deployment evaluations missed.",
      actors=["A1", "A4", "A5"], pathways=["governance_lag"],
      vars={"timeliness": -1}),
 dict(t="An AI system is deployed into hospital workflows with no maintained human fallback.",
      actors=["A4", "A9", "A10"], pathways=["governance_lag"],
      vars={"resilience": -1}),
 dict(t="Advanced chips are exported to an uncovered actor through a shell supplier.",
      actors=["A2", "A3", "A8"], pathways=["capability_leakage"],
      vars={"leakage": +1, "coverage": -1}),
 dict(t="A state announces a national AI race program funding domestic champions.",
      actors=["A4", "A8"], pathways=["rivalry_acceleration"],
      vars={"rivalry": +1}),
 dict(t="A model hub hosts downloadable, fine-tunable frontier weights.",
      actors=["A1", "A6", "A7", "A9"], pathways=["open_proliferation"],
      vars={"containment": -1, "leakage": +1}),
 dict(t="A national regulator gains authority to audit and sanction frontier labs.",
      actors=["A1", "A4", "A5"], pathways=["enforcement_gap"],
      vars={"verification": +1, "enforcement": +1}),
 dict(t="An international treaty is signed but has no inspection or verification mechanism.",
      actors=["A1", "A2", "A4", "A8"], pathways=["rivalry_acceleration", "foreign_free_riding"],
      vars={"verification": -1}),
 dict(t="Know-your-customer rules for compute are imposed, but only on domestic providers.",
      actors=["A2", "A4", "A8"], pathways=["foreign_free_riding"],
      vars={"coverage": -1}),
 dict(t="A subcontractor resells fine-tuned model access to unmonitored downstream users.",
      actors=["A1", "A6", "A9"], pathways=["capability_leakage"],
      vars={"leakage": +1}),
]


def predict(text):
    prompt = (
        "/no_think\n"
        "You apply the Cast governance codebook to an event. Actor subsets: " + ROLE_KEY +
        ".\nFailure pathways: " + str(PW) + ".\nClosure/risk variables: " + str(VARS) +
        " (direction +1 increases the variable, -1 decreases, 0 unchanged).\n\nEvent: \"" +
        text + "\"\n\nReturn ONLY JSON with keys: actors (list of A-subset ids that are "
        "relevant to this event), pathways (list of the pathway(s) it opens or closes), "
        "variables (object mapping the changed variables to +1/-1/0).\n"
        "List ONLY actor subsets directly involved (usually 2-5), and ONLY the 1-2 "
        "pathways the event most directly opens or closes (do not list all pathways).")
    o = parse_json(_san(llm(SYS_MODEL, prompt, num_predict=1200)))
    if not o:
        o = parse_json(_san(llm(SYS_MODEL, prompt, num_predict=2000)))
    return o


def _san(s):
    # LLMs emit invalid JSON like "x": +1 ; strip the leading + so json.loads succeeds.
    return re.sub(r"([:\[,]\s*)\+(\d)", r"\1\2", s or "")


def prf(pred_set, gold_set):
    tp = len(pred_set & gold_set); fp = len(pred_set - gold_set); fn = len(gold_set - pred_set)
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return p, r, f


def eval_rules():
    """Actor-role F1, pathway F1 + top-1, variable-direction accuracy (LLM vs gold)."""
    a_tp = a_fp = a_fn = 0
    p_tp = p_fp = p_fn = 0; p_top1 = 0
    v_correct = v_total = 0
    rows = []
    for g in GOLD:
        o = predict(g["t"])
        pa = to_actors(o.get("actors", []))
        pp = set(filter(None, (norm_pw(x) for x in (o.get("pathways", []) or []))))
        pv = {str(k).lower(): (1 if str(val).strip().lstrip("+") in ("1", "1.0") else
                               -1 if str(val).strip() in ("-1", "-1.0") else 0)
              for k, val in (o.get("variables", {}) or {}).items()}
        ga, gp, gv = set(g["actors"]), set(g["pathways"]), g["vars"]
        # actor micro counts
        a_tp += len(pa & ga); a_fp += len(pa - ga); a_fn += len(ga - pa)
        # pathway micro counts + top-1
        p_tp += len(pp & gp); p_fp += len(pp - gp); p_fn += len(gp - pp)
        if pp and (next(iter(pp)) in gp or (pp & gp)):
            p_top1 += 1 if (pp & gp) else 0
        # variable direction accuracy over gold vars
        for var, d in gv.items():
            v_total += 1
            v_correct += int(pv.get(var, 0) == d)
        rows.append(dict(event=g["t"][:40], pred_actors=sorted(pa), gold_actors=sorted(ga),
                         pred_pathways=sorted(pp), gold_pathways=sorted(gp)))
    af = 2 * a_tp / (2 * a_tp + a_fp + a_fn) if (2*a_tp+a_fp+a_fn) else 0.0
    pf = 2 * p_tp / (2 * p_tp + p_fp + p_fn) if (2*p_tp+p_fp+p_fn) else 0.0
    return dict(actor_role_f1=round(af, 3), pathway_f1=round(pf, 3),
                pathway_top1=round(p_top1 / len(GOLD), 3),
                variable_direction_acc=round(v_correct / max(1, v_total), 3),
                detail=rows)


def eval_bottleneck():
    """Accuracy + Cohen kappa of simulation-diagnosed vs coded bottleneck (scenarios+events)."""
    coded, diag = [], []
    for f in ["scenarios_results.json", "event_pathways_results.json"]:
        d = json.load(open(f))
        items = d.get("scenarios") or d.get("events")
        for s in items:
            coded.append(s.get("coded_bottleneck") or s.get("coded"))
            diag.append(s.get("diagnosed_bottleneck") or s.get("diagnosed"))
    acc = sum(c == p for c, p in zip(coded, diag)) / len(coded)
    k = cohen_kappa(coded, diag, sorted(set(coded) | set(diag)))
    return dict(n=len(coded), accuracy=round(acc, 3), cohen_kappa=round(k, 3))


def eval_repair():
    """Repair discrimination: correct/diagnosed repair beats best wrong/negative control."""
    wins = tot = 0; margins = []
    ai = json.load(open("action_impact_results.json"))
    for a in ai["actions"]:
        tot += 1; w = a["correct_drop"] > a["wrong_drop"]; wins += int(w)
        margins.append(a["correct_drop"] - a["wrong_drop"])
    sc = json.load(open("scenarios_results.json"))
    for s in sc["scenarios"]:
        ld = s["link_drops"]; diag = s["diagnosed_bottleneck"]
        best_wrong = max(v for kk, v in ld.items() if kk != diag)
        tot += 1; wins += int(ld[diag] > best_wrong); margins.append(ld[diag] - best_wrong)
    return dict(n=tot, correct_wins=wins, win_rate=round(wins / tot, 3),
                mean_margin=round(sum(margins) / len(margins), 3))


def clean_base():
    return World(), replace(next(p for p in bundles() if p.name == "BUNDLE_international_verified"),
                            coverage=0.95)


def cat(W, P):
    return run_keys(W, P, K, KEYS)["catastrophe_rate"]


def eval_newpathway():
    """FP/TP for the new-pathway trigger: known cases (repairable -> no trigger) vs novel
    cases (irreducible coordination-class -> trigger)."""
    bw, bp = clean_base(); clean = cat(bw, bp); thr = clean + 0.15
    intl = next(p for p in bundles() if p.name == "BUNDLE_international_verified")

    def triggers(W, P):
        # flag a new pathway only when the best existing single-link repair BOTH leaves a
        # high residual AND fails to close most of the elevation above clean (so a
        # partial-but-real repair, e.g. non-revocable open weights, is NOT a new pathway).
        base = cat(W, P)
        best = min(cat(*apply_link(L, W, P)) for L in LINKS)
        gap = base - clean
        reduced_frac = (base - best) / gap if gap > 1e-6 else 1.0
        return best > thr and reduced_frac < 0.5

    # known cases: single open link on a mostly-closed base -> the matching existing
    # repair closes them, so they must NOT trigger a new pathway.
    known = [
        (World(), replace(intl, coverage=0.4)),                                   # coverage
        (World(), replace(intl, coverage=0.97, detection_decay=0.12)),            # timeliness
        (World(race_intensity=2.6), replace(intl, coverage=0.97, detection=0.2,
              detection_decay=0.0)),                                              # verification
        (World(race_intensity=2.4), replace(intl, coverage=0.97, penalty=0.3)),   # enforcement
        (World(levels={"open_weights": 0.5}), replace(intl, coverage=0.9)),       # containment
    ]
    # novel cases: a defection-independent coordination-class hazard no existing lever
    # reaches -> must trigger.
    novel = [(World(coordination_hazard=h), replace(intl, coverage=0.95))
             for h in (0.03, 0.04, 0.05, 0.04, 0.06)]
    fp = sum(triggers(*c) for c in known)      # known that wrongly trigger
    tp = sum(triggers(*c) for c in novel)      # novel correctly triggering
    return dict(known=len(known), novel=len(novel), false_positives=fp, true_positives=tp,
                fp_rate=round(fp / len(known), 3), tp_rate=round(tp / len(novel), 3))


def eval_grounding():
    """Source-grounding: fraction of event rows with source + cast update + pathway present."""
    d = json.load(open("event_pathways_results.json"))
    req = ["source", "cast_update", "pathway", "diagnosed"]
    ok = sum(all(e.get(k) for k in req) for e in d["events"])
    return dict(n=len(d["events"]), support_rate=round(ok / len(d["events"]), 3))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default="evaluation_results.json")
    ap.add_argument("--no-llm", action="store_true")
    a = ap.parse_args()

    print("Deterministic (simulation) metrics ...")
    bott = eval_bottleneck(); rep = eval_repair(); npd = eval_newpathway(); gr = eval_grounding()
    print(f"  bottleneck   acc {bott['accuracy']}  kappa {bott['cohen_kappa']}  (n={bott['n']})")
    print(f"  repair       win-rate {rep['win_rate']}  mean-margin {rep['mean_margin']}  (n={rep['n']})")
    print(f"  new-pathway  FP {npd['false_positives']}/{npd['known']}  TP {npd['true_positives']}/{npd['novel']}")
    print(f"  grounding    support-rate {gr['support_rate']}")

    rules = None
    if not a.no_llm:
        print(f"Rule-reproducibility metrics (system={SYS_MODEL}, {len(GOLD)} events) ...")
        rules = eval_rules()
        print(f"  actor-role F1 {rules['actor_role_f1']}  pathway F1 {rules['pathway_f1']} "
              f"(top1 {rules['pathway_top1']})  variable-dir acc {rules['variable_direction_acc']}")

    out = dict(K=K, system_model=SYS_MODEL, bottleneck=bott, repair=rep,
               new_pathway=npd, grounding=gr, rules=rules)
    json.dump(out, open(a.out, "w"), indent=2)
    print(f"Saved -> {a.out}")


if __name__ == "__main__":
    main()

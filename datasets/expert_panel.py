#!/usr/bin/env python3
"""expert_panel.py -- AUTOMATED multi-model panel on the audit sample.

IMPORTANT: this is NOT a human expert audit. It is a stronger automated reproducibility
check than a single coder: three independent LLMs (different families/sizes) each play
the role of a rater and judge, per item, whether each cause-effect chain step is
plausible from the source excerpt, whether the pathway / bottleneck / repair are right,
and how useful the output is. We report per-question agreement (fraction Yes) and
inter-model agreement. The human expert audit remains the needed next step; this only
makes the audit format concrete and gives a multi-rater lower bound.

Run: python3 expert_panel.py   (ollama; ~20 rows x 3 models)
"""
import csv, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from annotation_agreement import llm, parse_json

HERE = os.path.dirname(os.path.abspath(__file__))
MODELS = os.environ.get("PANEL", "qwen3:8b,gpt-oss:20b,huihui_ai/qwen3.5-abliterated:35b").split(",")
QS = ["step1", "step2", "step3", "step4", "pathway", "bottleneck", "repair"]


def san(s): return re.sub(r"([:\[,]\s*)\+(\d)", r"\1\2", s or "")
def ynu(x):
    s = str(x).strip().lower()
    if s.startswith("y"): return "Y"
    if s.startswith("n"): return "N"
    return "U"


def rate(model, r):
    prompt = ("/no_think\nYou are an AI-governance reviewer. Given a source excerpt and a "
        "proposed cause-effect chain, judge plausibility. Source excerpt: \"" +
        r["source_excerpt"] + "\"\nProposed chain:\n"
        "  step1 (governance gap): " + r["our_step1_governance_gap"] + "\n"
        "  step2 (capability/hazard movement): " + r["our_step2_capability_or_hazard_movement"] + "\n"
        "  step3 (control that failed): " + r["our_step3_control_that_failed"] + "\n"
        "  step4 (endpoint/harm): " + r["our_step4_endpoint_or_harm"] + "\n"
        "  pathway: " + r["our_pathway"] + "; cast variable: " + r["our_cast_variable"] +
        "; bottleneck: " + r["our_bottleneck"] + "\n"
        "  proposed repair: strengthen the " + r["our_bottleneck"] + " link.\n\n"
        "For each, answer Yes/No/Unsure: is step1 plausible from the source? step2? step3? "
        "step4? is the pathway right? is the bottleneck right? is the repair direction "
        "plausible? Also rate usefulness for AI-governance analysis 1-5.\n"
        'Return ONLY JSON: {"step1":"Y/N/U","step2":"Y/N/U","step3":"Y/N/U","step4":"Y/N/U",'
        '"pathway":"Y/N/U","bottleneck":"Y/N/U","repair":"Y/N/U","useful":<1-5>}.')
    o = parse_json(san(llm(model, prompt, num_predict=1200)))
    if not o:
        o = parse_json(san(llm(model, prompt, num_predict=2000)))
    return o


def main():
    rows = list(csv.DictReader(open(os.path.join(HERE, "expert_audit_sample.csv"))))
    # ratings[q] = list of labels across all (row, model); useful = list of ints
    ratings = {q: [] for q in QS}
    useful = []
    per_row_modelsame = []  # fraction of questions where all models agree, per row
    raw = []
    for r in rows:
        modlabels = {}  # model -> {q: label}
        for m in MODELS:
            o = rate(m, r)
            if not o:
                continue
            lab = {q: ynu(o.get(q, "U")) for q in QS}
            modlabels[m] = lab
            for q in QS:
                ratings[q].append(lab[q])
            try:
                useful.append(max(1, min(5, int(float(o.get("useful", 3))))))
            except Exception:
                pass
        if len(modlabels) >= 2:
            agree = sum(1 for q in QS if len(set(modlabels[m][q] for m in modlabels)) == 1)
            per_row_modelsame.append(agree / len(QS))
        raw.append({"item_id": r["item_id"], "labels": modlabels})
        print(f"  {r['item_id']:<6} rated by {len(modlabels)} models")

    def pct_yes(q):
        n = len(ratings[q])
        return round(sum(1 for x in ratings[q] if x == "Y") / n, 3) if n else 0.0
    summary = {"NOTE": "automated multi-model panel; NOT a human expert audit",
               "models": MODELS, "n_items": len(rows),
               "pct_yes": {q: pct_yes(q) for q in QS},
               "step_level_pct_yes": round(
                   sum(1 for q in ("step1","step2","step3","step4") for x in ratings[q] if x=="Y") /
                   max(1, sum(len(ratings[q]) for q in ("step1","step2","step3","step4"))), 3),
               "mean_useful": round(sum(useful)/len(useful), 2) if useful else None,
               "mean_inter_model_agreement": round(sum(per_row_modelsame)/len(per_row_modelsame), 3)
                   if per_row_modelsame else None,
               "raw": raw}
    json.dump(summary, open(os.path.join(HERE, "expert_panel_results.json"), "w"), indent=2)
    print("\n--- automated multi-model panel (NOT human experts) ---")
    print("models:", MODELS, "| items:", len(rows))
    for q in QS:
        print(f"  {q:<10} %Yes {pct_yes(q)}")
    print(f"  step-level %Yes {summary['step_level_pct_yes']}")
    print(f"  mean usefulness {summary['mean_useful']}/5")
    print(f"  mean inter-model agreement {summary['mean_inter_model_agreement']}")
    print("Saved -> datasets/expert_panel_results.json")


if __name__ == "__main__":
    main()

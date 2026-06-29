#!/usr/bin/env python3
"""llm_panel_frontier.py -- multi-LLM panel including frontier models (Claude Opus,
Claude Sonnet) to validate the cause-effect chain labels on the audit sample.

Each model, given a source excerpt and our proposed chain, judges per item whether each
chain step is plausible, and whether the pathway / bottleneck / repair are right
(Yes/No/Unsure), plus usefulness 1-5. We report each model's %-Yes and cross-model
agreement. This is still NOT a human expert audit -- it is an automated multi-model
reproducibility check using the strongest available models; high agreement is a
reproducibility signal, not proof of correctness. (No OpenAI key in this environment, so
true GPT-4/5 is unavailable; gpt-oss:20b, OpenAI's open-weight model, stands in and is
labeled as GPT-family.)
"""
import csv, json, os, re, sys, urllib.request
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from annotation_agreement import llm as ollama_llm, parse_json

HERE = os.path.dirname(os.path.abspath(__file__))
QS = ["step1", "step2", "step3", "step4", "pathway", "bottleneck", "repair"]
# (backend, model_id, display_name)
MODELS = [
    ("anthropic", "claude-opus-4-8", "Claude Opus 4.8"),
    ("anthropic", "claude-sonnet-4-6", "Claude Sonnet 4.6"),
    ("ollama", "gpt-oss:20b", "GPT-OSS 20B (open)"),
    ("ollama", "qwen3:8b", "Qwen3 8B"),
]


def san(s): return re.sub(r"([:\[,]\s*)\+(\d)", r"\1\2", s or "")
def ynu(x):
    s = str(x).strip().lower()
    return "Y" if s.startswith("y") else ("N" if s.startswith("n") else "U")


def anthropic(model, prompt, max_tokens=500):
    body = {"model": model, "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request("https://api.anthropic.com/v1/messages",
        data=json.dumps(body).encode(),
        headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"],
                 "anthropic-version": "2023-06-01", "content-type": "application/json"},
        method="POST")
    with urllib.request.urlopen(req, timeout=180) as r:
        d = json.loads(r.read().decode("utf-8", "replace"))
    return "".join(b.get("text", "") for b in d.get("content", []))


def ask(backend, model, prompt):
    if backend == "anthropic":
        return anthropic(model, prompt)
    pre = "/no_think\n" if "qwen" in model else ""
    return ollama_llm(model, pre + prompt, num_predict=1500)


def build_prompt(r):
    return ("You are an AI-governance reviewer. Given a source excerpt and a proposed "
        "cause-effect governance-failure chain, judge plausibility.\n\nSource excerpt: \"" +
        r["source_excerpt"] + "\"\nProposed chain:\n"
        "  step1 (governance gap): " + r["our_step1_governance_gap"] + "\n"
        "  step2 (capability/hazard movement): " + r["our_step2_capability_or_hazard_movement"] + "\n"
        "  step3 (control that failed): " + r["our_step3_control_that_failed"] + "\n"
        "  step4 (endpoint/harm): " + r["our_step4_endpoint_or_harm"] + "\n"
        "  pathway: " + r["our_pathway"] + "; cast variable: " + r["our_cast_variable"] +
        "; bottleneck: " + r["our_bottleneck"] + "\n"
        "  proposed repair: strengthen the " + r["our_bottleneck"] + " link.\n\n"
        "Answer Yes/No/Unsure for each: is step1 plausible from the source? step2? step3? "
        "step4? is the pathway right? is the bottleneck right? is the repair plausible? "
        "Rate usefulness for AI-governance analysis 1-5.\n"
        'Return ONLY JSON: {"step1":"Y/N/U","step2":"Y/N/U","step3":"Y/N/U","step4":"Y/N/U",'
        '"pathway":"Y/N/U","bottleneck":"Y/N/U","repair":"Y/N/U","useful":<1-5>}')


def main():
    rows = list(csv.DictReader(open(os.path.join(HERE, "expert_audit_sample.csv"))))
    # per model: {q:[labels]}, useful:[]
    per = {disp: {"r": {q: [] for q in QS}, "u": [], "n": 0} for _, _, disp in MODELS}
    rowlabels = []  # per row: {disp: {q:label}}
    for r in rows:
        prompt = build_prompt(r)
        rl = {}
        for backend, mid, disp in MODELS:
            try:
                o = parse_json(san(ask(backend, mid, prompt)))
            except Exception as e:
                o = {}
            if not o:
                continue
            lab = {q: ynu(o.get(q, "U")) for q in QS}
            rl[disp] = lab
            per[disp]["n"] += 1
            for q in QS:
                per[disp]["r"][q].append(lab[q])
            try:
                per[disp]["u"].append(max(1, min(5, int(float(o.get("useful", 3))))))
            except Exception:
                pass
        rowlabels.append({"item_id": r["item_id"], "labels": rl})
        print(f"  {r['item_id']:<6} " + " ".join(f"{d}:{'ok' if d in rl else '--'}" for _,_,d in MODELS))

    def yes(disp, q):
        L = per[disp]["r"][q]
        return round(sum(x == "Y" for x in L) / len(L), 3) if L else None
    def steplvl(disp):
        L = [x for q in QS[:4] for x in per[disp]["r"][q]]
        return round(sum(x == "Y" for x in L) / len(L), 3) if L else None

    out = {"NOTE": "automated multi-LLM panel incl. frontier models; NOT a human expert audit",
           "models": [d for _, _, d in MODELS], "n_items": len(rows), "per_model": {}}
    print("\n--- multi-LLM panel (NOT human experts) ---")
    print(f"{'model':<22}{'n':>4}{'step-lvl':>9}{'pathway':>9}{'bottlnk':>9}{'repair':>9}{'useful':>8}")
    for _, _, disp in MODELS:
        m = per[disp]
        rec = {"n": m["n"], "step_level_yes": steplvl(disp),
               "pathway_yes": yes(disp, "pathway"), "bottleneck_yes": yes(disp, "bottleneck"),
               "repair_yes": yes(disp, "repair"),
               "mean_useful": round(sum(m["u"]) / len(m["u"]), 2) if m["u"] else None,
               "per_question_yes": {q: yes(disp, q) for q in QS}}
        out["per_model"][disp] = rec
        print(f"{disp:<22}{m['n']:>4}{str(rec['step_level_yes']):>9}{str(rec['pathway_yes']):>9}"
              f"{str(rec['bottleneck_yes']):>9}{str(rec['repair_yes']):>9}{str(rec['mean_useful']):>8}")
    # cross-model agreement: fraction of (row,question) where all responding models agree
    agrees = []
    for rl in rowlabels:
        ls = rl["labels"]
        if len(ls) >= 2:
            agrees.append(sum(1 for q in QS if len(set(ls[d][q] for d in ls)) == 1) / len(QS))
    out["mean_cross_model_agreement"] = round(sum(agrees) / len(agrees), 3) if agrees else None
    out["rows"] = rowlabels
    print(f"mean cross-model agreement: {out['mean_cross_model_agreement']}")
    json.dump(out, open(os.path.join(HERE, "llm_panel_frontier_results.json"), "w"), indent=2)
    print("Saved -> datasets/llm_panel_frontier_results.json")


if __name__ == "__main__":
    main()

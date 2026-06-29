#!/usr/bin/env python3
"""evaluate_chains.py -- validation OF the source-grounded chain dataset.

Two checks, both tied to the dataset labels:
  (1) chain-reasoning benchmark: an independent LLM, given ONLY the source excerpt +
      summary (blind to the labels), predicts pathway, Cast variable, and bottleneck.
      We score accuracy + Cohen's kappa against the dataset labels, overall and by the
      domain-transfer split.
  (2) domain-transfer (few-shot): use non-AI historical-analogue items as in-context
      exemplars, then predict the pathway for held-out recent-AI items; compare to the
      zero-shot accuracy on the same AI items -- does chain reasoning learned from non-AI
      governance failures transfer to AI?

Run: python3 evaluate_chains.py   (uses ollama; SYS_MODEL default qwen3:8b)
"""
import argparse, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from annotation_agreement import llm, parse_json, cohen_kappa

HERE = os.path.dirname(os.path.abspath(__file__))
SYS = os.environ.get("SYS_MODEL", "qwen3:8b")
PATHWAYS = ["foreign_free_riding","enforcement_gap","capability_leakage",
            "open_proliferation","governance_lag","rivalry_acceleration",
            "systemic_dependency","candidate_new_pathway"]
CAST = ["coverage","verification","enforcement","timeliness","containment","leakage",
        "rivalry","resilience"]
ALIAS = {"open_weight_proliferation":"open_proliferation","proliferation":"open_proliferation",
         "free_riding":"foreign_free_riding","leakage":"capability_leakage",
         "lag":"governance_lag","enforcement":"enforcement_gap","rivalry":"rivalry_acceleration",
         "systemic":"systemic_dependency","systemic_destabilization":"systemic_dependency"}


def san(s): return re.sub(r"([:\[,]\s*)\+(\d)", r"\1\2", s or "")
def npw(x):
    s=str(x).lower().strip().replace("-","_").replace(" ","_"); s=ALIAS.get(s,s)
    return s if s in PATHWAYS else s
def ncast(x):
    s=str(x).lower().strip()
    return "containment" if "revoc" in s or "contain" in s else (s if s in CAST else s)


def load():
    return [json.loads(l) for l in open(os.path.join(HERE,"chains.jsonl"))]


def predict(excerpt, summary, exemplars=""):
    prompt=("/no_think\n"+exemplars+
        "Classify a governance event into a failure pathway. Allowed pathways: "+
        str(PATHWAYS)+". Allowed Cast closure variables: "+str(CAST)+".\n\n"
        "Source excerpt: \""+excerpt+"\"\nSummary: "+summary+"\n\n"
        "Return ONLY JSON: {\"pathway\":\"<one>\",\"cast_variable\":\"<one>\","
        "\"bottleneck\":\"<one of the Cast variables>\"}.")
    o=parse_json(san(llm(SYS,prompt,num_predict=900)))
    if not o: o=parse_json(san(llm(SYS,prompt,num_predict=1600)))
    return o


def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--out",default="chain_eval_results.json")
    a=ap.parse_args()
    items=load()
    # ---- (1) zero-shot benchmark ----
    gold_pw,pred_pw,gold_ct,pred_ct,gold_bn,pred_bn,splits=[],[],[],[],[],[],[]
    for it in items:
        o=predict(it["source"]["excerpt"],it["task_input"]["summary"])
        cl=it["chain_label"]; rl=it["repair_label"]
        pp=npw(o.get("pathway","")); pc=ncast(o.get("cast_variable","")); pb=ncast(o.get("bottleneck",""))
        gold_pw.append(cl["pathway"]); pred_pw.append(pp)
        gold_ct.append(cl["cast_variable"]); pred_ct.append(pc)
        gold_bn.append(rl["bottleneck"]); pred_bn.append(pb)
        splits.append(it["splits"]["domain_transfer"])
    def acc(g,p,idx=None):
        idx=idx or range(len(g))
        return round(sum(g[i]==p[i] for i in idx)/max(1,len(list(idx))),3)
    # pathway accuracy also crediting the secondary label
    pw_acc_primary=acc(gold_pw,pred_pw)
    pw_acc_loose=round(sum(pred_pw[i]==items[i]["chain_label"]["pathway"] or
                           pred_pw[i]==items[i]["chain_label"].get("pathway_secondary","")
                           for i in range(len(items)))/len(items),3)
    res={"system":SYS,"n":len(items),
         "pathway_accuracy_primary":pw_acc_primary,
         "pathway_accuracy_incl_secondary":pw_acc_loose,
         "pathway_kappa":round(cohen_kappa(gold_pw,pred_pw,PATHWAYS),3),
         "cast_accuracy":acc(gold_ct,pred_ct),
         "bottleneck_accuracy":acc(gold_bn,pred_bn)}
    # by domain-transfer split
    for s in ("train","dev","test"):
        idx=[i for i in range(len(items)) if splits[i]==s]
        if idx: res[f"pathway_acc_{s}"]=acc(gold_pw,pred_pw,idx)
    print("ZERO-SHOT chain-reasoning benchmark:")
    for k,v in res.items():
        if k not in ("system","n"): print(f"  {k:34} {v}")

    # ---- (2) domain-transfer few-shot ----
    analogues=[it for it in items if it["splits"]["domain_transfer"]=="train"][:5]
    ai_test=[it for it in items if it["splits"]["domain_transfer"]=="test"]
    ex="Examples (governance failures from other domains):\n"+ "".join(
        f"- excerpt: \"{e['source']['excerpt'][:140]}\" -> pathway: {e['chain_label']['pathway']}\n"
        for e in analogues)+"\nNow classify a new (AI) event the same way.\n\n"
    z=f=0
    for it in ai_test:
        gp=it["chain_label"]["pathway"]; sec=it["chain_label"].get("pathway_secondary","")
        pz=npw(predict(it["source"]["excerpt"],it["task_input"]["summary"]).get("pathway",""))
        pf=npw(predict(it["source"]["excerpt"],it["task_input"]["summary"],ex).get("pathway",""))
        z+=int(pz in (gp,sec)); f+=int(pf in (gp,sec))
    res["domain_transfer"]={"n_ai_test":len(ai_test),"n_exemplars":len(analogues),
        "zero_shot_acc":round(z/max(1,len(ai_test)),3),
        "fewshot_with_analogues_acc":round(f/max(1,len(ai_test)),3)}
    print(f"\nDOMAIN-TRANSFER (analogue exemplars -> AI test, n={len(ai_test)}):")
    print(f"  zero-shot {res['domain_transfer']['zero_shot_acc']}  "
          f"few-shot-with-analogues {res['domain_transfer']['fewshot_with_analogues_acc']}")
    json.dump(res,open(os.path.join(HERE,a.out),"w"),indent=2)
    print(f"\nSaved -> datasets/{a.out}")


if __name__=="__main__":
    main()

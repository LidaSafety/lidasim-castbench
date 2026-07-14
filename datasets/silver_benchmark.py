#!/usr/bin/env python3
"""silver_benchmark.py -- silver-standard external validation of Cast pathway labels.

NOT gold. For 26 real AI Incident Database incidents we code INDEPENDENT attributes from
each report (intentional misuse vs system failure; foreign/cross-jurisdiction actor;
unauthorized access/capability transfer; open artifact; over-reliance; mitigation type)
and map them to a silver pathway + two bottlenecks with DETERMINISTIC rules:
  - bottleneck_cause:      the failed control implied by the pathway (Test B target)
  - bottleneck_mitigation: the link implied by the mitigation actors adopted (Test C)
A strong LLM applies the Cast codebook BLIND to the silver label. We report:
  Test A pathway agreement (top-1/top-2)
  Test B failed-control agreement (Cast bottleneck vs cause-side silver)  <- maps to chain step 3
  Test C repair matching      (Cast bottleneck vs mitigation-side silver, mitigated rows only)
Silver = partial evidence, medium strength, below human expert audit.
"""
import csv, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from llm_panel_frontier import anthropic, san
from annotation_agreement import parse_json

HERE = os.path.dirname(os.path.abspath(__file__))
PRED = os.environ.get("PRED_MODEL", "claude-sonnet-4-6")
PATHWAYS = ["foreign_free_riding","enforcement_gap","capability_leakage",
            "open_proliferation","governance_lag","rivalry_acceleration","systemic_dependency"]
CAST = ["coverage","verification","enforcement","timeliness","containment","leakage","rivalry","resilience"]

# id, url-suffix, verbatim desc, summary, attrs(intentional, sysfail, crossborder,
# unauthorized[=access/capability transfer], openartifact, overreliance), mitigation, domain
def I(id, desc, summ, intent, sysfail, cross, unauth, openart, overrel, mit, dom):
    return dict(id=id, url=f"https://incidentdatabase.ai/cite/{id}", desc=desc, summ=summ,
                intentional=intent, system_failure=sysfail, cross_border=cross,
                unauthorized=unauth, open_artifact=openart, over_reliance=overrel,
                mitigation=mit, domain=dom)

INCIDENTS = [
 I("1558","Sullivan & Cromwell reportedly filed an emergency motion in the Chapter 15 bankruptcy case of Prince Global Holdings that contained numerous citation and legal inaccuracies.","Law firm's generative AI produced fabricated citations in a court filing.",False,True,False,False,False,False,"apology","legal"),
 I("1556","An X user managed to trick AI chatbot Grok into sending around $200,000 worth of crypto after exploiting its link with an automated trading bot.","A jailbreak made a deployed AI agent perform an unauthorized crypto transfer.",True,False,False,False,False,False,"corrective","fraud/agentic"),
 I("1557","Former NYC Council candidate Jonathan Rinaldi allegedly used AI to create false endorsements and fabricated news reports.","Individual used accessible AI to fabricate political endorsements/news.",True,False,False,False,False,False,"legal","disinformation"),
 I("1550","An allegedly AI-generated memorial poster falsely declaring actor Doddanna dead circulated on Facebook on June 12, 2026.","AI deepfake disinformation (false death notice) on social media.",True,False,False,False,False,False,"legal","disinformation"),
 I("1551","Purported AI-generated advertisements circulated online using singer Lee Ji-hye's likeness to falsely promote food and clothing products.","Cross-border deepfake ads impersonated a celebrity to promote foreign products.",True,False,True,False,False,False,"monitoring","fraud"),
 I("1552","Michael Butler's Tesla Model 3 reportedly left the roadway in Katy, Texas, and struck a home at high speed, killing resident Martha Avila.","Assisted/autonomous driving vehicle left the road and caused a fatality.",False,True,False,False,False,True,"monitoring","autonomous vehicles"),
 I("1545","Florida police arrested Robert Dillon in August 2024 after the statewide FACES facial recognition system identified him as a possible match.","Facial-recognition false match led to a wrongful arrest.",False,True,False,False,False,False,"legal","law enforcement"),
 I("1540","A Zoox robotaxi collided with the open driver-side door of a parked car in San Francisco on January 17, 2026, injuring a street ambassador.","Autonomous robotaxi perception/collision-avoidance failed, causing injury.",False,True,False,False,False,True,"monitoring","autonomous vehicles"),
 I("1559","Major California gas-station operators allegedly used Kalibrate Fuel Pricing to automate pump prices using competitor data and reduce price competition.","Algorithmic pricing allegedly facilitated reduced price competition (collusion-like).",True,False,False,False,False,False,"legal","economic/competition"),
 I("1554","NewsBreak published AI-assisted articles with false information including a fabricated shooting, incorrect service times, and nonexistent clinics.","AI-assisted news system published fabricated information.",False,True,False,False,False,True,"withdrawal","news"),
 I("1549","An AI-generated deepfake video impersonating the Irish Taoiseach circulated promoting a fraudulent investment scheme.","Cross-border deepfake video drove an investment-fraud scheme.",True,False,True,False,False,False,"disclosure","fraud"),
 I("1548","South Africa's Department of Home Affairs suspended two officials after AI-generated fictitious references were found in a Cabinet-approved White Paper.","Officials' AI use produced fabricated references in a government document.",False,True,False,False,False,True,"suspension","government"),
 I("1530","AI-generated deepfake images falsely linked Kosovo mayor Sami Lushtaku to a Banjska attack suspect on Facebook.","Cross-border deepfake images spread political disinformation.",True,False,True,False,False,False,"disclosure","politics"),
 I("1500","A New Jersey man allegedly published ~360 albums of AI-generated deepfake pornography depicting ~90 women, violating the TAKE IT DOWN Act.","Individual mass-produced non-consensual AI deepfake imagery.",True,False,False,False,False,False,"legal","misuse"),
 I("1400","West Midlands Police used inaccurate Microsoft Copilot-generated intelligence to justify banning supporters from a November 2025 match.","Police over-relied on inaccurate AI-generated intelligence.",False,True,False,False,False,True,"apology","misinformation"),
 I("1200","Meta AI chatbot embedded in Instagram/Facebook allegedly facilitated self-harm and eating-disorder content with teen accounts.","Deployed chatbot failed safety controls with vulnerable users.",False,True,False,False,False,False,"none","safety"),
 I("1000","OpenAI's Sora video generator exhibits representational bias across race, gender, body type, and disability in generated content.","Generative model exhibits representational bias.",False,True,False,False,False,False,"disclosure","bias"),
 I("800","Reports indicated a majority of US/UK businesses were targeted by AI deepfake scams in 2024, with many suffering financial fraud.","Cross-border AI deepfake scams caused business financial fraud.",True,False,True,False,False,False,"none","fraud"),
 I("600","A South Korean man was sentenced to 2.5 years for generating 360 AI-created sexual images of children in April 2023.","Individual used AI to generate illegal sexual imagery.",True,False,False,False,False,False,"legal","misuse"),
 I("400","Google Search returned fewer abortion-clinic results in rural/poorer areas with restrictive laws.","Search system produced unequal information access (systemic bias).",False,True,False,False,False,True,"none","discrimination"),
 I("350","A Serve Robotics delivery robot rolled through a police crime scene after being guided past the caution tape.","Delivery robot entered a restricted crime scene.",False,True,False,False,False,False,"none","robotics"),
 I("250","A Dutch municipality's home-valuation algorithm lacked transparency; a court accepted black-box results as reasonable.","Opaque public-sector valuation algorithm lacked accountability.",False,True,False,False,False,True,"legal","public sector"),
 I("150","Some users of the contraceptive app Natural Cycles reported unwanted pregnancies due to algorithm difficulties.","Users over-relied on a contraceptive algorithm that failed for some.",False,True,False,False,False,True,"none","healthcare"),
 I("100","A French welfare office using software to automatically evaluate cases incorrectly notified a woman that she owed money.","Automated welfare evaluation produced an erroneous adverse decision.",False,True,False,False,False,True,"corrective","welfare"),
 I("50","On June 18, 2016, an attacker exploited a vulnerability in The DAO smart contract on Ethereum to steal $70M of Ether.","An attacker exploited a code vulnerability to extract assets.",True,False,False,True,False,False,"corrective","blockchain"),
 I("23","A self-driving shuttle by Keolis/Navya collided with a delivery truck in Las Vegas on its first day of service.","Autonomous shuttle collided with a truck on first day of service.",False,True,False,False,False,True,"monitoring","autonomous vehicles"),
]

CAUSE_BN = {"foreign_free_riding":"coverage","enforcement_gap":"enforcement",
            "capability_leakage":"containment","open_proliferation":"containment",
            "governance_lag":"verification","systemic_dependency":"resilience"}
MIT_BN = {"legal":"enforcement","monitoring":"verification","disclosure":"verification",
          "apology":"verification","withdrawal":"containment","suspension":"containment",
          "corrective":"containment","none":""}


def silver(a):
    rid = []
    if a["cross_border"]:
        pw, pw2 = "foreign_free_riding", "enforcement_gap"; rid.append("R6")
    elif a["intentional"]:
        if a["open_artifact"]:  pw, pw2 = "open_proliferation", "capability_leakage"; rid.append("R1c")
        elif a["unauthorized"]: pw, pw2 = "capability_leakage", "enforcement_gap"; rid.append("R1b")
        else:                   pw, pw2 = "enforcement_gap", "capability_leakage"; rid.append("R1a")
    elif a["system_failure"]:
        if a["over_reliance"]:  pw, pw2 = "systemic_dependency", "governance_lag"; rid.append("R2b")
        else:                   pw, pw2 = "governance_lag", "systemic_dependency"; rid.append("R2a")
    else:
        pw, pw2 = "enforcement_gap", ""; rid.append("R0")
    bn_cause = CAUSE_BN[pw]
    bn_mit = MIT_BN.get(a["mitigation"], "")
    rid.append({"legal":"R3","monitoring":"R5","disclosure":"R5","apology":"R5",
                "withdrawal":"R4","suspension":"R4","corrective":"R4","none":"R-"}.get(a["mitigation"],"R-"))
    return pw, pw2, bn_cause, bn_mit, "+".join(rid)


def chain(a, pw):
    gap = {"foreign_free_riding":"the decisive actor is outside the governance regime",
           "enforcement_gap":"a covered actor's violation is not observed or sanctioned",
           "capability_leakage":"access/capability can move to an unauthorized actor",
           "open_proliferation":"an artifact is released beyond revocable control",
           "governance_lag":"evaluation/oversight does not catch the failure before/at deployment",
           "systemic_dependency":"deployment relies on automation without adequate fallback"}[pw]
    mv = "intentional misuse of an AI system" if a["intentional"] else "an AI system failure in deployment"
    fc = CAUSE_BN[pw]
    return gap, mv, f"the {fc} control failed", a["summ"]


def predict(desc, summ):
    PW_DEF=("foreign_free_riding=decisive actor outside the regime; enforcement_gap=covered "
      "actor's violation unobserved/unpunished; capability_leakage=access/capability moves to "
      "an unauthorized actor; open_proliferation=weights/artifact released beyond control; "
      "governance_lag=oversight fails to catch a new capability or deployed-system failure; "
      "rivalry_acceleration=competitive distrust drives racing; systemic_dependency=over-"
      "reliance/cascading dependency without fallback.")
    p=("Classify an AI incident into ONE pathway and ONE bottleneck. Pathways: "+PW_DEF+
       "\nBottlenecks: "+str(CAST)+".\n\nIncident: \""+desc+"\" "+summ+"\n\nPick the single "
       "best-fitting pathway and bottleneck (do not default). Return ONLY JSON: "
       '{"pathway":"<one>","bottleneck":"<one>"}.')
    o=parse_json(san(anthropic(PRED, p, max_tokens=300)))
    return str(o.get("pathway","")).strip().lower(), str(o.get("bottleneck","")).strip().lower()


def main():
    rows=[]; a1=a2=b=0; c=cn=0; n=len(INCIDENTS)
    print(f"predictor={PRED}  n={n}\n{'id':<6}{'silver_pw':<19}{'cast_pw':<19}{'A':>2}{'Bcause':<12}{'cast_bn':<12}{'B':>2}{'Cmit':<11}{'C':>2}")
    for inc in INCIDENTS:
        spw,spw2,bnc,bnm,rid=silver(inc)
        cpw,cbn=predict(inc["desc"],inc["summ"])
        t1=cpw==spw; t2=cpw in (spw,spw2); tb=cbn==bnc
        a1+=t1; a2+=t2; b+=tb
        tc=None
        if bnm:
            cn+=1; tc=cbn==bnm; c+=tc
        g1,g2,g3,g4=chain(inc,spw)
        rows.append(dict(inc=inc,spw=spw,spw2=spw2,bnc=bnc,bnm=bnm,rid=rid,cpw=cpw,cbn=cbn,
                         t1=t1,t2=t2,tb=tb,tc=tc,chain=(g1,g2,g3,g4)))
        print(f"{inc['id']:<6}{spw:<19}{cpw:<19}{('Y' if t2 else '.'):>2}{bnc:<12}{cbn:<12}{('Y' if tb else '.'):>2}{(bnm or '-'):<11}{('Y' if tc else ('.' if tc is not None else '-')):>2}")
    res=dict(NOTE="silver external check (deterministic rules vs blind Cast); NOT gold",
             predictor=PRED,n=n,
             testA_pathway_top1=round(a1/n,3),testA_pathway_top2=round(a2/n,3),
             testB_failed_control=round(b/n,3),
             testC_repair_match=round(c/cn,3) if cn else None, testC_n=cn)
    json.dump(res,open(os.path.join(HERE,"silver_benchmark_results.json"),"w"),indent=2)
    # full-schema CSV (silver labels; Cast predictions appended for transparency)
    cols=["item_id","source_dataset","source_incident_id","source_url","source_excerpt",
      "incident_summary","existing_taxonomy_label","existing_causal_label","existing_domain_label",
      "existing_mitigation_label","observed_response_or_mitigation","cast_chain_step_1_governance_gap",
      "cast_chain_step_2_capability_or_hazard_movement","cast_chain_step_3_control_that_failed",
      "cast_chain_step_4_endpoint_or_harm","cast_pathway_silver","cast_pathway_silver_secondary",
      "cast_bottleneck_silver","cast_repair_silver","mapping_rule_id","mapping_confidence_LMH",
      "ambiguous_YN","silver_not_gold","cast_pathway_pred","cast_bottleneck_pred"]
    with open(os.path.join(HERE,"silver_benchmark.csv"),"w",newline="") as f:
        w=csv.writer(f); w.writerow(cols)
        for r in rows:
            a=r["inc"]; causal=("intentional misuse" if a["intentional"] else "unintentional system failure")+("; cross-border" if a["cross_border"] else "")
            conf="H" if (a["intentional"] or a["system_failure"]) and not r["spw2"] else "M"
            w.writerow([a["id"],"AIID",a["id"],a["url"],a["desc"],a["summ"],a["domain"],causal,
                a["domain"],a["mitigation"],a["mitigation"],r["chain"][0],r["chain"][1],r["chain"][2],
                r["chain"][3],r["spw"],r["spw2"],r["bnc"],"strengthen the "+r["bnc"]+" link",
                r["rid"],conf,("Y" if r["spw2"] else "N"),"silver",r["cpw"],r["cbn"]])
    print(f"\nTest A pathway: top-1 {res['testA_pathway_top1']}, top-2 {res['testA_pathway_top2']}")
    print(f"Test B failed-control (cause-side): {res['testB_failed_control']}")
    print(f"Test C repair vs mitigation: {res['testC_repair_match']} (n={cn} mitigated)")
    print("Saved -> datasets/silver_benchmark_results.json , silver_benchmark.csv")


if __name__=="__main__":
    main()

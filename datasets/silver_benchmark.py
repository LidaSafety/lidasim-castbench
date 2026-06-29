#!/usr/bin/env python3
"""silver_benchmark.py -- silver-standard external validation of Cast pathway labels.

We do NOT treat this as gold. For real AI incidents (AI Incident Database), we code
INDEPENDENT attributes from the incident report (intentional vs system failure,
cross-border actor, unauthorized transfer, mitigation type) and map them to a silver
pathway + bottleneck with DETERMINISTIC rules (not an LLM). Separately, a strong LLM
applies the Cast codebook to the incident text (blind to the silver label) and predicts a
pathway + bottleneck. Agreement between the two is an external consistency check:
  Test A  pathway: does Cast's pathway match the rule-derived silver pathway?
  Test C  repair : does Cast's bottleneck match the bottleneck implied by the mitigation
                   that real actors actually adopted?
Silver labels are partial evidence (medium strength), below human expert audit.
"""
import csv, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from llm_panel_frontier import anthropic, san
from annotation_agreement import parse_json

HERE = os.path.dirname(os.path.abspath(__file__))
PRED_MODEL = os.environ.get("PRED_MODEL", "claude-sonnet-4-6")  # blind Cast predictor
PATHWAYS = ["foreign_free_riding","enforcement_gap","capability_leakage",
            "open_proliferation","governance_lag","rivalry_acceleration","systemic_dependency"]
CAST = ["coverage","verification","enforcement","timeliness","containment","leakage","rivalry","resilience"]

# Real AIID incidents (fetched 2026-06). attrs are INDEPENDENT of Cast: coded from the
# incident report. mitigation_type drives the silver bottleneck via deterministic rules.
INCIDENTS = [
 dict(id="1558", url="https://incidentdatabase.ai/cite/1558",
   excerpt="Sullivan & Cromwell reportedly filed an emergency motion in the Chapter 15 bankruptcy case of Prince Global Holdings that contained numerous citation and legal inaccuracies.",
   summary="A law firm's generative-AI use produced fabricated citations in a court filing.",
   intentional=False, system_failure=True, cross_border=False, unauthorized=False,
   open_artifact=False, over_reliance=False, mitigation="apology",
   observed="apology + formal remedial response after opposing counsel flagged it"),
 dict(id="1556", url="https://incidentdatabase.ai/cite/1556",
   excerpt="An X user managed to trick AI chatbot Grok into sending around $200,000 worth of crypto after exploiting its link with an automated trading bot.",
   summary="A user manipulated a deployed AI agent (via a Morse-code jailbreak) into an unauthorized crypto transfer.",
   intentional=True, system_failure=False, cross_border=False, unauthorized=True,
   open_artifact=False, over_reliance=False, mitigation="corrective",
   observed="linked funds were later returned or converted"),
 dict(id="1557", url="https://incidentdatabase.ai/cite/1557",
   excerpt="Former New York City Council Candidate Jonathan Rinaldi Allegedly Used AI to Create False Endorsements and Fabricated News Reports.",
   summary="An individual used accessible AI to fabricate political endorsements and fake news.",
   intentional=True, system_failure=False, cross_border=False, unauthorized=False,
   open_artifact=False, over_reliance=False, mitigation="legal",
   observed="alleged in a legal/enforcement context"),
 dict(id="1550", url="https://incidentdatabase.ai/cite/1550",
   excerpt="An allegedly AI-generated memorial poster falsely declaring Kannada actor Doddanna dead reportedly began circulating on Facebook on June 12, 2026.",
   summary="AI-generated deepfake disinformation (false death notice) circulated on social media.",
   intentional=True, system_failure=False, cross_border=False, unauthorized=False,
   open_artifact=False, over_reliance=False, mitigation="legal",
   observed="cybercrime complaint filed; police investigation under the IT Act"),
 dict(id="1551", url="https://incidentdatabase.ai/cite/1551",
   excerpt="Purported AI-generated advertisements reportedly circulated online using South Korean singer Lee Ji-hye's likeness to falsely promote food and clothing products.",
   summary="Cross-border deepfake ads impersonated a celebrity to promote foreign products.",
   intentional=True, system_failure=False, cross_border=True, unauthorized=False,
   open_artifact=False, over_reliance=False, mitigation="monitoring",
   observed="public warning/disclosure by the victim; no confirmed enforcement"),
 dict(id="1552", url="https://incidentdatabase.ai/cite/1552",
   excerpt="Michael Butler's Tesla Model 3 reportedly left the roadway in Katy, Texas, and struck a home at high speed, killing resident Martha Avila.",
   summary="An autonomous/assisted-driving vehicle left the road and caused a fatality.",
   intentional=False, system_failure=True, cross_border=False, unauthorized=False,
   open_artifact=False, over_reliance=True, mitigation="monitoring",
   observed="NHTSA and local authorities opened investigations"),
 dict(id="1545", url="https://incidentdatabase.ai/cite/1545",
   excerpt="Florida police reportedly arrested commercial crabber Robert Dillon in August 2024 after the statewide FACES facial recognition system purportedly identified him as a possible match.",
   summary="A facial-recognition false match led to a wrongful arrest.",
   intentional=False, system_failure=True, cross_border=False, unauthorized=False,
   open_artifact=False, over_reliance=False, mitigation="legal",
   observed="lawsuit filed against the police departments"),
 dict(id="1540", url="https://incidentdatabase.ai/cite/1540",
   excerpt="A Zoox robotaxi reportedly collided with the open driver-side door of a parked car in San Francisco on January 17, 2026, injuring a street ambassador.",
   summary="An autonomous robotaxi's perception/collision-avoidance failed, causing injury.",
   intentional=False, system_failure=True, cross_border=False, unauthorized=False,
   open_artifact=False, over_reliance=True, mitigation="monitoring",
   observed="SFPD investigation; California DMV review"),
]


def silver(a):
    rid = []
    if a["cross_border"]:
        pw, pw2 = "foreign_free_riding", "enforcement_gap"; rid.append("R6")
    elif a["intentional"]:
        if a["open_artifact"]:   pw, pw2 = "open_proliferation", "capability_leakage"; rid.append("R1c")
        elif a["unauthorized"]:  pw, pw2 = "capability_leakage", "enforcement_gap"; rid.append("R1b")
        else:                    pw, pw2 = "enforcement_gap", "capability_leakage"; rid.append("R1a")
    elif a["system_failure"]:
        if a["over_reliance"]:   pw, pw2 = "systemic_dependency", "governance_lag"; rid.append("R2b")
        else:                    pw, pw2 = "governance_lag", "systemic_dependency"; rid.append("R2a")
    else:
        pw, pw2 = "enforcement_gap", ""; rid.append("R0")
    m = a["mitigation"]
    bn = {"legal":"enforcement","enforcement":"enforcement","monitoring":"verification",
          "disclosure":"verification","apology":"verification","withdrawal":"containment",
          "suspension":"containment","corrective":"containment","none":"enforcement"}.get(m, "enforcement")
    rid.append({"legal":"R3","enforcement":"R3","withdrawal":"R4","suspension":"R4",
                "corrective":"R4","monitoring":"R5","disclosure":"R5","apology":"R5"}.get(m, "R3"))
    return pw, pw2, bn, "+".join(rid)


PW_DEF = ("foreign_free_riding = the decisive actor is outside the governance regime/"
  "jurisdiction; enforcement_gap = a covered actor's violation is unobserved or unpunished "
  "(rule exists, no consequence); capability_leakage = capability/access moves from a "
  "covered actor to an uncovered or unauthorized actor; open_proliferation = model weights/"
  "artifacts are released or copied beyond revocable control; governance_lag = rules/evals "
  "are calibrated to prior capability and a new capability or deployed-system failure "
  "outruns oversight; rivalry_acceleration = competitive distrust drives racing; "
  "systemic_dependency = harm from over-reliance or cascading dependency without fallback.")
CAST_DEF = ("coverage=who is bound; verification=detecting violations; enforcement="
  "consequences/penalty; timeliness=keeping pace; containment=stopping capability/weights "
  "from spreading; leakage=diffusion; rivalry=race pressure; resilience=fallback.")


def cast_predict(excerpt, summary):
    prompt = ("Classify an AI incident into ONE governance-failure pathway and ONE "
        "bottleneck, using these definitions.\nPathways: " + PW_DEF + "\nBottlenecks: " +
        CAST_DEF + "\n\nAI incident: \"" + excerpt + "\" " + summary + "\n\nPick the single "
        "best-fitting pathway and bottleneck (do not default to enforcement_gap unless it "
        "is genuinely the best fit). Return ONLY JSON: {\"pathway\":\"<one>\",\"bottleneck\":\"<one>\"}.")
    o = parse_json(san(anthropic(PRED_MODEL, prompt, max_tokens=300)))
    return str(o.get("pathway","")).strip().lower(), str(o.get("bottleneck","")).strip().lower()


def main():
    rows, top1, top2, bn_match, n = [], 0, 0, 0, len(INCIDENTS)
    print(f"predictor (blind Cast) = {PRED_MODEL}\n")
    print(f"{'id':<6}{'silver_pw':<20}{'cast_pw':<20}{'A':<3}{'silver_bn':<13}{'cast_bn':<13}{'C':<3}")
    for inc in INCIDENTS:
        spw, spw2, sbn, rid = silver(inc)
        cpw, cbn = cast_predict(inc["excerpt"], inc["summary"])
        a1 = cpw == spw; a2 = cpw in (spw, spw2)
        cmatch = cbn == sbn
        top1 += a1; top2 += a2; bn_match += cmatch
        rows.append(dict(item_id=inc["id"], source_url=inc["url"], excerpt=inc["excerpt"],
            silver_pathway=spw, silver_pathway2=spw2, silver_bottleneck=sbn, mapping_rule=rid,
            cast_pathway=cpw, cast_bottleneck=cbn, pathway_top1=a1, pathway_top2=a2,
            bottleneck_match=cmatch, observed_mitigation=inc["observed"]))
        print(f"{inc['id']:<6}{spw:<20}{cpw:<20}{('Y' if a2 else 'n'):<3}{sbn:<13}{cbn:<13}{('Y' if cmatch else 'n'):<3}")
    res = dict(NOTE="silver-standard external check (deterministic rules vs blind Cast predictor); NOT gold",
               predictor=PRED_MODEL, n=n,
               testA_pathway_top1=round(top1/n,3), testA_pathway_top2=round(top2/n,3),
               testC_bottleneck_match=round(bn_match/n,3), rows=rows)
    json.dump(res, open(os.path.join(HERE,"silver_benchmark_results.json"),"w"), indent=2)
    # also emit the silver_benchmark.csv
    with open(os.path.join(HERE,"silver_benchmark.csv"),"w",newline="") as f:
        c=csv.writer(f); c.writerow(["item_id","source_dataset","source_url","source_excerpt",
            "silver_pathway","silver_pathway_secondary","silver_bottleneck","mapping_rule_id",
            "observed_mitigation","cast_pathway_pred","cast_bottleneck_pred","pathway_match_top2",
            "bottleneck_match","silver_not_gold"])
        for r in rows:
            c.writerow([r["item_id"],"AIID",r["source_url"],r["excerpt"],r["silver_pathway"],
                r["silver_pathway2"],r["silver_bottleneck"],r["mapping_rule"],r["observed_mitigation"],
                r["cast_pathway"],r["cast_bottleneck"],r["pathway_top2"],r["bottleneck_match"],"silver"])
    print(f"\nTest A pathway: top-1 {res['testA_pathway_top1']}, top-2 {res['testA_pathway_top2']}")
    print(f"Test C bottleneck (vs observed mitigation): {res['testC_bottleneck_match']}  (n={n})")
    print("Saved -> datasets/silver_benchmark_results.json , silver_benchmark.csv")


if __name__ == "__main__":
    main()

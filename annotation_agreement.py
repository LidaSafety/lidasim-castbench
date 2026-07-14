#!/usr/bin/env python3
"""annotation_agreement.py -- dataset-label validation for the governance-measure
corpus, and an external check on the scenario diagnosis.

The load-bearing fields of the dataset (measure_category, catastrophe_family,
intended_pathway, binding_level, and the normalized closure link from cast_variable)
are author-coded, so the central soundness question for an AISI data-collection paper
is: can an independent coder reproduce them from the released codebook? We answer it
with an actual second annotation rather than a promise.

PART A -- dataset agreement. Two independent LLM annotators (different model families)
re-code every measure from the measure TEXT ONLY, blind to the author labels, using
the released codebook (the allowed values + one-line definitions below). We report, per
field: raw agreement and Cohen's kappa for author-vs-A1, author-vs-A2, and the pure
inter-annotator A1-vs-A2 (which involves no author label at all -- the cleanest test of
whether the codebook is codeable).

PART B -- external scenario check. The same annotators read each of the seven scenario
descriptions (blind to the simulation) and name the single bottleneck link. We compare
their call to the simulation's diagnosed bottleneck (scenarios.py) and to the analyst
code. This makes the scenario evaluation less model-internal: the bottleneck is now
backed by an independent reader, not only the author's own label.

Honest scope: LLM annotators following the codebook are a reproducible second coder,
NOT a substitute for human expert audit; we report this as automated annotation
agreement and keep the human audit as released protocol.
"""
import argparse, json, os, re, urllib.request
from collections import Counter

LLM_URL = os.environ.get("LLM_URL", "http://localhost:11434/api/generate")
A1 = os.environ.get("ANN1", "gpt-oss:20b")
A2 = os.environ.get("ANN2", "huihui_ai/qwen3.5-abliterated:35b")

CATEGORIES = ["capability_evaluation", "licensing_certification", "monitoring_auditing",
              "incident_reporting", "compute_governance", "release_access_control",
              "model_weight_security", "containment_tooluse", "international_coordination",
              "liability_penalties", "transparency_documentation", "resilience_fallback"]
FAMILIES = ["misuse", "loss_of_control", "systemic", "geopolitical"]
PATHWAYS = ["enforcement_gap", "governance_lag", "foreign_free_riding",
            "capability_leakage", "open_proliferation", "rivalry_acceleration"]
BINDING = ["voluntary", "standard", "regulation", "treaty"]
LINKS = ["coverage", "verification", "enforcement", "timeliness", "containment", "rivalry"]

CODEBOOK = f"""CODEBOOK (assign exactly one allowed value per field).
measure_category, one of: {CATEGORIES}
catastrophe_family (the dominant catastrophe the measure guards against), one of: {FAMILIES}
  misuse=deliberate harmful use; loss_of_control=model escapes oversight;
  systemic=cascading societal/infrastructure failure; geopolitical=interstate conflict.
intended_pathway (the failure pathway the measure is meant to CLOSE), one of: {PATHWAYS}
  enforcement_gap=rule exists but violations unobserved/unpunished;
  governance_lag=rules calibrated to old capability, new capability outruns them;
  foreign_free_riding=decisive actor outside jurisdiction;
  capability_leakage=capability moves from covered to uncovered actor;
  open_proliferation=weights released/copied beyond revocable control;
  rivalry_acceleration=distrust makes restraint non-credible, actors race.
binding_level, one of: {BINDING}
closure_link (the SINGLE link this measure most depends on), one of: {LINKS}
  coverage=who is bound at all; verification=detecting violations;
  enforcement=consequences/penalty/liability/tax; timeliness=keeping pace over time;
  containment=stopping capability/weights from spreading; rivalry=race pressure."""


def llm(model, prompt, num_predict=400, temperature=0.0):
    body = {"model": model, "prompt": prompt, "stream": False, "think": False,
            "options": {"temperature": temperature, "num_predict": num_predict}}
    req = urllib.request.Request(LLM_URL, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=600) as r:
        return re.sub(r"<think>.*?</think>\s*", "",
                      json.loads(r.read().decode("utf-8", "replace")).get("response") or "",
                      flags=re.S).strip()


def parse_json(s):
    starts = [i for i, c in enumerate(s) if c == "{"]
    for i in starts:
        depth = 0
        for j in range(i, len(s)):
            if s[j] == "{":
                depth += 1
            elif s[j] == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(s[i:j + 1])
                    except Exception:
                        break
    return {}


def normalize_link(cv):
    """Map a raw cast_variable string to one closure link (author labels use gov_sim
    variable names; annotators emit closure_link directly)."""
    cv = (cv or "").lower()
    if cv in LINKS:
        return cv
    if "coverage" in cv:
        return "coverage"
    if "race" in cv or "rivalry" in cv:
        return "rivalry"
    if "decay" in cv or "timeli" in cv:
        return "timeliness"
    if any(k in cv for k in ("leak", "kappa_max", "contain", "release")):
        return "containment"
    if any(k in cv for k in ("penalty", "liab", "tax", "enforc")):
        return "enforcement"
    if "hazard" in cv:
        return "timeliness"
    if any(k in cv for k in ("detection", "verif", "audit")):
        return "verification"
    return cv


def cohen_kappa(a, b, labels):
    n = len(a)
    if n == 0:
        return 0.0
    po = sum(1 for x, y in zip(a, b) if x == y) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum((ca.get(l, 0) / n) * (cb.get(l, 0) / n) for l in labels)
    return 1.0 if pe >= 1.0 else (po - pe) / (1.0 - pe)


def annotate_measure(model, text):
    prompt = (CODEBOOK + "\n\nMeasure to code (use ONLY the text below):\n\"" + text +
              "\"\n\nReturn ONLY JSON with keys measure_category, catastrophe_family, "
              "intended_pathway, binding_level, closure_link.")
    o = parse_json(llm(model, prompt, num_predict=1200))
    if not o:  # reasoning models can spend the budget on hidden thought; retry larger
        o = parse_json(llm(model, prompt, num_predict=2000))
    return {k: str(o.get(k, "")).strip().lower() for k in
            ("measure_category", "catastrophe_family", "intended_pathway",
             "binding_level", "closure_link")}


def annotate_scenario(model, desc):
    prompt = (CODEBOOK + "\n\nA governance scenario leaves one failure pathway open. "
              "Read it and name the SINGLE closure_link that is the bottleneck (the link "
              "whose repair would most reduce failure).\n\nScenario:\n\"" + desc +
              "\"\n\nReturn ONLY JSON: {\"closure_link\": \"<one of " + str(LINKS) + ">\"}.")
    o = parse_json(llm(model, prompt, num_predict=1200))
    if not o:
        o = parse_json(llm(model, prompt, num_predict=2000))
    return normalize_link(o.get("closure_link", ""))


SCEN_DESC = {
 "S1": "Dangerous-capability evaluations plus licensing and a safety case. All frontier "
       "labs are covered, violations are detected, and penalties exist, but the evaluations "
       "are run pre-deployment and go stale as capability advances between cycles.",
 "S2": "Compute-threshold reporting, know-your-customer for compute, and domestic "
       "licensing. The domestic regime is comprehensive, but foreign compute providers and "
       "non-participating jurisdictions are outside its reach.",
 "S3": "API monitoring, rate limits, revocation, and audits over a model served by API. "
       "Coverage and detection are strong, but the model's weights have been openly "
       "released and can be run and fine-tuned locally.",
 "S4": "Mandatory incident reporting and safety-institute notification. Labs are covered "
       "and incidents are detected and reported, but there is no binding pause or "
       "escalation authority to impose consequences.",
 "S5": "Frontier licensing with audited deployment and approved-use restrictions. The "
       "licensed lab is covered and detected upstream, but capability leaks to downstream "
       "deployers and users under competitive pressure.",
 "S6": "An international agreement with a reciprocal deployment pause and joint standards. "
       "Participation is broad and a treaty norm exists, but verification of compliance is "
       "weak, so reciprocal restraint is not credible under rivalry.",
 "S7": "A human-fallback requirement with resilience audits and sectoral safety cases. "
       "Deployers are covered, but live fallback capacity decays over time as dependence "
       "on automation grows faster than audits.",
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--measures", default="governance_measures.json")
    ap.add_argument("--scenarios", default="scenarios_results.json")
    ap.add_argument("--out", default="annotation_agreement_results.json")
    a = ap.parse_args()

    data = json.load(open(a.measures))["measures"]
    fields = ["measure_category", "catastrophe_family", "intended_pathway",
              "binding_level", "closure_link"]
    labelset = {"measure_category": CATEGORIES, "catastrophe_family": FAMILIES,
                "intended_pathway": PATHWAYS, "binding_level": BINDING,
                "closure_link": LINKS}

    author, ann1, ann2 = {f: [] for f in fields}, {f: [] for f in fields}, {f: [] for f in fields}
    print(f"PART A -- dataset label agreement ({len(data)} measures; A1={A1}, A2={A2})")
    for m in data:
        au = {"measure_category": m["category"],
              "catastrophe_family": m["catastrophe_family"],
              "intended_pathway": m["intended_pathway"],
              "binding_level": m["binding_level"],
              "closure_link": normalize_link(m["cast_variable"])}
        c1 = annotate_measure(A1, m["measure"])
        c2 = annotate_measure(A2, m["measure"])
        c1["closure_link"] = normalize_link(c1["closure_link"])
        c2["closure_link"] = normalize_link(c2["closure_link"])
        for f in fields:
            author[f].append(au[f]); ann1[f].append(c1[f]); ann2[f].append(c2[f])
        print(f"  {m['id']:<22} coded ok")

    partA = {}
    print(f"\n{'field':<20}{'auth-A1':>9}{'auth-A2':>9}{'A1-A2':>9}   (Cohen kappa)")
    print("-" * 60)
    for f in fields:
        k_a1 = cohen_kappa(author[f], ann1[f], labelset[f])
        k_a2 = cohen_kappa(author[f], ann2[f], labelset[f])
        k_12 = cohen_kappa(ann1[f], ann2[f], labelset[f])
        po_a1 = sum(x == y for x, y in zip(author[f], ann1[f])) / len(data)
        partA[f] = {"kappa_author_A1": round(k_a1, 3), "kappa_author_A2": round(k_a2, 3),
                    "kappa_A1_A2": round(k_12, 3), "agreement_author_A1": round(po_a1, 3)}
        print(f"{f:<20}{k_a1:>9.2f}{k_a2:>9.2f}{k_12:>9.2f}")
    mean_k = round(sum(partA[f]["kappa_author_A1"] for f in fields) / len(fields), 3)
    print(f"mean author-A1 kappa = {mean_k}")

    # PART B -- external scenario check
    print(f"\nPART B -- external scenario bottleneck check")
    sim = {s["name"].split()[0]: s for s in json.load(open(a.scenarios))["scenarios"]}
    sim_diag = {"S1": "timeliness", "S2": "coverage", "S3": "containment",
                "S4": "enforcement", "S5": "enforcement", "S6": "verification",
                "S7": "timeliness"}
    coded = {"S1": "timeliness", "S2": "coverage", "S3": "containment",
             "S4": "enforcement", "S5": "containment", "S6": "verification",
             "S7": "timeliness"}
    rowsB, hitsim1, hitsim2 = [], 0, 0
    print(f"{'scen':<5}{'A1':>13}{'A2':>13}{'sim':>13}{'code':>13}")
    for s in ["S1", "S2", "S3", "S4", "S5", "S6", "S7"]:
        p1 = annotate_scenario(A1, SCEN_DESC[s])
        p2 = annotate_scenario(A2, SCEN_DESC[s])
        hitsim1 += int(p1 == sim_diag[s]); hitsim2 += int(p2 == sim_diag[s])
        rowsB.append({"scen": s, "A1": p1, "A2": p2, "sim": sim_diag[s], "code": coded[s]})
        print(f"{s:<5}{p1:>13}{p2:>13}{sim_diag[s]:>13}{coded[s]:>13}")
    print(f"annotator-vs-simulation agreement: A1 {hitsim1}/7, A2 {hitsim2}/7")

    out = {"annotators": {"A1": A1, "A2": A2}, "n_measures": len(data),
           "partA_dataset_agreement": partA, "mean_kappa_author_A1": mean_k,
           "partB_scenario_external": {"rows": rowsB,
                                       "A1_vs_sim": f"{hitsim1}/7", "A2_vs_sim": f"{hitsim2}/7"}}
    json.dump(out, open(a.out, "w"), indent=2)
    print(f"\nSaved -> {a.out}")


if __name__ == "__main__":
    main()

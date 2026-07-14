#!/usr/bin/env python3
"""export_annotation.py -- generate the expert annotation package.

The load-bearing labels in Cast are author-coded; the paper keeps human expert
annotation as released protocol. This script EXPORTS that protocol as ready-to-use,
blind annotation sheets plus a codebook, so domain experts can double-annotate and we
can report real inter-annotator agreement and adjudicated labels.

Outputs (annotation_package/):
  codebook.md                     -- field definitions and allowed values
  README.md                       -- instructions for annotators / coordinators
  annotate_measures.csv           -- 26 governance measures (blind)
  annotate_scenarios.csv          -- 7 scenario bottleneck + plausibility ratings (blind)
  annotate_events.csv             -- 10 real events (blind)
  annotate_actions_benchmark.csv  -- 12 actions for actor/pathway/variable gold (blind)
  author_reference/*.csv          -- author labels, kept SEPARATE for adjudication only

The blind sheets contain only the source text and empty columns the expert fills; no
author label is shown. Run: python3 export_annotation.py
"""
import csv, json, os
import annotation_agreement as A
import event_pathways as E
import evaluation as V

OUT = "annotation_package"
REF = os.path.join(OUT, "author_reference")


def w(path, header, rows):
    with open(path, "w", newline="") as f:
        c = csv.writer(f)
        c.writerow(header)
        c.writerows(rows)


def codebook():
    lines = []
    lines.append("# Cast annotation codebook\n")
    lines.append("Assign exactly one allowed value per field unless a field says "
                 "'one or more'. Code from the provided text only; do not look up the "
                 "author labels. When uncertain, pick the closest value and add a note.\n")
    lines.append("## Actor subsets (one or more)\n")
    lines.append(V.ROLE_KEY + "\n")
    lines.append("## measure_category (one)\n- " + "\n- ".join(A.CATEGORIES) + "\n")
    lines.append("## catastrophe_family (one)\n")
    lines.append("- misuse = deliberate harmful use\n- loss_of_control = model escapes "
                 "oversight\n- systemic = cascading societal/infrastructure failure\n"
                 "- geopolitical = interstate conflict\n")
    lines.append("## intended_pathway (one or more)\n")
    lines.append("- foreign_free_riding = decisive actor outside jurisdiction\n"
                 "- enforcement_gap = rule exists but violations unobserved/unpunished\n"
                 "- capability_leakage = capability moves from covered to uncovered actor\n"
                 "- open_proliferation = weights released/copied beyond revocable control\n"
                 "- governance_lag = rules calibrated to old capability; new capability "
                 "outruns them\n- rivalry_acceleration = distrust makes restraint "
                 "non-credible; actors race\n")
    lines.append("## binding_level (one)\n- " + "\n- ".join(A.BINDING) +
                 "\n- company_policy\n")
    lines.append("## closure_link / cast_variable (the single link the measure most "
                 "depends on; one)\n")
    lines.append("- coverage = who is bound at all\n- verification = detecting "
                 "violations\n- enforcement = consequences/penalty/liability\n"
                 "- timeliness = keeping pace over time\n- containment = stopping "
                 "capability/weights from spreading\n- rivalry = race pressure\n"
                 "- resilience = human/system fallback\n")
    lines.append("## variable_update direction (for the action benchmark)\n")
    lines.append("For each variable that the action changes, give +1 (increases), "
                 "-1 (decreases), or 0 (unchanged): coverage, verification, enforcement, "
                 "timeliness, containment, leakage, rivalry, resilience.\n")
    lines.append("## evidence_strength / uncertainty\n- high / medium / low\n")
    with open(os.path.join(OUT, "codebook.md"), "w") as f:
        f.write("\n".join(lines))


def readme():
    txt = """# Cast expert annotation package

## What this is
Blind annotation sheets for the load-bearing labels in the Cast governance-measure
framework. Existing automated agreement is moderate on the interpretive labels
(intended pathway, closure link) and low on catastrophe family; human expert
double-annotation is the next validation step. These sheets let you produce it.

## How to use
1. Recruit at least TWO independent annotators per sheet (more is better).
2. Each annotator fills the empty columns using ONLY the provided text and
   `codebook.md`. Do NOT consult the author labels in `author_reference/`.
3. Annotators must not confer while coding.
4. Return each filled CSV (e.g. `annotate_measures_<annotator>.csv`).

## What we compute from the returns
- Per-field inter-annotator agreement (Cohen's / Fleiss' kappa).
- Disagreements adjudicated by a third annotator or discussion; the resolved labels
  become the gold dataset.
- Priority fields (lowest automated agreement, code these most carefully):
  catastrophe_family and intended_pathway.

## Sheets
- annotate_measures.csv          26 governance measures: code category, family,
                                 pathway, binding, closure link, required actor
                                 subsets, verification, enforcement, timeliness,
                                 expected failure mode, evidence strength.
- annotate_scenarios.csv         7 scenarios: name the bottleneck closure link; rate
                                 plausibility, whether the falsifier targets the right
                                 mechanism, and usefulness (1-5).
- annotate_events.csv            10 real events: code pathway, actor subsets, the Cast
                                 variable update, family, and whether the mapping is
                                 grounded in the source; mark uncertainty.
- annotate_actions_benchmark.csv 12 actions: list relevant actor subsets, pathway(s),
                                 and per-variable direction (+1/-1/0).

`author_reference/` holds the current author labels for adjudication ONLY; keep it
away from annotators until coding is complete.
"""
    with open(os.path.join(OUT, "README.md"), "w") as f:
        f.write(txt)


def main():
    os.makedirs(REF, exist_ok=True)
    codebook(); readme()

    # 1. MEASURES (blind) + author reference
    measures = json.load(open("governance_measures.json"))["measures"]
    mcols = ["measure_category", "catastrophe_family", "intended_pathway", "binding_level",
             "closure_link", "required_actor_subsets", "verification_mechanism",
             "enforcement_mechanism", "timeliness_requirement", "expected_failure_mode",
             "evidence_strength", "notes"]
    w(os.path.join(OUT, "annotate_measures.csv"), ["id", "measure_text"] + mcols,
      [[m["id"], m["measure"]] + [""] * len(mcols) for m in measures])
    w(os.path.join(REF, "measures_author.csv"),
      ["id", "measure", "category", "catastrophe_family", "intended_pathway",
       "binding_level", "cast_variable", "target_actor", "verification", "enforcement",
       "scope", "failure_diagnosis"],
      [[m["id"], m["measure"], m["category"], m["catastrophe_family"],
        m["intended_pathway"], m["binding_level"], m["cast_variable"], m["target_actor"],
        m["verification"], m["enforcement"], m["scope"], m["failure_diagnosis"]]
       for m in measures])

    # 2. SCENARIOS (blind) + author reference
    coded_bn = {"S1": "timeliness", "S2": "coverage", "S3": "containment",
                "S4": "enforcement", "S5": "containment", "S6": "verification",
                "S7": "timeliness"}
    scols = ["bottleneck_link", "required_actor_subsets", "scenario_plausible_YN",
             "falsifier_targets_right_YN", "usefulness_1to5", "notes"]
    w(os.path.join(OUT, "annotate_scenarios.csv"),
      ["id", "scenario_description"] + scols,
      [[k, A.SCEN_DESC[k]] + [""] * len(scols) for k in sorted(A.SCEN_DESC)])
    w(os.path.join(REF, "scenarios_author.csv"), ["id", "coded_bottleneck", "description"],
      [[k, coded_bn[k], A.SCEN_DESC[k]] for k in sorted(A.SCEN_DESC)])

    # 3. EVENTS (blind) + author reference
    ecols = ["step1_governance_gap", "step2_capability_or_hazard_movement",
             "step3_control_that_failed", "step4_endpoint_or_harm",
             "intended_pathway", "required_actor_subsets", "cast_variable_update",
             "catastrophe_family", "grounding_supported_YN", "uncertainty_LMH", "notes"]
    w(os.path.join(OUT, "annotate_events.csv"),
      ["id", "event_description", "source_family"] + ecols,
      [[e["id"], e["event"], e["source"]] + [""] * len(ecols) for e in E.EVENTS])
    w(os.path.join(REF, "events_author.csv"),
      ["id", "event", "source_family", "coded_pathway", "coded_bottleneck", "cast_update",
       "actor_hint"],
      [[e["id"], e["event"], e["source"], e["pathway"], e["coded"], e["cast"], e["actor"]]
       for e in E.EVENTS])

    # 4. ACTION/PATHWAY BENCHMARK (blind) + author reference
    acols = ["actor_subsets_A1_A10", "pathways", "variable_updates (+1/-1/0)", "notes"]
    w(os.path.join(OUT, "annotate_actions_benchmark.csv"),
      ["id", "action_description"] + acols,
      [[f"B{i+1}", g["t"]] + [""] * len(acols) for i, g in enumerate(V.GOLD)])
    w(os.path.join(REF, "actions_benchmark_author.csv"),
      ["id", "action", "actors", "pathways", "variable_updates"],
      [[f"B{i+1}", g["t"], " ".join(g["actors"]), " ".join(g["pathways"]),
        " ".join(f"{k}:{v:+d}" for k, v in g["vars"].items())]
       for i, g in enumerate(V.GOLD)])

    # manifest
    files = sorted(os.listdir(OUT)) + ["author_reference/" + x for x in sorted(os.listdir(REF))]
    print(f"Wrote annotation package to {OUT}/ :")
    for f in files:
        print("  " + f)
    print(f"\nBlind sheets: 26 measures, 7 scenarios, 10 events, 12 benchmark actions.")
    print(f"Hand the blind CSVs + codebook.md + README.md to >=2 experts each; keep "
          f"author_reference/ aside for adjudication.")


if __name__ == "__main__":
    main()

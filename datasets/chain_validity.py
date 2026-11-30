#!/usr/bin/env python3
"""chain_validity.py -- is the mechanism chain x1 -> x2 -> ... -> xn valid?

A chain is NOT a proven causal effect; it is a defeasible mechanism hypothesis whose
first node (the measure/policy) is source-grounded and whose later edges are inferences.
We test each edge ADVERSARIALLY: a skeptical judge is asked to REFUTE each link and
told to default to 'refuted' when the link is not well-supported by the source + general
knowledge. We report how many edges survive refutation and how many chains survive with
ALL edges intact. This is a reproducibility/robustness signal (the judge reasons against
the real excerpt), not proof of correctness -- that remains the human expert audit.

Edges tested per chain:
  e1: gap        -> capability/hazard movement
  e2: movement   -> control that failed
  e3: control    -> endpoint/harm
  e4: endpoint   -> pathway label
  e5: pathway    -> bottleneck (the diagnosed weak link)
"""
import json, os, re, math, urllib.request, collections

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = os.environ.get("VALIDITY_MODEL", "claude-sonnet-4-6")
EDGES = ["gap->movement", "movement->control", "control->endpoint",
         "endpoint->pathway", "pathway->bottleneck"]


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = (z / d) * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return round(p, 3), round(max(0, c - h), 3), round(min(1, c + h), 3)


def anthropic(prompt, max_tokens=400):
    body = {"model": MODEL, "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request("https://api.anthropic.com/v1/messages",
        data=json.dumps(body).encode(),
        headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"],
                 "anthropic-version": "2023-06-01", "content-type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=120) as r:
        d = json.loads(r.read().decode("utf-8", "replace"))
    return "".join(b.get("text", "") for b in d.get("content", []))


def parse(s):
    m = re.search(r"\{.*\}", s or "", re.S)
    if not m:
        return {}
    try:
        return json.loads(m.group(0))
    except Exception:
        return {}


def prompt_for(r):
    c, rl = r["chain_label"], r["repair_label"]
    return (
        "You are a skeptical AI-governance reviewer. Your job is to REFUTE, not to agree. "
        "Given a source excerpt and a proposed mechanism chain, decide for EACH edge whether "
        "the later step is a well-supported inference from the earlier step plus the source and "
        "general domain knowledge. If an edge is a leap, a non-sequitur, or unsupported, mark it "
        "refuted. Default to \"refuted\" whenever you are unsure.\n\n"
        f"Source excerpt: \"{r['source']['excerpt']}\"\n"
        f"Summary: {r['task_input']['summary']}\n\n"
        f"Chain:\n  gap: {c['governance_gap']}\n  movement: {c['capability_movement']}\n"
        f"  control_failed: {c['control_failed']}\n  endpoint: {c['endpoint_or_harm']}\n"
        f"  pathway: {c['pathway']}\n  bottleneck: {rl['bottleneck']}\n\n"
        "For each edge answer \"ok\" (survives refutation) or \"refuted\":\n"
        "  e1 gap->movement, e2 movement->control, e3 control->endpoint, "
        "e4 endpoint->pathway, e5 pathway->bottleneck.\n"
        'Return ONLY JSON: {"e1":"ok/refuted","e2":"...","e3":"...","e4":"...","e5":"...",'
        '"worst_edge":"<e1..e5 or none>","note":"<short>"}')


def main():
    rows = [json.loads(l) for l in open(os.path.join(HERE, "chains.jsonl"))]
    per_edge = {e: [0, 0] for e in EDGES}   # [survived, total]
    chains_all_ok = 0
    results = []
    for r in rows:
        # A failed API call must stop the run, not count as five refuted edges.
        o = parse(anthropic(prompt_for(r)))
        verd = [str(o.get(f"e{i+1}", "refuted")).lower().startswith("ok") for i in range(5)]
        for e, v in zip(EDGES, verd):
            per_edge[e][0] += int(v); per_edge[e][1] += 1
        allok = all(verd)
        chains_all_ok += allok
        results.append({"id": r["id"], "pathway": r["chain_label"]["pathway"],
                        "edges": {e: ("ok" if v else "refuted") for e, v in zip(EDGES, verd)},
                        "all_ok": allok, "worst_edge": o.get("worst_edge", ""),
                        "note": o.get("note", "")})
        print(f"  {r['id']:5} {'ALL-OK' if allok else 'BROKE '} "
              + " ".join(f"{e.split('->')[0][:4]}:{'Y' if v else 'N'}" for e, v in zip(EDGES, verd)))

    n = len(rows)
    edge_surv = {e: wilson(s, t) for e, (s, t) in per_edge.items()}
    total_edges = sum(t for _, t in per_edge.values())
    total_surv = sum(s for s, _ in per_edge.values())
    out = {"model": MODEL, "n_chains": n,
           "edge_survival": edge_surv,
           "overall_edge_survival": wilson(total_surv, total_edges),
           "chains_all_edges_survive": wilson(chains_all_ok, n),
           "rows": results}
    json.dump(out, open(os.path.join(HERE, "chain_validity_results.json"), "w"), indent=2)
    print("\n--- adversarial chain-validity (skeptic tries to REFUTE each edge) ---")
    for e in EDGES:
        p, lo, hi = edge_surv[e]
        print(f"  {e:20} survives {p} 95% CI [{lo},{hi}]")
    p, lo, hi = out["overall_edge_survival"]
    print(f"  overall edge survival: {p} [{lo},{hi}]   ({total_surv}/{total_edges} edges)")
    p, lo, hi = out["chains_all_edges_survive"]
    print(f"  chains with ALL edges intact: {p} [{lo},{hi}]   ({chains_all_ok}/{n})")
    print("Saved -> datasets/chain_validity_results.json")


if __name__ == "__main__":
    main()

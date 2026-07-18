#!/usr/bin/env python3
"""stakeholder_coverage.py -- evaluate GPS's stakeholder modeling (Layer 2): for a
policy, does it identify the RIGHT affected parties? A blind LLM lists the
stakeholders it thinks a policy affects (grouped primary/secondary/tertiary, with
impact direction); we score recall against an author-coded expected set. This
validates the consequence map's 'who is affected' step, not just the final
recommendation.

Caveat: the expected set is author-coded (like the codebook), so this measures
coverage against an explicit hand-built key, not ground truth---an anchor, not a
gold standard. The LLM is blind to the key.
"""
import os, json, re, urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = os.environ.get("AGENT_MODEL", "claude-sonnet-4-6")

# policy -> author-coded expected affected stakeholders (canonical keywords for fuzzy match)
EXPECTED = {
 "Ban exports of advanced AI GPUs to rival states": {
   "primary": ["gpu manufacturer", "rival-state ai lab"],
   "secondary": ["cloud provider", "ai startup", "university"],
   "tertiary": ["worker", "consumer", "allied government"]},
 "Fund worker retraining for AI-driven job displacement": {
   "primary": ["displaced worker", "employer"],
   "secondary": ["union", "retraining provider", "small business"],
   "tertiary": ["consumer", "tax base", "government"]},
 "Require a license to train frontier AI models": {
   "primary": ["frontier lab", "regulator"],
   "secondary": ["compute provider", "downstream deployer"],
   "tertiary": ["national security", "consumer", "allied state"]},
 "Require provenance labels and platform liability for deepfakes": {
   "primary": ["platform", "fraud victim"],
   "secondary": ["bank", "vulnerable/elderly", "content creator"],
   "tertiary": ["election integrity", "public trust"]},
}
KEY = {  # canonical -> match substrings (lowercased)
 "gpu manufacturer": ["gpu maker", "chip maker", "chipmaker", "nvidia", "amd", "semiconductor", "chip manufactur"],
 "rival-state ai lab": ["chinese", "china", "rival", "foreign lab", "adversary", "sanctioned"],
 "cloud provider": ["cloud", "hyperscaler", "data center", "datacenter"],
 "ai startup": ["startup", "small ai", "smaller ai", "downstream develop"],
 "university": ["universit", "academ", "research institut"],
 "worker": ["worker", "employee", "labor", "labour", "job"],
 "consumer": ["consumer", "public", "citizen", "user"],
 "allied government": ["allied", "ally", "partner nation", "other government", "third countr"],
 "displaced worker": ["worker", "displaced", "employee", "laid off", "job loss"],
 "employer": ["employer", "firm", "compan", "business"],
 "union": ["union", "labor organiz", "labour organiz"],
 "retraining provider": ["retrain", "reskill", "training provider", "education", "community college"],
 "small business": ["small business", "sme", "small firm"],
 "tax base": ["tax", "fiscal", "public revenue", "treasury"],
 "government": ["government", "state", "public sector", "agency"],
 "frontier lab": ["frontier lab", "ai develop", "openai", "anthropic", "google deepmind", "large ai"],
 "regulator": ["regulator", "oversight", "agency", "authority"],
 "compute provider": ["compute", "cloud", "chip", "gpu"],
 "downstream deployer": ["deployer", "downstream", "application", "enterprise user"],
 "national security": ["national security", "defense", "defence", "military", "security agency"],
 "allied state": ["allied", "ally", "partner nation", "other countr", "third countr"],
 "platform": ["platform", "social media", "hosting", "tech compan"],
 "fraud victim": ["victim", "defrauded", "scam target", "fraud"],
 "bank": ["bank", "financial", "payment"],
 "vulnerable/elderly": ["elderly", "older", "vulnerable", "senior"],
 "content creator": ["creator", "artist", "musician", "voice actor", "journalist"],
 "election integrity": ["election", "democrac", "voter", "disinformation"],
 "public trust": ["trust", "public confidence", "information ecosystem"],
}


def anthropic(prompt, max_tokens=500):
    body = {"model": MODEL, "max_tokens": max_tokens, "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request("https://api.anthropic.com/v1/messages",
        data=json.dumps(body).encode(),
        headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01",
                 "content-type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=120) as r:
        return "".join(b.get("text", "") for b in json.loads(r.read().decode("utf-8", "replace")).get("content", []))


def list_stakeholders(policy):
    p = ("List the stakeholders a given AI-governance policy would affect. Group them as primary, "
         "secondary, tertiary, and give each an impact direction (+ helped / - harmed / mixed). "
         "Reason only from the policy; do not assume any answer key.\n\n"
         f"Policy: {policy}\n\n"
         'Return ONLY JSON: {"primary":[{"who":"...","impact":"+/-/mixed"}],"secondary":[...],"tertiary":[...]}.')
    m = re.search(r"\{.*\}", anthropic(p), re.S)
    try:
        return json.loads(m.group(0))
    except Exception:
        return {}


def covered(canonical, predicted_text):
    subs = KEY.get(canonical, [canonical])
    return any(s in predicted_text for s in subs)


def main():
    pool = ThreadPoolExecutor(max_workers=4)
    preds = list(pool.map(list_stakeholders, EXPECTED.keys()))
    rows, tot_hit, tot_n = [], 0, 0
    for (policy, exp), pred in zip(EXPECTED.items(), preds):
        pred_text = json.dumps(pred).lower()
        per_tier = {}
        for tier, canons in exp.items():
            hit = sum(covered(c, pred_text) for c in canons)
            per_tier[tier] = f"{hit}/{len(canons)}"
            tot_hit += hit; tot_n += len(canons)
        rows.append({"policy": policy, "coverage_by_tier": per_tier, "predicted": pred})
        print(f"\n== {policy}")
        for tier, s in per_tier.items():
            print(f"   {tier}: {s}")
    overall = round(tot_hit / tot_n, 3) if tot_n else 0
    out = {"model": MODEL, "n_policies": len(EXPECTED),
           "overall_stakeholder_recall": overall, "n_expected": tot_n, "n_recovered": tot_hit,
           "note": "recall of an author-coded expected stakeholder set; LLM blind to the key; anchor not gold",
           "rows": rows}
    json.dump(out, open(os.path.join(HERE, "stakeholder_coverage_results.json"), "w"), indent=2)
    print(f"\noverall stakeholder recall: {tot_hit}/{tot_n} = {overall}")
    print("Saved -> stakeholder_coverage_results.json")


if __name__ == "__main__":
    main()

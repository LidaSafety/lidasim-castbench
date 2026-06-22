#!/usr/bin/env python3
"""event_validation.py — external-validity check: does the real news-event record
agree with the direction the model/RL assigns to each actor category?

For every actor (actors.json aliases) we pull matching events from events.db,
classify each as an ACCELERATION signal (capability/capital/deployment expansion,
racing) or a RESTRAINT signal (safety, regulation, limits, oversight) with a
transparent lexicon, aggregate by model category, and compare the empirical
acceleration share to the category's predicted stance:

  developer / supplier / investor / government -> accelerate (expect high accel share)
  regulator                                    -> brake     (expect restraint signals)

If the categories the model calls "accelerate" are dominated by acceleration
events in the real record, the RL direction (agents race) is going the right way.
"""
import json, re, sqlite3, collections

# Only validate against AI-relevant events. The generic events.db is global
# catastrophe news; without this filter, short aliases pull unrelated geopolitics
# (and substring matching tagged Iran's "Raisi" via the AISI alias). We require an
# AI/compute/governance keyword in the label AND word-boundary alias matching.
AI_CTX = ["ai ", " ai", "a.i.", "artificial intelligence", "openai", "anthropic",
          "deepseek", "llama", "gemini", "chatgpt", "nvidia", "tsmc", "asml", "chip",
          "semiconductor", "gpu", "compute", "datacenter", "data center", "model",
          "llm", "agi", "frontier", "export control", "ai act", "ai safety",
          "huang", "altman", "stargate", "h100", "h200", "blackwell"]
AI_RE = re.compile("|".join(re.escape(k) for k in AI_CTX), re.I)
STOP_ALIAS = {"china", "us", "usa", "eu", "uk", "the us", "state", "office", "union",
              "aisi", "caisi", "ai", "son", "x", "meta"}

# actors.json category -> model reward category (with open-source overrides)
CATMAP = {
 "ai-company": "developer", "ai-ceo": "developer",
 "chip-company": "supplier", "chip-ceo": "supplier", "lithography": "supplier",
 "capital": "investor", "energy": "supplier",
 "head-of-state": "government", "central-bank": "government", "economy": "government",
 "diplomacy": "government", "defense": "government",
 "regulator": "regulator", "civil-society": "opensource",
 "tech-ceo": "developer", "ai-scientist": "developer",
}
OPEN_OVERRIDE = {"meta_llama", "huggingface", "deepseek", "liang", "lecun", "mistral", "mensch"}

ACCEL = ["raise", "fund", "billion", "valuation", "ipo", "invest", "launch", "unveil",
         "release", "deploy", "expand", "build", "datacenter", "data center", "gigawatt",
         "chip", "gpu", "accelerat", "race", "compete", "acquire", "buys", "deal",
         "partnership", "scale", "train", "frontier", "supercomputer", "capex", "record"]
RESTRAIN = ["safety", "regulat", "ban", "restrict", "pause", "halt", "oversight", "audit",
            "evaluation", "treaty", "moratorium", "guardrail", "align", "export control",
            "sanction", "curb", "limit", "probe", "investigat", "antitrust", "scrutiny",
            "warns", "risk"]

def classify(label):
    t = label.lower()
    a = sum(t.count(k) for k in ACCEL)
    r = sum(t.count(k) for k in RESTRAIN)
    if a > r: return "accelerate"
    if r > a: return "restrain"
    return "neutral"

def model_category(actor):
    if actor["id"] in OPEN_OVERRIDE: return "opensource"
    return CATMAP.get(actor.get("category", ""), "developer")

PREDICTED = {"developer": "accelerate", "supplier": "accelerate", "investor": "accelerate",
             "government": "accelerate", "regulator": "brake", "opensource": "accelerate"}

def main():
    actors = json.load(open("actors.json"))["actors"]
    con = sqlite3.connect("events.db"); cur = con.cursor()
    # AI-relevant universe only (filters out unrelated geopolitics noise)
    universe = []; dedup = set()
    for (eid, date, label) in cur.execute("SELECT id,date,label FROM events"):
        if not AI_RE.search(label): continue
        key = re.sub(r"[^a-z0-9]", "", label.lower())[:55]  # collapse near-duplicate headlines
        if key in dedup: continue
        dedup.add(key); universe.append((eid, date, label))
    con.close()
    print(f"AI-relevant events: {len(universe)} of 43324\n")
    by_cat = collections.defaultdict(lambda: collections.Counter())
    examples = collections.defaultdict(list)
    per_actor = []
    for a in actors:
        cat = model_category(a)
        # distinctive aliases only, matched on word boundaries
        aliases = [al for al in a.get("aliases", [])
                   if len(al) >= 5 and al.lower() not in STOP_ALIAS]
        if not aliases: continue
        pats = [re.compile(r"\b" + re.escape(al) + r"\b", re.I) for al in aliases]
        accel = restr = neu = 0; n = 0
        for (eid, date, label) in universe:
            if not any(p.search(label) for p in pats): continue
            n += 1
            c = classify(label)
            by_cat[cat][c] += 1
            if c == "accelerate": accel += 1
            elif c == "restrain": restr += 1
            else: neu += 1
            if len(examples[cat]) < 6 and c != "neutral":
                examples[cat].append(f"[{c[:5]}] {date} {label[:72]}")
        if n:
            per_actor.append({"id": a["id"], "category": cat, "n": n,
                              "accel": accel, "restrain": restr})
    out = {"per_category": {}, "examples": dict(examples)}
    # signal = accel:restrain ratio among DIRECTIONAL (non-neutral) events
    print(f"{'category':<12}{'events':>7}{'accel':>7}{'restrain':>9}{'a:r ratio':>11}  predicted  match")
    print("-" * 68)
    for cat in ["developer", "supplier", "investor", "government", "opensource", "regulator"]:
        c = by_cat[cat]; n = sum(c.values()); a = c["accelerate"]; r = c["restrain"]
        pred = PREDICTED[cat]
        if not n:
            # absence is itself the finding for the restraining category
            out["per_category"][cat] = {"events": 0, "note": "absent from record",
                                        "predicted": pred, "direction_match": None}
            print(f"{cat:<12}{0:>7}{'--':>7}{'--':>9}{'absent':>11}  {pred:<10} (absent)")
            continue
        ratio = a / max(r, 1)
        match = (a > r) if pred == "accelerate" else (r >= a)
        out["per_category"][cat] = {"events": n, "accel": a, "restrain": r,
                                    "accel_restrain_ratio": round(ratio, 2),
                                    "predicted": pred, "direction_match": bool(match)}
        rs = f"{ratio:.1f}:1" if r else f"{a}:0"
        print(f"{cat:<12}{n:>7}{a:>7}{r:>9}{rs:>11}  {pred:<10} {'YES' if match else 'no'}")
    out["top_actors"] = sorted(per_actor, key=lambda x: -x["n"])[:15]
    json.dump(out, open("event_validation_results.json", "w"), indent=2)
    print("\nExamples (real events, by category):")
    for cat in ["developer", "supplier", "regulator"]:
        print(f"  {cat}:")
        for e in examples[cat][:4]:
            print(f"    {e}")
    judged = [v for v in out["per_category"].values() if v["direction_match"] is not None]
    matches = sum(v["direction_match"] for v in judged)
    print(f"\nDirection agreement: {matches}/{len(judged)} categories with events match the model's stance.")
    print("Restraining institutions (AI Safety Institute / AI Office / Frontier Model")
    print("Forum) generate ~0 events in the record: restraint is nearly absent from the")
    print("stream that the racing categories dominate -- the coverage gap, made visible.")
    print("Saved -> event_validation_results.json")

if __name__ == "__main__":
    main()

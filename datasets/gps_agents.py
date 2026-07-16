#!/usr/bin/env python3
"""gps_agents.py -- Phase-1 richer world state for GPS: heterogeneous citizen groups,
first-class company agents, an economy state, and three interacting governance
jurisdictions. Minimal by design (per the scope rule: each part earns its place by
changing an adoption decision). Deterministic; no API.

  citizens  -> weighted public opinion ---\
  companies -> industry pressure ----------+--> jurisdiction adoption --> international
  economy   -> jobs/innovation salience --/        (3 archetypes)          feedback

Every addition exists because it changes the governance outcome, not for realism.
"""
import os, json

HERE = os.path.dirname(os.path.abspath(__file__))

# ---- 5 citizen groups: population share + how much they weight each concern dimension ----
# dims: jobs, cost_of_living, safety (scams/deepfakes/child), innovation(+ = pro-innovation, anti heavy reg)
CITIZENS = {  # group: (pop_share, {jobs, cost, safety, innovation})
 "workers":        (0.35, {"jobs": 0.9, "cost": 0.6, "safety": 0.3, "innovation": 0.1}),
 "consumers":      (0.30, {"jobs": 0.3, "cost": 0.7, "safety": 0.9, "innovation": 0.2}),
 "parents":        (0.10, {"jobs": 0.3, "cost": 0.4, "safety": 1.0, "innovation": 0.1}),
 "tech_workers":   (0.15, {"jobs": 0.5, "cost": 0.3, "safety": 0.3, "innovation": 0.9}),
 "small_business": (0.10, {"jobs": 0.4, "cost": 0.6, "safety": 0.4, "innovation": 0.7}),
}

# ---- 4 company archetypes: objective weights + how exposed each is to a measure's compliance burden ----
COMPANIES = {  # archetype: (market_weight, exposure to a "heavy frontier" measure vs a "narrow consumer" measure)
 "frontier_lab":       {"clout": 0.40, "frontier_exposure": 1.0, "consumer_exposure": 0.2},
 "cloud_provider":     {"clout": 0.25, "frontier_exposure": 0.6, "consumer_exposure": 0.2},
 "open_source":        {"clout": 0.15, "frontier_exposure": 0.8, "consumer_exposure": 0.1},
 "application_company":{"clout": 0.20, "frontier_exposure": 0.2, "consumer_exposure": 0.5},
}

# ---- 3 governance jurisdiction archetypes: how they weight citizen opinion vs industry vs state priority ----
JURISDICTIONS = {  # archetype: (citizen_weight, industry_weight, state_prior)
 "democratic":       {"citizen": 0.7, "industry": 0.5, "state_prior": 0.0},
 "authoritarian":    {"citizen": 0.2, "industry": 0.2, "state_prior": 0.6},   # state priority dominates
 "regulatory_union": {"citizen": 0.5, "industry": 0.3, "state_prior": 0.4},   # strong regulatory culture
}

# ---- measures, described by (effect on each citizen dimension, whether it is "frontier-heavy" or "consumer") ----
# citizen effect: how the measure changes each dimension for citizens (+ good, - bad, from the public's view)
MEASURES = {
 "frontier_license": {"kind": "frontier",
   "effect": {"jobs": -0.3, "cost": -0.1, "safety": +0.6, "innovation": -0.7}, "state_priority": 0.3},
 "deepfake_ban":     {"kind": "consumer",
   "effect": {"jobs": 0.0, "cost": 0.0, "safety": +0.9, "innovation": -0.2}, "state_priority": 0.5},
}


def public_opinion(measure):
    eff = MEASURES[measure]["effect"]
    total, detail = 0.0, {}
    for g, (share, w) in CITIZENS.items():
        s = sum(w[d] * eff[d] for d in eff) / sum(w.values())   # group net support in [-1,1]-ish
        detail[g] = round(s, 2); total += share * s
    return round(total, 3), detail


def industry_pressure(measure):
    kind = MEASURES[measure]["kind"]
    key = "frontier_exposure" if kind == "frontier" else "consumer_exposure"
    # opposition = clout-weighted exposure (more exposed -> lobby/delay/offshore)
    p = sum(c["clout"] * c[key] for c in COMPANIES.values())
    responses = {a: ("lobby/offshore" if c[key] >= 0.7 else "comply" if c[key] >= 0.3 else "neutral")
                 for a, c in COMPANIES.items()}
    return round(p, 3), responses


def adopt(measure, juris, intl_pressure=0.0):
    op, _ = public_opinion(measure)
    ip, _ = industry_pressure(measure)
    w = JURISDICTIONS[juris]
    sp = MEASURES[measure]["state_priority"]
    score = w["citizen"] * op + w["state_prior"] * sp - w["industry"] * (ip + intl_pressure)
    return round(1 / (1 + 2.718281828 ** (-4 * score)), 2)


def company_interaction(open_release):
    """Companies react to EACH OTHER, not only to government. An open-weight release
    lowers the capability barrier -> frontier labs accelerate to stay ahead ->
    cloud providers expand capacity -> application firms adopt downstream. Returns a
    deployment-acceleration factor (>1 when the race is on) and the reaction chain."""
    if not open_release:
        return 1.0, ["frontier controls bind: no open release; labs hold pace"]
    accel = 1.0 + (COMPANIES["frontier_lab"]["clout"] * 0.6
                   + COMPANIES["cloud_provider"]["clout"] * 0.4
                   + COMPANIES["application_company"]["clout"] * 0.3)
    chain = ["open-source release lowers the capability barrier",
             "frontier lab accelerates to stay ahead",
             "cloud provider expands capacity",
             "application firms adopt downstream"]
    return round(accel, 3), chain


def international_negotiation():
    """Make 'governments negotiate' concrete: a compute-treaty round between two
    jurisdictions and its endogenous effect on competition and A's policy stringency.
    B weights competitiveness (state_prior) over coordination, so it rejects; frontier
    activity then relocates to B, raising competition and forcing A to soften."""
    b_rejects = JURISDICTIONS["authoritarian"]["state_prior"] > 0.4
    traj = ["Country A proposes a compute-reporting treaty"]
    intl_delta, stringency_delta = 0.0, 0.0
    if b_rejects:
        traj += ["Country B rejects (prioritizes competitiveness)",
                 "frontier compute relocates toward B",
                 "international competition pressure rises",
                 "Country A softens its measure to avoid falling behind"]
        intl_delta, stringency_delta = 0.15, 0.20
    return {"trajectory": traj, "intl_comp_delta": intl_delta, "A_stringency_delta": stringency_delta}


def full_loop(years=(2026, 2027, 2028, 2029, 2030)):
    """The full richer transition, one round per year, for a democratic jurisdiction:
    World state -> companies act -> citizens respond -> governments negotiate ->
    policies -> implementation -> AI deployment -> economy -> updated world state."""
    W = {"cap": 9.0, "deploy": 0.40, "unemp": 0.05, "productivity": 1.0, "concern": 0.60,
         "incidents": 0.60, "intl_comp": 0.70, "cov_consumer": 0.50, "cov_frontier": 0.05}
    nego = international_negotiation()   # A_t: the governments' negotiation round
    traj = []
    for y in years:
        # --- companies act on EACH OTHER: weak frontier governance -> open release -> race ---
        open_release = W["cov_frontier"] < 0.30
        accel, cascade = company_interaction(open_release)
        # citizens respond: unemployment amplifies workers' jobs concern; incidents amplify safety concern
        op_cons, _ = public_opinion("deepfake_ban"); op_front, _ = public_opinion("frontier_license")
        op_cons += 0.4 * W["incidents"]; op_front += 0.5 * max(0.0, W["unemp"] - 0.05)  # state modulation
        # companies act on government
        ip_cons, _ = industry_pressure("deepfake_ban"); ip_front, _ = industry_pressure("frontier_license")
        # governments negotiate: the treaty round raises intl pressure and softens A's frontier stringency
        intl = 0.25 * W["intl_comp"] + nego["intl_comp_delta"]
        w = JURISDICTIONS["democratic"]
        front_stringency = 0.3 - nego["A_stringency_delta"]   # negotiation softens A's measure
        p_cons = 1 / (1 + 2.718281828 ** (-4 * (w["citizen"] * op_cons + 0.5 * 0.5 - w["industry"] * ip_cons)))
        p_front = 1 / (1 + 2.718281828 ** (-4 * (w["citizen"] * op_front + w["state_prior"] * front_stringency - w["industry"] * (ip_front + intl))))
        adopt_cons, adopt_front = p_cons >= 0.5, p_front >= 0.5
        # implementation: coverage gain scaled by effectiveness (frontier measures resisted -> less gain)
        if adopt_cons: W["cov_consumer"] = min(1.0, W["cov_consumer"] + 0.10 * 0.8)
        if adopt_front: W["cov_frontier"] = min(1.0, W["cov_frontier"] + 0.10 * 0.7)
        # --- companies -> deployment -> capability -> economy (capability is ENDOGENOUS) ---
        W["deploy"] = min(1.0, W["deploy"] + 0.15 * accel * min(1.0, W["cap"] / 10))
        cap_growth = (1.35 if W["cov_frontier"] > 0.3 else 1.55) + 0.25 * (accel - 1.0)
        W["cap"] *= cap_growth
        W["productivity"] = round(W["productivity"] * (1 + 0.05 * W["deploy"]), 3)
        W["unemp"] = round(min(0.30, W["unemp"] + 0.02 * W["deploy"] * min(1.0, W["cap"] / 10)), 3)
        W["incidents"] = round(max(0.0, min(1.0, (0.3 + 0.5 * min(1.0, W["cap"] / 15) + 0.3 * W["deploy"]) * (1 - 0.6 * W["cov_consumer"] - 0.4 * W["cov_frontier"]))), 2)
        W["concern"] = round(max(0.0, min(1.0, 0.3 + 0.5 * W["incidents"] + 1.5 * max(0.0, W["unemp"] - 0.05))), 2)
        W["intl_comp"] = round(min(1.0, W["intl_comp"] + 0.02 * (accel - 1.0)), 3)  # race feeds competition
        traj.append({"year": y, "cap": round(W["cap"], 1), "unemp": W["unemp"], "productivity": W["productivity"],
                     "concern": W["concern"], "deploy": round(W["deploy"], 2),
                     "cov_consumer": round(W["cov_consumer"], 2), "cov_frontier": round(W["cov_frontier"], 2),
                     "accel": accel, "open_release": open_release,
                     "adopted": [m for m, a in [("consumer", adopt_cons), ("frontier", adopt_front)] if a]})
    return {"trajectory": traj, "company_cascade": company_interaction(True)[1], "negotiation": nego}


def main():
    out = {"citizen_groups": len(CITIZENS), "company_archetypes": len(COMPANIES),
           "jurisdiction_archetypes": len(JURISDICTIONS), "measures": {}}
    for m in MEASURES:
        op, detail = public_opinion(m); ip, resp = industry_pressure(m)
        # round 1: each jurisdiction decides independently
        r1 = {j: adopt(m, j) for j in JURISDICTIONS}
        # international feedback: if the union or authoritarian adopts, the democratic one faces
        # extra "falling behind / offshoring" industry pressure next round
        intl = 0.25 if (r1["regulatory_union"] >= 0.5 or r1["authoritarian"] >= 0.5) else 0.0
        r2_dem = adopt(m, "democratic", intl_pressure=intl)
        out["measures"][m] = {"public_opinion": op, "citizen_breakdown": detail,
                              "industry_pressure": ip, "company_responses": resp,
                              "adoption_round1": r1, "democratic_after_intl_feedback": r2_dem}
        print(f"\n== {m} ==")
        print(f"  public opinion (pop-weighted): {op}   by group: {detail}")
        print(f"  industry pressure {ip}   responses: {resp}")
        print(f"  adoption: " + "  ".join(f"{j}={p}" for j, p in r1.items()))
        print(f"  democratic after intl feedback (intl_pressure={intl}): {r2_dem}")
    loop = full_loop(); out["full_loop_democratic_2026_2030"] = loop
    print("\n== inter-company cascade (companies react to EACH OTHER) ==")
    print("  " + " -> ".join(loop["company_cascade"]))
    print("\n== international negotiation (concrete treaty round) ==")
    print("  " + " -> ".join(loop["negotiation"]["trajectory"]))
    print(f"  effect: intl_comp +{loop['negotiation']['intl_comp_delta']}, A frontier stringency -{loop['negotiation']['A_stringency_delta']}")
    print("\n== full loop (democratic): World state -> companies(each other) -> citizens -> govern -> policy -> implementation -> deployment -> capability -> economy ->")
    print(f"{'yr':>4s} {'cap':>6s} {'deploy':>6s} {'unemp':>6s} {'prod':>5s} {'conc':>5s} {'cons.cov':>8s} {'front.cov':>9s}  adopted")
    for w in loop["trajectory"]:
        print(f"{w['year']:>4d} {w['cap']:>6.1f} {w['deploy']:>6.2f} {w['unemp']:>6.3f} {w['productivity']:>5.2f} {w['concern']:>5.2f} "
              f"{w['cov_consumer']:>8.2f} {w['cov_frontier']:>9.2f}  {','.join(w['adopted'])}")
    json.dump(out, open(os.path.join(HERE, "gps_agents_results.json"), "w"), indent=2)
    print("Saved -> gps_agents_results.json")


if __name__ == "__main__":
    main()

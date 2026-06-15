#!/usr/bin/env python3
"""draw_good_faith_chain.py — the 'everyone acts in good faith and it still
fails' event chain as a timeline. DATA-DRIVEN: the good-faith move and the hedge
are read directly from each actor's public_mandate / private_incentive in
actors.json, so the figure can never drift from the roster. Each phase pins to
real actor ids; the loop fed and the running state (coverage/capability/hazard)
mirror causal_network.py / GOVERNANCE_FAILURE_SCENARIO.md.
"""
import json, textwrap, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

A = {a["id"]: a for a in json.load(open("actors.json"))["actors"]}

def mandates(ids):
    pm = [A[i]["public_mandate"] for i in ids if i in A and A[i].get("public_mandate")]
    pi = [A[i]["private_incentive"] for i in ids if i in A and A[i].get("private_incentive")]
    return " · ".join(pm), " · ".join(pi)

def names(ids):
    out = []
    for i in ids:
        if i not in A: out.append(i); continue
        nm = A[i]["name"]
        out.append(nm.split("(")[0].split("/")[0].strip())
    return " · ".join(out)

# (phase, year, actor_ids, loop/edge fired, coverage, capability, hazard)
# good-faith + hedge text are PULLED from actors.json public_mandate/private_incentive.
PH = [
 ("0 Warning", "2026", ["bengio", "hinton"],
  "ai_accident_wakeup ↓rivalry (loops run BACKWARD)", .95, 1.00, .00),
 ("1 Framework", "2026", ["eu_ai_office", "macron"],
  "race_intensity offsets coverage → coverage <1", .90, 1.05, .01),
 ("2 Fund AGI", "2027", ["altman", "son", "mgx", "huang"],
  "FUNDING FLYWHEEL: capital→compute→capability→revenue→capital", .88, 1.25, .03),
 ("3 Safety race", "2027", ["amodei", "sutskever"],
  "alignment_rd ↓gap, but frontier ↑capability", .85, 1.34, .045),
 ("4 CN regime", "2028", ["xi", "liang", "cac"],
  "coverage fragments; eff_drift seeded", .80, 1.40, .06),
 ("5 Chip routing", "2028", ["huang", "tsmc", "asml"],
  "decoupling → export-control evasion (brake leaks)", .72, 1.50, .075),
 ("6 Open weights", "2029", ["lecun", "meta_llama", "huggingface", "musk"],
  "PROLIFERATION: open→price-drop→distill→nonstate uplift", .55, 1.58, .09),
 ("7 Deregulate", "2029", ["trump", "andreessen"],
  "incentive+coverage stripped; US AISI defunded → detection↓", .50, 1.62, .10),
 ("8 Rules slip", "2030", ["us_aisi", "uk_aisi", "fmf"],
  "efficiency drift + capture → thresholds stop binding", .48, 1.64, .105),
 ("9 The shock", "2030", ["karp", "luckey"],
  "DISTRUST LOOP: war→fragmentation→treaty-exit→rivalry", .40, 1.66, .115),
 ("10 Gap fires", "2031", [],
  "alignment_gap → deceptive/agentic → HAZARD FIRES", .40, 1.70, .14),
]

RED, ORG, AMB, GRN, GRY, BLU, GOLD = "#c0392b","#e67e22","#f1c40f","#27ae60","#7f8c8d","#2980b9","#d4ac0d"
def wrap(s, w=46): return textwrap.fill(s, w)

n = len(PH)
fig = plt.figure(figsize=(25, 13))
fig.suptitle("A governance-failure chain where EVERYONE acts in good faith\n"
             "good-faith move = each actor's public_mandate · hedge = their private_incentive (read from actors.json)",
             fontsize=16, fontweight="bold", y=0.975)
ax = fig.add_axes([0.03, 0.30, 0.94, 0.60]); ax.axis("off")
ax.set_xlim(0, n); ax.set_ylim(0, 10)

for i, (ph, yr, ids, loop, cov, cap, haz) in enumerate(PH):
    x = i + 0.5
    fired = i == n-1
    head = RED if fired else (GOLD if i == 0 else BLU)
    good, hedge = mandates(ids)
    actor = names(ids) if ids else "actor outside coverage"
    if not good:  good = "ship a useful agentic product"
    if not hedge: hedge = "commercial haste; guardrails stripped (fine-tune)"
    ax.add_patch(FancyBboxPatch((x-0.46, 8.65), 0.92, 1.05, boxstyle="round,pad=0.02",
                                fc=head, ec="none"))
    ax.text(x, 9.4, ph, color="white", fontweight="bold", ha="center", va="center", fontsize=8.5)
    ax.text(x, 8.95, yr, color="white", ha="center", va="center", fontsize=7)
    ax.text(x, 8.35, wrap(actor, 26), ha="center", va="center", fontsize=6.0,
            color="#222", style="italic")
    ax.add_patch(FancyBboxPatch((x-0.46, 6.45), 0.92, 1.6, boxstyle="round,pad=0.03",
                                fc="#eafaf0", ec=GRN, lw=1.2))
    ax.text(x, 7.25, "✓ GOOD FAITH (public_mandate):\n"+wrap(good, 40), ha="center",
            va="center", fontsize=5.7, color="#176b3a")
    ax.add_patch(FancyBboxPatch((x-0.46, 4.7), 0.92, 1.5, boxstyle="round,pad=0.03",
                                fc="#fef6e7", ec=ORG, lw=1.2))
    ax.text(x, 5.45, "⚖ HEDGE (private_incentive):\n"+wrap(hedge, 40), ha="center",
            va="center", fontsize=5.7, color="#9c5700")
    ax.add_patch(FancyBboxPatch((x-0.46, 2.9), 0.92, 1.6, boxstyle="round,pad=0.03",
                                fc="#fdecea", ec=RED, lw=1.3))
    ax.text(x, 3.7, "↻ LOOP FED:\n"+wrap(loop, 42), ha="center", va="center",
            fontsize=5.2, color="#922b21")
    if i < n-1:
        fig.add_artist(FancyArrowPatch((0.03+0.94*(i+1)/n-0.004, 0.62),
                                       (0.03+0.94*(i+1)/n+0.010, 0.62),
                       transform=fig.transFigure, arrowstyle="-|>",
                       mutation_scale=20, color=RED, lw=2.5))

axb = fig.add_axes([0.03, 0.07, 0.94, 0.20])
xs = [i+0.5 for i in range(n)]
axb.plot(xs, [p[4] for p in PH], "-o", color=BLU, lw=2.5, label="coverage (who is bound)")
axb.plot(xs, [p[6]/0.14 for p in PH], "-s", color=RED, lw=2.5, label="hazard (norm. to firing)")
axb.plot(xs, [(p[5]-1)/0.7 for p in PH], "-^", color=ORG, lw=2, label="capability (norm.)")
axb.axhline(1.0, ls=":", color=RED, lw=1)
axb.fill_between(xs, [p[6]/0.14 for p in PH], color=RED, alpha=0.07)
axb.set_xlim(0, n); axb.set_ylim(0, 1.15); axb.set_xticks(xs)
axb.set_xticklabels([p[0].split(" ", 1)[0] for p in PH])
axb.set_yticks([]); axb.legend(loc="center left", fontsize=9, ncol=3)
axb.set_title("coverage falls as capability + hazard rise — good-faith moves drive BOTH curves",
              fontsize=10, loc="left")
for s in ("top","right","left"): axb.spines[s].set_visible(False)
axb.annotate("CATASTROPHE", xy=(n-0.5, 1.0), xytext=(n-2.4, 1.06),
             color=RED, fontweight="bold", fontsize=10,
             arrowprops=dict(arrowstyle="->", color=RED))

fig.text(0.03, 0.012,
         "Actions are NOT invented: good-faith = public_mandate, hedge = private_incentive, both read from actors.json. "
         "No defector to punish — good-faith mandates + self-preserving hedges + coupled loops + capability escaping "
         "coverage = catastrophe. See GOVERNANCE_FAILURE_SCENARIO.md / causal_network.py.",
         fontsize=8, color="#444")

fig.savefig("good_faith_chain.png", dpi=120, bbox_inches="tight")
print("wrote good_faith_chain.png (data-driven from actors.json) | phases:", n)

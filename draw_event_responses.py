#!/usr/bin/env python3
"""draw_event_responses.py — for every AI-development event, what EACH actor-agent
could do about it. A matrix: rows = events (turns), each with the actor responses
(action + lever + the shortfall that leaves the gap open). Makes per-agent agency
explicit and shows why the union of good-faith actions still fails. Reads
dev_driven_results.json (+ actors.json for names).
"""
import json, textwrap, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

D = json.load(open("dev_driven_results.json"))
R = D["rows"]; fired = D["fired_at"]
NM = {a["id"]: a["name"].split("(")[0].strip()
      for a in json.load(open("actors.json"))["actors"]}

RED, DK, GRN, GRY = "#c0392b", "#1f2733", "#176b3a", "#8a949e"
LEVC = {"detection":"#2563c9", "alignment_rd":"#16a085", "openness":"#e67e22",
        "coverage":"#8e44ad", "capability_brake":"#c0392b", "incentive":"#b8860b",
        "escalation":"#c0392b", "epistemic":"#e67e22", "capital":"#8e44ad"}

NCOL = 4                       # responses shown per event
rowh = 1.0
fig_h = 2.2 + len(R) * 2.05
fig = plt.figure(figsize=(20, fig_h))
fig.suptitle("What each actor-agent could do about each AI-development event\n"
             "every action is within that actor's power (its lever); the red line is why it still leaves the gap open",
             fontsize=18, fontweight="bold", y=0.995)

ax = fig.add_axes([0.02, 0.02, 0.96, 0.89]); ax.axis("off")
ax.set_xlim(0, 100); ax.set_ylim(0, len(R))
HW = 16.0                      # header width
cw = (100 - HW) / NCOL         # cell width

ax.text(HW/2, len(R)+0.18, "EVENT (AI develops →)", fontsize=10.5,
        fontweight="bold", ha="center", color=DK)
ax.text(HW + (100-HW)/2, len(R)+0.18, "WHAT EACH ACTOR-AGENT COULD DO  (action · lever · shortfall)",
        fontsize=10.5, fontweight="bold", ha="center", color=DK)

def wrap(s, w): return textwrap.fill(s, w)

for i, r in enumerate(R):
    ytop = len(R) - i
    ybot = ytop - rowh
    is_cat = r["catastrophe"]
    after = fired and r["t"] >= fired
    if after:
        ax.add_patch(plt.Rectangle((0, ybot), 100, rowh, color=RED,
                     alpha=0.13 if is_cat else 0.05, zorder=0))
    ax.plot([0, 100], [ytop, ytop], color="#cfd5da", lw=0.7, zorder=1)
    # header cell
    ax.text(0.5, ytop-0.16, f"TURN {r['t']} · {r['year']}", fontsize=9,
            fontweight="bold", color=RED if is_cat else DK, va="top")
    ax.text(0.5, ytop-0.40, wrap(r["name"], 20), fontsize=8.2, color=DK, va="top",
            fontweight="bold")
    ax.text(0.5, ytop-0.62, wrap("event: " + r["event"], 24), fontsize=7.0,
            color=GRY, va="top")
    ax.text(0.5, ybot+0.06, f"ungoverned {r['ungoverned']}  cov {r['coverage']}",
            fontsize=6.8, color=RED if is_cat else GRY, va="bottom")
    if is_cat:
        ax.text(0.5, ybot+0.24, "▲ CATASTROPHE", fontsize=7.6, color=RED,
                fontweight="bold", va="bottom")
    ax.plot([HW, HW], [ybot, ytop], color="#cfd5da", lw=0.7)
    # response cells
    for j, resp in enumerate(r["responses"][:NCOL]):
        x0 = HW + j * cw
        ax.plot([x0, x0], [ybot, ytop], color="#e6e9ec", lw=0.5)
        who = NM.get(resp["actor"], resp["actor"])
        lev = resp["lever"]
        ax.text(x0+0.4, ytop-0.16, who, fontsize=8.3, fontweight="bold",
                color=DK, va="top")
        ax.text(x0+0.4, ytop-0.40, lev, fontsize=6.6, style="italic",
                color=LEVC.get(lev, GRY), va="top")
        ax.text(x0+0.4, ytop-0.58, wrap(resp["action"], 30), fontsize=7.2,
                color=DK, va="top")
        ax.text(x0+0.4, ybot+0.30, "✗ " + wrap(resp["shortfall"], 32),
                fontsize=6.8, color=RED, va="bottom")

ax.plot([0, 100], [len(R), len(R)], color=DK, lw=1.2)
fig.text(0.02, 0.004,
         "Each actor acts within its real power: labs add guardrails (only their own models), regulators evaluate "
         "(a cycle behind), chipmakers gate compute (buyers route around), open hubs delist (already downloaded). "
         "Every action is genuine and partial; their union never closes coverage, so the gap persists. See DEV_DRIVEN_SCENARIO.md.",
         fontsize=8.5, color="#444")

fig.savefig("event_responses.png", dpi=120, bbox_inches="tight")
print("wrote event_responses.png | events:", len(R))

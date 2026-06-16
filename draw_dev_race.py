#!/usr/bin/env python3
"""draw_dev_race.py — the development-vs-governance race. A clear hero chart:
AI capability races up fast, governance reach lags behind, and the shaded
'ungoverned capability' gap widens every turn until hazard fires. Below it, a
compact table: each turn's AI milestone -> event created -> governance attempt
-> why it fails. Reads dev_driven_results.json (+ actors.json for names).
"""
import json, textwrap, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

D = json.load(open("dev_driven_results.json"))
R = D["rows"]; fired = D["fired_at"]
A = {a["id"]: a for a in json.load(open("actors.json"))["actors"]}
def anames(ids): return " / ".join(A[i]["name"].split("(")[0].strip() if i in A else i for i in ids)

RED, BLU, ORG, GRY, DK = "#c0392b", "#2563c9", "#e67e22", "#8a949e", "#1f2733"
T = [r["t"] for r in R]
cap = [r["capability"] for r in R]
gov = [r["governance"] for r in R]

fig = plt.figure(figsize=(17, 16))
fig.suptitle("Why governance fails while AI develops fast: a two-speed race",
             fontsize=20, fontweight="bold", y=0.99)

# ---------- HERO CHART ----------
ax = fig.add_axes([0.07, 0.66, 0.88, 0.28])
ax.fill_between(T, gov, cap, color=RED, alpha=0.13, zorder=1,
                label="UNGOVERNED capability (the gap)")
ax.plot(T, cap, "-o", color=RED, lw=3.5, ms=9, zorder=3,
        label="AI capability (develops FAST, leads)")
ax.plot(T, gov, "-s", color=BLU, lw=3.5, ms=8, zorder=3,
        label="Governance reach (SLOW, reacts to last turn)")
# milestone labels on the capability curve
for r in R:
    ax.annotate(f"M{r['t']}: {r['name']}", (r["t"], r["capability"]),
                textcoords="offset points", xytext=(-4, 12), fontsize=8.2,
                color=DK, rotation=18, ha="left")
# catastrophe marker
if fired:
    fr = next(r for r in R if r["t"] == fired)
    ax.axvline(fired, color=RED, ls=":", lw=1.5, zorder=2)
    ax.scatter([fired], [fr["capability"]], s=420, marker="*", color=RED, zorder=5,
               edgecolor="white", linewidth=1.2)
    ax.annotate("CATASTROPHE\nhazard crosses threshold", (fired, fr["capability"]),
                textcoords="offset points", xytext=(14, -6), color=RED,
                fontweight="bold", fontsize=11)
ax.set_xlabel("turn  (AI development advances first each turn)", fontsize=12)
ax.set_ylabel("capability  /  governance reach", fontsize=12)
ax.set_xticks(T); ax.set_xticklabels([f"{r['t']}\n{r['year']}" for r in R])
ax.legend(loc="upper left", fontsize=11, framealpha=0.95)
ax.grid(alpha=0.25)
for s in ("top", "right"): ax.spines[s].set_visible(False)
ax.text(T[0], cap[-1]*0.96,
        "the gap = capability no rule can bind.\nit widens every turn: development is fast,\n"
        "governance is lagged and leaky.",
        fontsize=9.5, color=RED, va="top")

# ---------- TABLE (one tall row per turn) ----------
PITCH = 1.0
axt = fig.add_axes([0.03, 0.03, 0.94, 0.57]); axt.axis("off")
ntop = len(R) * PITCH + 1.0
axt.set_xlim(0, 100); axt.set_ylim(0, ntop)
cols = [("turn", 0, 9), ("AI develops (the driver)", 9, 26),
        ("event it creates", 35, 24), ("governance tries (actor)", 59, 21),
        ("why it fails", 80, 20)]
for name, x, w in cols:
    axt.text(x+0.3, ntop-0.4, name.upper(), fontsize=10, fontweight="bold", color=DK)
axt.plot([0, 100], [ntop-0.55, ntop-0.55], color=DK, lw=1.2)

def cell(x, y, w, text, fs=8.0, color=DK, bold=False):
    axt.text(x+0.3, y, textwrap.fill(text, int(w*1.15)), fontsize=fs, color=color,
             va="top", fontweight="bold" if bold else "normal")

for i, r in enumerate(R):
    ytop = ntop - 1.0 - i * PITCH      # top of this row band
    y = ytop - 0.06
    if fired and r["t"] >= fired:
        axt.add_patch(plt.Rectangle((0, ytop-PITCH+0.08), 100, PITCH,
                      color=RED, alpha=0.16 if r["catastrophe"] else 0.07, zorder=0))
    axt.plot([0, 100], [ytop+0.10, ytop+0.10], color="#dfe3e7", lw=0.6, zorder=0)
    cell(0, y, 9, f"M{r['t']}  {r['year']}\ncap {r['capability']}\ngov {r['governance']}",
         fs=7.6, bold=True, color=RED if r["catastrophe"] else DK)
    cell(9, y, 26, r["name"] + " — " + r["dev"])
    cell(35, y, 24, r["event"])
    cell(59, y, 21, anames(r["gov_actors"]) + ": " + r["gov_attempt"], color="#176b3a")
    cell(80, y, 20, r["fails"], color=RED)
    if r["catastrophe"]:
        axt.text(50, ytop-PITCH+0.20, "▲ HAZARD CROSSES THRESHOLD — CATASTROPHE",
                 fontsize=9, color=RED, fontweight="bold", ha="center")

fig.text(0.04, 0.005,
         "Mechanism: AI development is fast and creates a NEW event each turn; governance is slow (it reacts to the "
         "model that already shipped) and leaky (coverage erodes as development democratizes capability). No actor "
         "refuses to act — every fix simply targets the previous milestone. See DEV_DRIVEN_SCENARIO.md.",
         fontsize=8.5, color="#444")

fig.savefig("dev_governance_race.png", dpi=125, bbox_inches="tight")
print("wrote dev_governance_race.png")

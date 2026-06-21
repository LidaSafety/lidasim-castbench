#!/usr/bin/env python3
"""draw_categories.py — category-specific rewards. (A) each category's learned race
level (the regulator restrains, everyone else pushes); (B) catastrophe vs coverage
for the heterogeneous mix, against the homogeneous-developer baseline. Reads
category_rewards_results.json.
"""
import json, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

D = json.load(open("category_rewards_results.json"))
pc = D["heterogeneous"]["per_category_race"]
het = D["heterogeneous"]["catastrophe"]; homo = D["homogeneous_developers"]["catastrophe"]
sweep = D["coverage_sweep"]
RED, ORG, GRN, BLU = "#c0392b", "#e67e22", "#27ae60", "#2563c9"
plt.rcParams.update({"font.size": 13, "font.family": "DejaVu Sans"})

fig, (axA, axB) = plt.subplots(1, 2, figsize=(13, 4.6))

# (A) per-category race level
order = sorted(pc, key=lambda c: pc[c])
labels = [c for c in order]; vals = [pc[c] for c in order]
cols = [GRN if c == "regulator" else (ORG if pc[c] < 0.65 else RED) for c in order]
axA.barh(range(len(order)), vals, color=cols)
axA.set_yticks(range(len(order))); axA.set_yticklabels(labels, fontsize=12)
for i, v in enumerate(vals):
    axA.text(v + 0.01, i, f"{v:.2f}", va="center", fontsize=11, fontweight="bold")
axA.set_xlim(0, 0.9); axA.set_xlabel("learned race level")
axA.set_title("(A) Each category, its own reward:\nonly the regulator restrains", fontsize=12, loc="left")
for s in ("top", "right"): axA.spines[s].set_visible(False)

# (B) catastrophe vs coverage: heterogeneous vs homogeneous baseline
x = [s["coverage"] for s in sweep]; y = [s["catastrophe"] for s in sweep]
axB.plot(x, y, "-o", color=RED, lw=2.6, ms=8, label="heterogeneous mix")
axB.axhline(homo, ls="--", color=BLU, lw=2, label=f"homogeneous developers ({homo:.2f})")
axB.set_xlabel("coverage"); axB.set_ylabel("catastrophe rate")
axB.set_ylim(0.5, 1.0)
axB.set_title("(B) Heterogeneous objectives are worse;\nregulator restraint stays futile", fontsize=12, loc="left")
axB.legend(fontsize=11, loc="lower left"); axB.grid(alpha=0.3)
axB.annotate("open-source erodes coverage,\nso restraint never binds the field",
             xy=(1.0, y[-1]), xytext=(0.42, 0.62), fontsize=9, color=RED,
             arrowprops=dict(arrowstyle="->", color=RED))

fig.tight_layout()
fig.savefig("category_rewards.png", dpi=160, bbox_inches="tight")
print("wrote category_rewards.png")

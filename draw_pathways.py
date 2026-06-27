#!/usr/bin/env python3
"""draw_pathways.py -- Figure 1: the pathway contribution (knockout/Shapley
decomposition of the ~95% domestic-stack failure). One clean panel; reads
knockout_results.json.
"""
import json, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

K = json.load(open("knockout_results.json"))
sh = K["shapley_share_of_reducible"]; base = K["baseline"]
plt.rcParams.update({"font.size": 13, "font.family": "DejaVu Sans"})

rows = [("Foreign free-riding\n(coverage)", sh["coverage"] * 100, "#c0392b"),
        ("Enforcement gap\n(detection)", sh["detection"] * 100, "#e67e22"),
        ("Capability leakage", sh["leakage"] * 100, "#f1c40f"),
        ("Domestic\nnon-compliance", 0.3, "#bdc3c7")]

fig, ax = plt.subplots(figsize=(7.6, 3.6))
ys = range(len(rows))
ax.barh(list(ys), [r[1] for r in rows], color=[r[2] for r in rows], zorder=3)
for i, (lab, v, _) in enumerate(rows):
    ax.text(v + 1.2, i, ("$\\approx$0\\%" if v < 1 else f"{v:.0f}%"),
            va="center", fontsize=12, fontweight="bold")
ax.set_yticks(list(ys)); ax.set_yticklabels([r[0] for r in rows], fontsize=11)
ax.invert_yaxis()
ax.set_xlim(0, 80); ax.set_xlabel("share of the reducible catastrophe (%)")
ax.set_title(f"Pathway contribution to the {base*100:.0f}% domestic-stack failure\n"
             f"(governance-link knockouts; Shapley shares sum to 100%)",
             fontsize=12, loc="left")
for s in ("top", "right"): ax.spines[s].set_visible(False)
ax.grid(axis="x", alpha=0.3, zorder=0)
fig.tight_layout()
fig.savefig("fig_pathways.png", dpi=160, bbox_inches="tight")
print("wrote fig_pathways.png")

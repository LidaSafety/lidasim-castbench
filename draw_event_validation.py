#!/usr/bin/env python3
"""draw_event_validation.py — external validity: do real news events agree with the
direction the model assigns each category? Bars = acceleration vs restraint event
counts per category from the AI-relevant slice of events.db. Reads
event_validation_results.json.
"""
import json, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

D = json.load(open("event_validation_results.json"))["per_category"]
order = ["supplier", "developer", "opensource", "government", "investor", "regulator"]
RED, GRN, GRY = "#c0392b", "#27ae60", "#9aa0a6"
plt.rcParams.update({"font.size": 13, "font.family": "DejaVu Sans"})

fig, ax = plt.subplots(figsize=(8.2, 4.4))
y = np.arange(len(order)); h = 0.38
for i, cat in enumerate(order):
    d = D[cat]
    a = d.get("accel", 0); r = d.get("restrain", 0)
    ax.barh(i + h/2, a, height=h, color=RED, zorder=3)
    ax.barh(i - h/2, r, height=h, color=GRN, zorder=3)
    if d["events"] == 0:
        ax.text(1, i, "  no events in record (restraint absent from the stream)",
                va="center", fontsize=10, color=GRY, style="italic")
    else:
        rr = d.get("accel_restrain_ratio")
        ax.text(max(a, r) + 1, i, f"{rr:.1f}:1" if r else f"{a}:0",
                va="center", fontsize=11, fontweight="bold", color=RED)
ax.set_yticks(y); ax.set_yticklabels(order, fontsize=12)
ax.set_xlabel("real news events (AI-relevant slice of events.db, 2006--2026)")
ax.set_title("Real events confirm the modeled direction:\nracing categories are accel-dominant; restraint is nearly absent",
             fontsize=12, loc="left")
ax.barh([], [], color=RED, label="acceleration signal")
ax.barh([], [], color=GRN, label="restraint signal")
ax.legend(fontsize=11, loc="lower right")
for s in ("top", "right"): ax.spines[s].set_visible(False)
ax.grid(axis="x", alpha=0.3, zorder=0)
fig.tight_layout()
fig.savefig("event_validation.png", dpi=160, bbox_inches="tight")
print("wrote event_validation.png")

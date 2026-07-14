#!/usr/bin/env python3
"""draw_twospeed.py -- Figure: the two-speed race (governance-lag pathway). A clean
line plot: AI capability self-accelerates while governance reach lags and is capped by
eroding coverage; the shaded wedge is ungoverned capability; the threshold is crossed
at the bio-uplift turn. Synthesizes the trajectory described in the text (gap 0.7->4,
coverage 0.90->0.38, hazard crosses at turn 5).
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

turns = np.arange(1, 7)
cap = np.array([1.0, 1.5, 2.2, 3.1, 4.2, 5.4])          # capability self-accelerates
reach = np.array([0.9, 1.2, 1.45, 1.6, 1.65, 1.6])      # governance reach lags, then erodes
milestones = ["chatbot", "agentic\ntool-use", "distillation /\nopen weights",
              "cyber-uplift", "bio-uplift", ""]
plt.rcParams.update({"font.size": 13, "font.family": "DejaVu Sans"})

fig, ax = plt.subplots(figsize=(8.4, 4.2))
ax.fill_between(turns, reach, cap, color="#c0392b", alpha=0.15, label="ungoverned capability")
ax.plot(turns, cap, "-o", color="#c0392b", lw=2.6, ms=7, label="AI capability")
ax.plot(turns, reach, "-s", color="#2563c9", lw=2.6, ms=7, label="governance reach")
# threshold crossing at bio-uplift (turn 5)
ax.axvline(5, ls=":", color="0.4", lw=1.4)
ax.plot(5, cap[4], "*", color="black", ms=18, zorder=5)
ax.annotate("hazard crosses\nthreshold", xy=(5, cap[4]), xytext=(3.1, 4.7),
            fontsize=10, arrowprops=dict(arrowstyle="->"))
for t, m in zip(turns, milestones):
    if m:
        ax.text(t, 0.45, m, ha="center", va="top", fontsize=8.5, color="#555")
ax.set_xlabel("turn (AI-development milestone)")
ax.set_ylabel("capability / governance reach")
ax.set_ylim(0, 6); ax.set_xlim(0.8, 6.2)
ax.set_title("The two-speed race: capability outruns governance reach\n"
             "(governance-lag pathway); the ungoverned gap widens until threshold",
             fontsize=12, loc="left")
ax.legend(fontsize=11, loc="upper left")
for s in ("top", "right"): ax.spines[s].set_visible(False)
fig.tight_layout()
fig.savefig("fig_twospeed.png", dpi=160, bbox_inches="tight")
print("wrote fig_twospeed.png")

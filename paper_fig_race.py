#!/usr/bin/env python3
"""paper_fig_race.py — a PRINT-legible version of the two-speed race for the paper
body: the chart only (capability vs governance, the widening ungoverned gap,
milestones, catastrophe), with LARGE fonts. The per-turn detail table lives in the
text and the full dashboard (with the table) stays in the appendix.
"""
import json, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

D = json.load(open("dev_driven_results.json"))
R = D["rows"]; fired = D["fired_at"]
RED, BLU = "#c0392b", "#2563c9"
plt.rcParams.update({"font.size": 15, "font.family": "DejaVu Sans"})

T = [r["t"] for r in R]; cap = [r["capability"] for r in R]; gov = [r["governance"] for r in R]
fig, ax = plt.subplots(figsize=(13, 5.2))
ax.fill_between(T, gov, cap, color=RED, alpha=0.13, label="ungoverned capability (the gap)")
ax.plot(T, cap, "-o", color=RED, lw=3.5, ms=9, label="AI capability (fast, leads)")
ax.plot(T, gov, "-s", color=BLU, lw=3.5, ms=8, label="governance reach (slow, lags)")
for r in R:
    ax.annotate(f"M{r['t']} {r['name']}", (r["t"], r["capability"]),
                textcoords="offset points", xytext=(-3, 13), fontsize=10.5,
                rotation=20, ha="left", color="#1f2733")
if fired:
    fr = next(r for r in R if r["t"] == fired)
    ax.axvline(fired, color=RED, ls=":", lw=1.6)
    ax.scatter([fired], [fr["capability"]], s=520, marker="*", color=RED,
               edgecolor="white", linewidth=1.4, zorder=6)
    ax.annotate("catastrophe\n(hazard crosses threshold)", (fired, fr["capability"]),
                textcoords="offset points", xytext=(16, -10), color=RED,
                fontweight="bold", fontsize=13)
ax.set_xlabel("turn (AI development advances first each turn)", fontsize=14)
ax.set_ylabel("capability / governance reach", fontsize=14)
ax.set_xticks(T); ax.set_xticklabels([f"{r['t']}\n{r['year']}" for r in R], fontsize=12)
ax.legend(fontsize=13, loc="upper left"); ax.grid(alpha=0.25)
for s in ("top","right"): ax.spines[s].set_visible(False)
fig.tight_layout()
fig.savefig("fig_race.png", dpi=200, bbox_inches="tight")
print("wrote fig_race.png")

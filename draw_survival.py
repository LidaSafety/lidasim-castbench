#!/usr/bin/env python3
"""draw_survival.py -- the actor's policy as a balance between benefit + competitive
survival (race) and self-destruction from the catastrophe (restrain). Reads
actor_survival_results.json.
(A) race level vs threat-to-self: only actors whose own survival is tied to the
    catastrophe flip to restraint; the profit-from-the-race actors never do.
(B) flip threshold T* with vs without the competitive-survival (treadmill) term:
    that term pushes the bar for restraint up, often past reach (T=1).
"""
import json, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

D = json.load(open("actor_survival_results.json"))
T = np.array(D["threat_axis"]); C = D["categories"]
order = ["regulator", "government", "opensource", "developer", "supplier", "investor"]
COL = {"regulator": "#27ae60", "government": "#2563c9", "opensource": "#16a085",
       "developer": "#c0392b", "supplier": "#e67e22", "investor": "#8e44ad"}
plt.rcParams.update({"font.size": 12, "font.family": "DejaVu Sans"})

fig, (axA, axB) = plt.subplots(1, 2, figsize=(13, 4.7))

# (A) race level vs threat-to-self
for c in order:
    y = np.array(C[c]["race_curve"])
    axA.plot(T, y, "-", color=COL[c], lw=2.4, label=c)
    ts = C[c]["Tstar_with_treadmill"]
    if ts <= 1.0:
        axA.plot(ts, 0.5, "o", color=COL[c], ms=8, mec="white")
axA.axhline(0.5, ls=":", color="gray", lw=1)
axA.set_xlabel("threat to the actor's OWN survival  $T$")
axA.set_ylabel("race level (1 = race, 0 = restrain)")
axA.set_ylim(-0.02, 1.05); axA.set_xlim(0, 1)
axA.set_title("(A) Restraint only when self-destruction bites:\nprofit-from-the-race actors never flip",
              fontsize=11, loc="left")
axA.legend(fontsize=9, ncol=2, loc="center left")
axA.annotate("developer/supplier/investor:\nrace even at maximal self-threat",
             xy=(0.98, 0.9), xytext=(0.30, 0.80), fontsize=8.5, color="#c0392b",
             arrowprops=dict(arrowstyle="->", color="#c0392b"))
for s in ("top", "right"): axA.spines[s].set_visible(False)

# (B) flip threshold with vs without competitive-survival term
x = np.arange(len(order)); w = 0.38
tw = [C[c]["Tstar_with_treadmill"] for c in order]
tn = [C[c]["Tstar_no_treadmill"] for c in order]
axB.bar(x - w/2, tn, w, label="no competitive-survival term", color="#bdc3c7")
axB.bar(x + w/2, tw, w, label="with it (financing treadmill)", color="#34495e")
axB.axhline(1.0, ls="--", color="#c0392b", lw=1.8)
axB.text(len(order)-0.5, 1.02, "T=1: max reachable threat", color="#c0392b",
         fontsize=8.5, ha="right")
axB.set_xticks(x); axB.set_xticklabels(order, rotation=20, ha="right", fontsize=9)
axB.set_ylabel("flip-to-restraint threshold  $T^\\star$")
axB.set_ylim(0, 1.4)
axB.set_title("(B) Competitive survival raises the bar for restraint,\noften past reach",
              fontsize=11, loc="left")
axB.legend(fontsize=9, loc="upper left")
for s in ("top", "right"): axB.spines[s].set_visible(False)

fig.tight_layout()
fig.savefig("actor_survival.png", dpi=160, bbox_inches="tight")
print("wrote actor_survival.png")

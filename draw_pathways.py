#!/usr/bin/env python3
"""draw_pathways.py -- Figure 1, pathway-first: (A) the measured causal decomposition
of the ~95% domestic-stack failure (knockout/Shapley shares of the reducible
catastrophe), and (B) which failure pathway feeds which catastrophe endpoint. Reads
knockout_results.json.
"""
import json, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

K = json.load(open("knockout_results.json"))
red = K["reducible"]
sh = K["shapley_share_of_reducible"]   # coverage, leakage, detection
base = K["baseline"]
plt.rcParams.update({"font.size": 12, "font.family": "DejaVu Sans"})

fig, (axA, axB) = plt.subplots(1, 2, figsize=(13, 4.3), gridspec_kw={"width_ratios": [1, 1.25]})

# ---- (A) causal decomposition: stacked bar of reducible catastrophe ----
order = [("coverage", "Coverage\n(free-riding)", "#c0392b"),
         ("detection", "Enforcement\ngap", "#e67e22"),
         ("leakage", "Leakage", "#f1c40f")]
left = 0.0
for key, lab, col in order:
    w = sh[key] * 100
    axA.barh(0, w, left=left, color=col, edgecolor="white")
    if w > 4:
        axA.text(left + w / 2, 0, f"{lab}\n{w:.0f}%", ha="center", va="center",
                 fontsize=10, color="white", fontweight="bold")
    left += w
axA.set_xlim(0, 100); axA.set_ylim(-0.6, 0.6)
axA.set_yticks([])
axA.set_xlabel("share of the reducible catastrophe (%)")
axA.set_title(f"(A) Causal decomposition of the {base*100:.0f}% failure\n"
              f"(knockout / Shapley; domestic non-compliance $\\approx$0)",
              fontsize=11, loc="left")
for s in ("top", "right", "left"): axA.spines[s].set_visible(False)

# ---- (B) pathway -> endpoint incidence ----
paths = ["Foreign free-riding", "Enforcement gap", "Capability leakage",
         "Governance lag", "Open proliferation", "Rivalry loop"]
ends = ["Loss of\ncontrol", "Misuse", "Geopolitical\nescalation",
        "Governance\ncollapse", "Socioecon.\ndestabil."]
feed = {
 ("Foreign free-riding", "Misuse"), ("Foreign free-riding", "Geopolitical\nescalation"),
 ("Enforcement gap", "Governance\ncollapse"),
 ("Capability leakage", "Loss of\ncontrol"), ("Capability leakage", "Misuse"),
 ("Capability leakage", "Governance\ncollapse"),
 ("Governance lag", "Loss of\ncontrol"), ("Governance lag", "Socioecon.\ndestabil."),
 ("Open proliferation", "Misuse"), ("Open proliferation", "Governance\ncollapse"),
 ("Rivalry loop", "Loss of\ncontrol"), ("Rivalry loop", "Geopolitical\nescalation"),
 ("Rivalry loop", "Socioecon.\ndestabil."),
}
M = np.array([[1.0 if (p, e) in feed else 0.0 for e in ends] for p in paths])
axB.imshow(M, cmap="Reds", vmin=0, vmax=1.4, aspect="auto")
axB.set_xticks(range(len(ends))); axB.set_xticklabels(ends, fontsize=9)
axB.set_yticks(range(len(paths))); axB.set_yticklabels(paths, fontsize=9)
for i in range(len(paths)):
    for j in range(len(ends)):
        if M[i, j]:
            axB.text(j, i, "●", ha="center", va="center", color="#c0392b", fontsize=12)
axB.set_title("(B) Which pathway feeds which catastrophe endpoint", fontsize=11, loc="left")
axB.set_xticks(np.arange(-.5, len(ends), 1), minor=True)
axB.set_yticks(np.arange(-.5, len(paths), 1), minor=True)
axB.grid(which="minor", color="0.85", linewidth=0.6)
axB.tick_params(which="minor", length=0)

fig.tight_layout()
fig.savefig("fig_pathways.png", dpi=160, bbox_inches="tight")
print("wrote fig_pathways.png")

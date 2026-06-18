#!/usr/bin/env python3
"""paper_fig_systemic.py — a PRINT-legible 2-panel systemic figure for the paper
body: (A) the failure funnel, (B) open weights pierce the falsifiability boundary.
Large fonts, few elements, sized so it stays readable at \\textwidth in two
columns. The detailed 4-panel dashboard (tornado, channels) stays in the appendix.
"""
import json, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

C = json.load(open("gov_sim_results.json"))["conditions"]
SW = json.load(open("gov_sim_results.json"))["headline_factor_sweeps"]["open_weights"]

RED, ORG, AMB, GRN, BLU = "#c0392b", "#e67e22", "#f1c40f", "#27ae60", "#2563c9"
plt.rcParams.update({"font.size": 15, "font.family": "DejaVu Sans"})

fig, (axA, axB) = plt.subplots(1, 2, figsize=(13, 4.6))

# (A) failure funnel
singles = min(C[k]["catastrophe_rate"] for k in C if k.startswith(
    ("voluntary","compute","kyc","export","mandatory","strict","whistle","hardware","intl_")))
stages = [("No governance", C["no_governance"]["catastrophe_rate"], RED),
          ("Best single\ninstrument", singles, RED),
          ("US/EU domestic\nstack", C["BUNDLE_us_eu_domestic_stack"]["catastrophe_rate"], ORG),
          ("Intl. verified\nbundle", C["BUNDLE_international_verified"]["catastrophe_rate"], AMB),
          ("Global binding\n(boundary)", C["global_binding"]["catastrophe_rate"], GRN)]
ys = range(len(stages))[::-1]
for y, (lab, rate, col) in zip(ys, stages):
    axA.barh(y, rate*100, color=col, height=0.62, zorder=3)
    axA.text(rate*100+2, y, f"{rate*100:.0f}%", va="center", fontweight="bold", fontsize=15)
    axA.text(-3, y, lab, va="center", ha="right", fontsize=12.5)
axA.set_xlim(0, 116); axA.set_ylim(-0.6, len(stages)-0.4)
axA.set_yticks([]); axA.set_xlabel("catastrophe rate (%)", fontsize=14)
axA.set_title("(A) Only near-perfect global\ncoverage reaches zero", fontsize=15, loc="left")
for s in ("top","right","left"): axA.spines[s].set_visible(False)

# (B) openness pierces the boundary
x = [r["open_weights"] for r in SW]
for key, lab, col, mk in [("BUNDLE_us_eu_domestic_stack","US/EU domestic",ORG,"o"),
                          ("BUNDLE_international_verified","Intl. verified",AMB,"s"),
                          ("global_binding","Global binding",GRN,"^")]:
    axB.plot(x, [r[key]*100 for r in SW], marker=mk, color=col, lw=3, ms=8, label=lab)
axB.set_xlabel("open-weight proliferation", fontsize=14)
axB.set_ylabel("catastrophe rate (%)", fontsize=14)
axB.set_title("(B) Open weights pierce the\n0% boundary", fontsize=15, loc="left")
axB.legend(fontsize=12, loc="lower right"); axB.grid(alpha=0.3)
axB.annotate("0% → 94%", xy=(0.6, 93), xytext=(0.12, 60), fontsize=13,
             color=GRN, fontweight="bold",
             arrowprops=dict(arrowstyle="->", color=GRN, lw=1.5))

fig.tight_layout()
fig.savefig("fig_systemic.png", dpi=200, bbox_inches="tight")
print("wrote fig_systemic.png")

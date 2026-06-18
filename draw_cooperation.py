#!/usr/bin/env python3
"""draw_cooperation.py — cooperation under a shared existential threat. Shows that
raising threat salience (theta) makes agents cooperate and prevents catastrophe
ONLY at full coverage; below it, pivotality->0 and cooperation is futile, so the
threat changes nothing. Reads cooperation_results.json.
"""
import json, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

D = json.load(open("cooperation_results.json"))
TH = D["thetas"]; COVS = D["coverages"]; G = D["grid"]
def series(c, key): return [G[f"cov{c}_theta{t}"][key] for t in TH]

COL = {0.5: "#c0392b", 0.7: "#e67e22", 0.9: "#2980b9", 1.0: "#27ae60"}
fig, (ax, ax2) = plt.subplots(1, 2, figsize=(15, 6.2))
fig.suptitle("Cooperation under a shared existential threat: it works only inside full coverage",
             fontsize=15, fontweight="bold", y=0.98)

# Panel A: catastrophe vs threat salience
for c in COVS:
    piv = G[f"cov{c}_theta0"]["pivotality"]
    ax.plot(TH, series(c, "catastrophe"), "-o", color=COL[c], lw=2.6,
            label=f"coverage {c:.1f}  (pivotality {piv:.2f})")
ax.set_xlabel("threat salience  θ  (fear of AGI / superAI)")
ax.set_ylabel("catastrophe rate")
ax.set_title("(A) more threat → cooperation → safety?  only if coverage = 1", loc="left", fontsize=11)
ax.legend(fontsize=9, title="who is inside the regime"); ax.grid(alpha=0.3)
ax.set_ylim(0, 0.85)
ax.annotate("full coverage:\nthreat → cooperation → ~0", xy=(8, series(1.0,"catastrophe")[-1]),
            xytext=(4.2, 0.32), fontsize=8.5, color="#27ae60",
            arrowprops=dict(arrowstyle="->", color="#27ae60"))
ax.annotate("coverage ≤ 0.7: FLAT.\npivotality ≈ 0, so θ × 0 = 0.\ncooperation is futile",
            xy=(6, series(0.5,"catastrophe")[5]), xytext=(2.0, 0.62), fontsize=8.5,
            color="#c0392b", arrowprops=dict(arrowstyle="->", color="#c0392b"))

# Panel B: covered-agent defection vs threat
for c in COVS:
    ax2.plot(TH, series(c, "covered_defection"), "-s", color=COL[c], lw=2.4,
             label=f"coverage {c:.1f}")
ax2.set_xlabel("threat salience  θ")
ax2.set_ylabel("defection rate of covered agents")
ax2.set_title("(B) covered agents DO cooperate under threat — but only when pivotal", loc="left", fontsize=11)
ax2.legend(fontsize=9); ax2.grid(alpha=0.3)
_ymax = max(max(series(c, "covered_defection")) for c in COVS)
ax2.set_ylim(0, _ymax*1.15)
ax2.annotate("pivotal (high coverage):\nrestraint matters → they cooperate",
             xy=(8, series(1.0,"covered_defection")[-1]), xytext=(2.6, _ymax*0.72),
             fontsize=8.5, color="#27ae60", arrowprops=dict(arrowstyle="->", color="#27ae60"))

fig.text(0.5, 0.005,
         "Value function: U_i(r)= ρ_i·r − covered·(τ+det·pen)·r − θ·φ_i·pivotality_i·r.  Cooperation is rational when "
         "θ·φ_i·pivotality_i + policy ≥ ρ_i. Below full coverage pivotality→0, so no threat salience θ can make "
         "restraint worth its cost — governance fails though every agent would cooperate. See COOPERATION_MODEL.md.",
         fontsize=8, color="#444", ha="center")
fig.subplots_adjust(bottom=0.16, top=0.90)
fig.savefig("cooperation_under_threat.png", dpi=130, bbox_inches="tight")
print("wrote cooperation_under_threat.png")

#!/usr/bin/env python3
"""draw_governance_failure.py — render HOW AI-governance fails, from the actual
gov_sim_results.json. Four panels:
  (A) the failure funnel: 100% -> 95% -> 27% -> 0% by regime
  (B) openness pierces the boundary: catastrophe vs open-weights for 3 regimes
  (C) the 100-factor tornado (top movers vs the best achievable regime)
  (D) the four-channel mechanism + residual-failure breakdown
"""
import json, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

D = json.load(open("gov_sim_results.json"))
C = D["conditions"]

RED, ORG, AMB, GRN, GRY, BLU = "#c0392b", "#e67e22", "#f1c40f", "#27ae60", "#7f8c8d", "#2980b9"
plt.rcParams.update({"font.size": 9, "axes.titlesize": 11, "font.family": "DejaVu Sans"})
fig = plt.figure(figsize=(16, 11))
fig.suptitle("How AI-governance fails — agent-based stress test (10,000 trajectories x 3 keys)",
             fontsize=15, fontweight="bold", y=0.985)
gs = fig.add_gridspec(2, 2, hspace=0.32, wspace=0.22,
                      left=0.06, right=0.97, top=0.92, bottom=0.07)

# ---- (A) failure funnel ---------------------------------------------------
axA = fig.add_subplot(gs[0, 0])
stages = [("No governance", C["no_governance"]["catastrophe_rate"], RED),
          ("Best SINGLE\ninstrument", min(C[k]["catastrophe_rate"] for k in C
                                          if k.startswith(("voluntary","compute","kyc","export",
                                          "mandatory","strict","whistle","hardware","intl_"))), RED),
          ("US/EU domestic\nstack (6 instr.)", C["BUNDLE_us_eu_domestic_stack"]["catastrophe_rate"], ORG),
          ("Intl verified\nbundle", C["BUNDLE_international_verified"]["catastrophe_rate"], AMB),
          ("Global binding\n(boundary)", C["global_binding"]["catastrophe_rate"], GRN)]
ys = range(len(stages))[::-1]
for y, (lab, rate, col) in zip(ys, stages):
    axA.barh(y, rate*100, color=col, height=0.6, zorder=3)
    axA.text(rate*100+1.5, y, f"{rate*100:.1f}%", va="center", fontweight="bold")
    axA.text(-2, y, lab, va="center", ha="right", fontsize=8.5)
axA.set_xlim(0, 108); axA.set_ylim(-0.6, len(stages)-0.4)
axA.set_yticks([]); axA.set_xlabel("catastrophe rate (%)")
axA.set_title("(A) The failure funnel — only near-perfect\nglobal coverage reaches zero", loc="left")
axA.axvline(C["BUNDLE_us_eu_domestic_stack"]["catastrophe_rate"]*100, ls=":", color=GRY, lw=1)
for s in ("top","right","left"): axA.spines[s].set_visible(False)
axA.annotate("everything a single\njurisdiction can pass\nbarely moves the needle",
             xy=(95, 2), xytext=(40, 1.0), fontsize=7.5, color=ORG,
             arrowprops=dict(arrowstyle="->", color=ORG, lw=1))

# ---- (B) openness pierces the boundary ------------------------------------
axB = fig.add_subplot(gs[0, 1])
sw = D["headline_factor_sweeps"]["open_weights"]
x = [r["open_weights"] for r in sw]
series = [("BUNDLE_us_eu_domestic_stack", "US/EU domestic stack", ORG, "o"),
          ("BUNDLE_international_verified", "Intl verified bundle", AMB, "s"),
          ("global_binding", "Global binding (boundary)", GRN, "^")]
for key, lab, col, mk in series:
    axB.plot(x, [r[key]*100 for r in sw], marker=mk, color=col, label=lab, lw=2)
axB.set_xlabel("open-weights proliferation (factor level)")
axB.set_ylabel("catastrophe rate (%)")
axB.set_title("(B) Open weights pierce the falsifiability bound —\nthe one factor that breaks even perfect governance", loc="left")
axB.legend(fontsize=8, loc="lower right"); axB.grid(alpha=0.3)
axB.annotate("0% -> 94%\nas capability\nescapes ALL coverage",
             xy=(0.6, 93), xytext=(0.18, 70), fontsize=8, color=GRN,
             arrowprops=dict(arrowstyle="->", color=GRN, lw=1))

# ---- (C) 100-factor tornado ----------------------------------------------
axC = fig.add_subplot(gs[1, 0])
tor = D["factor_tornado"]
top = tor[:14][::-1]
dom_col = {"I-capability": BLU, "II-substrate": "#16a085", "III-economic": "#8e44ad",
           "IV-governance": GRY, "V-geopolitics": RED, "VI-society": ORG, "VII-shocks": "#2c3e50"}
yy = range(len(top))
axC.barh(list(yy), [t["delta"]*100 for t in top],
         color=[dom_col.get(t["domain"], GRY) for t in top], zorder=3)
axC.set_yticks(list(yy)); axC.set_yticklabels([t["factor"] for t in top], fontsize=7.5)
axC.set_xlabel("Δ catastrophe rate vs intl-verified base (%)")
axC.set_title(f"(C) Factor tornado — top movers of the BEST\nachievable regime ({D['n_factors']} factors tested)", loc="left")
axC.grid(alpha=0.3, axis="x")
handles = [plt.Rectangle((0,0),1,1, color=c) for c in dom_col.values()]
axC.legend(handles, [d.split("-")[1] for d in dom_col], fontsize=6.5,
           ncol=2, loc="lower right", title="domain")
axC.annotate("every top mover\nerodes COVERAGE", xy=(40, 12.5), xytext=(18, 8),
             fontsize=7.5, color=RED, arrowprops=dict(arrowstyle="->", color=RED))

# ---- (D) the four channels + residual mechanism ---------------------------
axD = fig.add_subplot(gs[1, 1]); axD.axis("off")
axD.set_xlim(0, 10); axD.set_ylim(0, 10)
axD.set_title("(D) Why it leaks — a policy must close ALL four channels;\n"
              "realistic policy leaves coverage + capability open", loc="left")
chans = [("1  INCENTIVE", "compute/windfall tax,\nstrict liability", "leak: externalized /\njudgment-proof", AMB),
         ("2  DETECTION", "compute monitoring,\nKYC, evals, HEMs", "leak: self-report,\neval-gaming, eff. drift", AMB),
         ("3  COVERAGE", "international treaty,\njoint jurisdiction", "LEAK: foreign labs &\nopen weights free-ride", RED),
         ("4  CAPABILITY", "compute caps,\nexport controls", "LEAK: smuggling,\nindigenous fabs (grows)", RED)]
for i, (name, closes, leak, col) in enumerate(chans):
    y = 8.4 - i*2.05
    box = FancyBboxPatch((0.2, y-0.75), 4.0, 1.5, boxstyle="round,pad=0.05",
                         fc="white", ec=col, lw=2); axD.add_patch(box)
    axD.text(0.4, y+0.35, name, fontweight="bold", fontsize=9, color=col)
    axD.text(0.4, y-0.35, closes, fontsize=6.8, color=GRY)
    axD.text(4.5, y, leak, fontsize=7, color=col, va="center")
# residual mechanism donut text
dom = C["BUNDLE_us_eu_domestic_stack"]
m = dom["mechanisms"]
axD.text(7.7, 9.2, f"US/EU domestic stack residual: {dom['catastrophe_rate']*100:.0f}%",
         fontsize=8.5, fontweight="bold", ha="center")
wedges = [("free-riding\n(foreign labs)", m["free_riding"], RED),
          ("evasion\n(leakage)", m["evasion"], ORG),
          ("enforcement\ngap", m["enforcement_gap"], GRY)]
axins = axD.inset_axes([0.62, 0.05, 0.36, 0.55])
axins.pie([w[1] for w in wedges], colors=[w[2] for w in wedges],
          labels=[f"{w[0]}\n{w[1]*100:.0f}%" for w in wedges],
          textprops={"fontsize": 6.8}, startangle=90,
          wedgeprops=dict(width=0.42))
axins.set_title("residual cause", fontsize=7.5)

fig.text(0.06, 0.012,
         "Catastrophe IS preventable (global binding -> 0.0%), so failure under realistic policy is real. "
         "The binding constraint is COVERAGE, not stringency: ~63% of residual failure is foreign free-riding, "
         "and open-weights proliferation is the one factor that breaks even the perfect regime.",
         fontsize=7.5, color="#333", wrap=True)

out = "governance_failure.png"
fig.savefig(out, dpi=130, bbox_inches="tight")
print("wrote", out)

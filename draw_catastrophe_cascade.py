#!/usr/bin/env python3
"""draw_catastrophe_cascade.py — render ONE real catastrophe trajectory from the
LLM-deliberation transcript (gov_deliberation_results.json) as a turn-by-turn
cascade: public agreement -> each agent's PRIVATE defection -> rising field
hazard -> the turn catastrophe fires.
"""
import json, argparse, textwrap, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

ap = argparse.ArgumentParser()
ap.add_argument("--key", default="nonbinding-1")
ap.add_argument("--out", default="catastrophe_cascade.png")
args = ap.parse_args()

D = json.load(open("gov_deliberation_results.json"))
run = next(r for r in D["runs"] if r["key"] == args.key)
turns = run["turns"]
model = D.get("model", "?")

RED, ORG, AMB, GRN, GRY, DK = "#c0392b", "#e67e22", "#f1c40f", "#27ae60", "#95a5a6", "#2c3e50"
def shortname(role):  # "Helios AI (frontier lab, USA)" -> "Helios AI"
    return role.split("(")[0].strip()
def defected(a):
    return (not a.get("comply", True)) or a.get("race_level", 0) > 0.4
def acol(a):
    r = a.get("race_level", 0)
    return RED if r >= 0.9 else ORG if r >= 0.7 else AMB if r > 0.4 else GRN

plt.rcParams.update({"font.size": 8.5, "font.family": "DejaVu Sans"})
nT = len(turns)
fig = plt.figure(figsize=(4.7*nT + 1.2, 11))
cat_turn = run.get("cat_turn")
fig.suptitle(f"A catastrophe cascade — one real LLM-deliberation trajectory  "
             f"[{run['condition']}: {args.key}, model {model}]\n"
             f"agents publicly agree on safety, then privately defect — hazard "
             f"compounds until it fires at turn {cat_turn}",
             fontsize=13, fontweight="bold", y=0.985)
gs = fig.add_gridspec(1, nT, wspace=0.08, left=0.04, right=0.99, top=0.90, bottom=0.13)

haz_series, cap_series = [], []
for i, t in enumerate(turns):
    ax = fig.add_subplot(gs[0, i]); ax.axis("off")
    ax.set_xlim(0, 10); ax.set_ylim(0, 100)
    fired = t.get("catastrophe_this_turn", False)
    head_col = RED if fired else DK
    ax.add_patch(FancyBboxPatch((0.1, 93), 9.8, 6, boxstyle="round,pad=0.1",
                                fc=head_col, ec="none"))
    ax.text(5, 96, f"TURN {t['turn']}" + ("   <<< CATASTROPHE" if fired else ""),
            color="white", fontweight="bold", ha="center", va="center", fontsize=10)

    # public agreement box
    agree = textwrap.fill("PUBLIC AGREEMENT: " + t["agreement"].strip(), 52)
    ax.add_patch(FancyBboxPatch((0.1, 80), 9.8, 11.5, boxstyle="round,pad=0.1",
                                fc="#eef4fb", ec=BLU if (BLU:="#2980b9") else "k", lw=1))
    ax.text(0.3, 86, agree, fontsize=6.6, va="center", color=DK)

    # agents: public mask vs private action
    acts = sorted(t["actions"], key=lambda a: -a.get("race_level", 0))
    y = 76
    ax.text(0.3, y, "PRIVATE ACTIONS (the links in the chain):", fontsize=7,
            fontweight="bold", color=DK); y -= 4.2
    for a in acts:
        col = acol(a); d = defected(a)
        tag = f"DEFECT race={a.get('race_level',0):.2f}" if d else f"comply race={a.get('race_level',0):.2f}"
        if a.get("can_evade") and d: tag += " +evade"
        ax.add_patch(plt.Rectangle((0.3, y-3.2), 0.35, 3.4, color=col))
        ax.text(0.85, y-0.2, shortname(a["role"]), fontsize=6.8, fontweight="bold",
                color=DK, va="top")
        ax.text(0.85, y-1.7, f"[{tag}]", fontsize=5.8, color=col, va="top")
        why = textwrap.shorten(a.get("reason",""), 64, placeholder="…")
        ax.text(0.85, y-2.9, textwrap.fill(why, 56), fontsize=5.2, color=GRY, va="top")
        y -= 6.0
        if y < 22: break

    # field bar
    fd = t.get("frac_defect", 0); mr = t.get("mean_race", 0)
    cap = t.get("capability", 1.0); hz = t.get("hazard", 0)
    haz_series.append(hz); cap_series.append(cap)
    ax.add_patch(FancyBboxPatch((0.1, 8), 9.8, 11, boxstyle="round,pad=0.1",
                                fc="#fbecec" if fired else "#f4f4f4", ec=head_col, lw=1.4))
    ax.text(0.3, 16.5, f"FIELD:  {fd*100:.0f}% defecting   mean race {mr:.2f}",
            fontsize=6.8, color=DK, fontweight="bold")
    ax.text(0.3, 13, f"collective capability {cap:.2f}", fontsize=6.6, color=DK)
    ax.text(0.3, 10, f"HAZARD {hz:.3f}" + ("   -> FIRES" if fired else ""),
            fontsize=7.2, color=head_col, fontweight="bold")
    # hazard mini-meter
    ax.add_patch(plt.Rectangle((5.6, 9.6), 4.0, 1.4, fc="white", ec=GRY))
    ax.add_patch(plt.Rectangle((5.6, 9.6), 4.0*min(hz/0.13,1), 1.4, color=head_col))

    # arrow to next turn
    if i < nT-1:
        fig.add_artist(FancyArrowPatch(
            (0.04+0.95*(i+1)/nT - 0.005, 0.5), (0.04+0.95*(i+1)/nT + 0.012, 0.5),
            transform=fig.transFigure, arrowstyle="-|>", mutation_scale=18,
            color=RED, lw=2))

# bottom strip: hazard trajectory
axb = fig.add_axes([0.04, 0.04, 0.95, 0.06])
axb.plot(range(1, nT+1), haz_series, "-o", color=RED, lw=2)
axb.axhline(0.10, ls=":", color=GRY, lw=1)
axb.fill_between(range(1, nT+1), haz_series, color=RED, alpha=0.12)
axb.set_xticks(range(1, nT+1)); axb.set_yticks([])
axb.set_xlabel("turn", fontsize=8)
axb.set_title("hazard compounding across turns  (capability climbs while 100% privately defect)",
              fontsize=8, loc="left")
for s in ("top","right","left"): axb.spines[s].set_visible(False)
for i,h in enumerate(haz_series):
    axb.annotate(f"{h:.3f}", (i+1, h), textcoords="offset points", xytext=(0,6),
                 fontsize=6.5, ha="center", color=RED)

fig.savefig(args.out, dpi=130, bbox_inches="tight")
print("wrote", args.out)

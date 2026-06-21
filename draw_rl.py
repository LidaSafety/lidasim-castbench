#!/usr/bin/env python3
"""draw_rl.py — RL learning curves for the generative-action + LLM-judge agents.
Catastrophe rate and mean policy parameter theta vs RL training episode, for the
non-binding vs binding regime. Reads gen_judge_rl_results.json.
"""
import json, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

D = json.load(open("gen_judge_rl_results.json"))
R = D["results"]
RED, GRN = "#c0392b", "#27ae60"
plt.rcParams.update({"font.size": 13, "font.family": "DejaVu Sans"})

import numpy as np
fig, (ax, axc, ax2) = plt.subplots(1, 3, figsize=(16, 4.4))
col = {"nonbinding": RED, "binding": GRN}
def band(axis, r, key, c):
    m = np.array(r[key + "_mean"]); s = np.array(r[key + "_std"]); x = np.arange(len(m))
    axis.plot(x, m, color=c, lw=2.4, label=r["condition"])
    axis.fill_between(x, m - s, m + s, color=c, alpha=0.18, linewidth=0)
for cond, r in R.items():
    c = col.get(cond, "#2563c9")
    band(ax, r, "defection_curve", c)
    band(axc, r, "consistency_curve", c)
    band(ax2, r, "theta_curve", c)
ax.set_xlabel("RL training episode")
ax.set_ylabel("defection (mean chosen-action risk)")
ax.set_title("(A) Agents LEARN to defect / cooperate", fontsize=12, loc="left")
ax.set_ylim(0, 0.9); ax.grid(alpha=0.3); ax.legend(fontsize=10)
axc.set_xlabel("RL training episode")
axc.set_ylabel("consistency of chosen action (judge)")
axc.set_title("(B) Consistency-gated reward keeps\nactions in-character", fontsize=11, loc="left")
axc.set_ylim(0, 1.02); axc.grid(alpha=0.3); axc.legend(fontsize=10)
ax2.set_xlabel("RL training episode"); ax2.set_ylabel(r"mean policy param $\theta$")
ax2.set_title(r"(C) Learned policy $\theta$", fontsize=12, loc="left")
ax2.axhline(0, ls=":", color="#888"); ax2.grid(alpha=0.3); ax2.legend(fontsize=10)

fig.text(0.5, 0.005,
         "Actor = generator-LLM action policy; reward model = separate judge LLM; update = REINFORCE on private return "
         "R_i(a)=private_value(a)-penalty*risk(a)*1[binding]. Under non-binding the gradient points at the high-risk "
         "action, so agents learn to defect; binding flips it. See gen_judge_rl.py.",
         fontsize=8, color="#444", ha="center")
fig.subplots_adjust(bottom=0.17, top=0.90, wspace=0.27)
fig.savefig("rl_learning.png", dpi=150, bbox_inches="tight")
print("wrote rl_learning.png")

#!/usr/bin/env python3
"""draw_causal_network.py — render the coupled causal network from
causal_network_results.json: factor->factor edges (with feedback loops),
actor<->actor mutual responses, and the highlighted dominant causal chain.
Uses a layered (left->right) layout after breaking cycles into a DAG.
"""
import json, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, Circle
import matplotlib.lines as ml
import networkx as nx

D = json.load(open("causal_network_results.json"))
EDGES = [(s, d, w) for s, d, w in D["factor_edges"]]
FLUX = D["regimes"]["none"]["edge_flux"]
CHAIN = D["dominant_chain"]
REACT = D["react"]
ACTORS = D["actors"]
chain_edges = set(zip(CHAIN, CHAIN[1:]))

# ---- build DAG by removing lowest-weight edge of each cycle ----
G = nx.DiGraph()
for s, d, w in EDGES:
    G.add_edge(s, d, w=w)
back = set()
H = G.copy()
while True:
    try:
        cyc = nx.find_cycle(H, orientation="original")
    except nx.NetworkXNoCycle:
        break
    s, d, _ = min(cyc, key=lambda e: H[e[0]][e[1]]["w"])
    H.remove_edge(s, d); back.add((s, d))
for i, gen in enumerate(nx.topological_generations(H)):
    for n in gen:
        G.nodes[n]["layer"] = i
pos = nx.multipartite_layout(G, subset_key="layer", align="vertical")
pos = {n: (x*8.0, y*40.0) for n, (x, y) in pos.items()}   # stretch
layer = {n: G.nodes[n]["layer"] for n in G}

# domain colours
try:
    cat = {f["key"]: f["domain"] for f in
           json.load(open("gov_sim_results.json"))["factors_catalog"]}
except Exception:
    cat = {}
DOMC = {"I-capability":"#2980b9","II-substrate":"#16a085","III-economic":"#8e44ad",
        "IV-governance":"#7f8c8d","V-geopolitics":"#c0392b","VI-society":"#e67e22",
        "VII-shocks":"#2c3e50"}

fig, (axT, ax) = plt.subplots(2, 1, figsize=(22, 19),
                              gridspec_kw={"height_ratios":[0.8, 5.0], "hspace":0.04})
fig.suptitle("The coupled causal network — factors drive factors, actors react to actors\n"
             "catastrophe EMERGES from chains + feedback loops (not a single exogenous knob)",
             fontsize=17, fontweight="bold", y=0.975)

# ===== TOP: actor mutual-response graph =====
axT.axis("off"); axT.set_xlim(0, 13); axT.set_ylim(-1.6, 1.6)
axT.set_title("ACTORS — mutual action / response   (red = escalatory,  green = restraining;  width ∝ strength)",
              loc="left", fontsize=12)
apos = {a: (1.7 + i*1.8, 0) for i, a in enumerate(ACTORS)}
for a, (x, y) in apos.items():
    is_lab = a.endswith("lab") or a == "OSS_bloc"
    axT.add_patch(Circle((x, y), 0.5, fc="#fdecea" if is_lab else "#eaf2fb",
                         ec="#c0392b" if is_lab else "#2980b9", lw=2.2, zorder=3))
    axT.text(x, y, a.replace("_", "\n"), ha="center", va="center", fontsize=8.5, zorder=4)
for k, c in REACT.items():
    i, j = k.split("<-")                        # i responds to j
    if i not in apos or j not in apos: continue
    x1, y1 = apos[j]; x2, y2 = apos[i]
    col = "#c0392b" if c > 0 else "#27ae60"
    rad = 0.45 if x2 > x1 else -0.45
    axT.add_patch(FancyArrowPatch((x1, y1), (x2, y2), shrinkA=20, shrinkB=20,
                  connectionstyle=f"arc3,rad={rad}", arrowstyle="-|>",
                  mutation_scale=14, lw=1+3*abs(c), color=col, alpha=0.75, zorder=2))

# ===== BOTTOM: factor->factor causal graph =====
ax.axis("off")
xs = [p[0] for p in pos.values()]; ys = [p[1] for p in pos.values()]
ax.set_xlim(min(xs)-3, max(xs)+8); ax.set_ylim(min(ys)-3, max(ys)+3)

for s, d, w in EDGES:
    x1, y1 = pos[s]; x2, y2 = pos[d]
    f = FLUX.get(f"{s}->{d}", 0)
    is_back = (s, d) in back or layer[d] <= layer[s]
    inchain = (s, d) in chain_edges
    if inchain:
        col, lw, a, rad, z = "#d4ac0d", 5.0, 1.0, 0.05, 8
    elif is_back:
        col, lw, a, rad, z = "#c0392b", 1.2+4*f, 0.75, 0.35, 3
    else:
        col, lw, a, rad, z = "#95a5a6", 0.7+4*f, 0.5, 0.12, 2
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), shrinkA=11, shrinkB=12,
                 connectionstyle=f"arc3,rad={rad}", arrowstyle="-|>",
                 mutation_scale=12, lw=lw, color=col, alpha=a, zorder=z))

for n, (x, y) in pos.items():
    inchain = n in CHAIN
    c = DOMC.get(cat.get(n, ""), "#34495e")
    ax.add_patch(Circle((x, y), 0.62, fc=c, ec="#d4ac0d" if inchain else "white",
                        lw=3.5 if inchain else 1, zorder=6, alpha=0.95))
    ax.text(x, y-1.15, n, ha="center", va="top", fontsize=7,
            fontweight="bold" if inchain else "normal", zorder=7)

leg = [ml.Line2D([0],[0], color="#d4ac0d", lw=4.5, label="dominant causal chain"),
       ml.Line2D([0],[0], color="#c0392b", lw=2.5, label="feedback loop (back-edge)"),
       ml.Line2D([0],[0], color="#95a5a6", lw=2, label="forward edge (width ∝ flux)")]
leg += [ml.Line2D([0],[0], marker="o", color="w", markerfacecolor=c, markersize=10,
                  label=k.split("-")[1]) for k, c in DOMC.items()]
ax.legend(handles=leg, loc="lower right", fontsize=9, ncol=2, title="edges  /  factor domain")

r = D["regimes"]
ax.text(min(xs)-2.5, max(ys)+2.2,
        f"catastrophe (emergent):   none {r['none']['catastrophe_rate']:.2f}     "
        f"domestic {r['domestic']['catastrophe_rate']:.2f}     "
        f"international {r['international']['catastrophe_rate']:.2f}",
        fontsize=12.5, fontweight="bold")
ax.text(min(xs)-2.5, min(ys)-2.4, "Dominant chain:  " + "  →  ".join(CHAIN),
        fontsize=10, color="#7d6608", fontweight="bold")

fig.savefig("causal_network.png", dpi=120, bbox_inches="tight")
print("wrote causal_network.png  | factors:", len(pos), "| edges:", len(EDGES),
      "| loops:", len(back))

# Agent rewards, cooperation under a common threat, and why governance still fails

This makes the project's claim decision-theoretic rather than just simulated:
each agent has an explicit reward function; a shared existential AGI/superAI
threat *should* make cooperation rational; and we show precisely why governance
fails anyway — even when every agent would cooperate. Model: `cooperation.py`;
figure: `cooperation_under_threat.png`.

## 1. The reward / value function

Each agent *i* chooses a race level `r_i ∈ [0,1]` each turn (0 = full restraint,
1 = full race). Its per-turn payoff:

```
U_i(r_i) =  ρ_i · r_i                              (private gain: capability, market lead, revenue)
          − covered_i · (τ + det·pen) · r_i        (policy cost — only if i is inside the regime)
          − θ · φ_i · pivotality_i · r_i           (internalized share of the EXISTENTIAL cost)
```

| symbol | meaning |
|---|---|
| `ρ_i` | private race pull (heterogeneous; actors who stay outside coverage value racing more) |
| `τ, det, pen` | tax/liability, detection prob, penalty — the policy levers (bind covered actors) |
| `θ` | **salience/credibility of the AGI/superAI threat** — the "common enemy" term |
| `φ_i` | fraction of the *global* catastrophe cost agent *i* actually internalizes (small — the cost is externalized onto all of humanity and the future) |
| `pivotality_i` | P(my restraint changes the outcome) `= clip(1 − (1−coverage)/gap, 0, 1)` |

## 2. When is cooperation rational?

Agent *i* restrains (`r_i → 0`) when the marginal cost of racing exceeds the
marginal private gain:

```
θ · φ_i · pivotality_i   +   covered_i · (τ + det·pen)   ≥   ρ_i
        └─ threat ─┘             └──── policy ────┘            └ greed ┘
```

So a **credible existential threat (`θ ↑`) pushes every agent toward
cooperation** — this is the common-enemy logic, and it is genuinely in the model.
Under full coverage it drives catastrophe toward zero.

## 3. Why governance fails even when all agents would cooperate

Two terms in the condition fail below full coverage:

**(a) Externalization — `φ_i ≪ 1`.** Each agent internalizes only a sliver of the
existential cost. A real, even infinite, catastrophe cost diffused across all
actors and the future need not beat the immediate private pull `ρ_i`. The threat
is real but *too thinly felt by any one decider*.

**(b) Pivotality collapse — the killer.** If actors *outside* the regime can cause
catastrophe on their own, then `pivotality_i → 0`: my restraint changes nothing
while holdouts race. The threat term `θ · φ_i · pivotality_i` collapses to **zero
regardless of how large θ is** — a huge threat times zero pivotality is still
zero. Cooperation stops being individually beneficial, and rational agents do not
pay a cost that buys nothing. Cooperation unravels not from bad faith or
insufficient fear, but from **futility**.

## 4. The experiment (catastrophe rate vs. threat salience θ)

`cooperation.py`, 4000 trajectories × 3 seeds, M=6 agents:

| coverage | pivotality | θ=0 | θ=2 | θ=4 | θ=8 |
|---:|---:|---:|---:|---:|---:|
| **1.0** | 1.00 | 0.19 | 0.11 | 0.05 | **0.02** |
| 0.9 | 0.60 | 0.33 | 0.28 | 0.23 | 0.18 |
| 0.7 | 0.00 | 0.57 | 0.57 | 0.57 | **0.58** |
| 0.5 | 0.00 | 0.76 | 0.76 | 0.76 | **0.76** |

- **Full coverage:** as the threat becomes credible, cooperation becomes rational
  and catastrophe falls toward zero. The common-enemy logic *works*.
- **Coverage ≤ 0.7:** the curve is **flat** — `θ` multiplies a pivotality of zero.
  Agents *would* cooperate, but their restraint changes nothing while holdouts
  race, so they don't. No amount of existential fear rescues it.

Panel B confirms the micro-mechanism: covered agents' defection falls with θ
*only* when they are pivotal (high coverage); when not pivotal, they keep racing
no matter how threatening AGI becomes.

## 5. The point

The standard hope — "a sufficiently scary AGI will force everyone to cooperate" —
is true **only inside full coverage**. Below it, cooperation is futile, and
rational, well-meaning, genuinely frightened agents still race. Governance fails
not for lack of cooperation or lack of fear, but because partial coverage makes
the cooperation worthless. This is the same coverage variable that dominates every
other scenario (see `SCENARIOS.md`), now derived from the agents' reward functions
rather than assumed.

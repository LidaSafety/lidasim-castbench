# Grounding the reward functions in actor histories and economic reality

The model's per-category reward $R_i = B_c - \gamma_i - c_i(\tau+\lambda+dp+\nu) -
\theta\phi_c\pi_i\xi$ is calibrated to documented 2026 actor trajectories, not
free parameters. Figures are approximate, as-of 2026, from public sources (see
`actor_features.json`); they should be re-verified before publication.

## Why the rent dominates: the economic backdrop
AI is a general-purpose technology with winner-take-most dynamics, so the race is a
classic R&D / patent race in which firms over-invest in speed (Loury 1979;
Dasgupta–Stiglitz 1980). The 2026 macro context makes the prize $\rho$ enormous and
the treadmill steep:
- AI-infrastructure capex ~\$690B in 2026 (Amazon ~\$200B, Alphabet ~\$175–185B,
  Meta ~\$115–135B, Microsoft ~\$120B, Oracle ~\$50B).
- Stargate commits ~\$500B by 2029 (OpenAI/SoftBank/Oracle/MGX).
- US–China rivalry turns capability into *relative* national standing.

Against this, the catastrophe is an externalized, discounted tail loss the actor
barely internalizes: limited liability caps the downside at equity (the
judgment-proof problem, Shavell 1986), the loss is uninsurable and fat-tailed
(Weitzman 2009), and a tax binds only in-jurisdiction. So $\phi_i \ll$ social cost,
and tax/liability are weak — which is exactly why the incentive front leaks.

## Per-category reward, traced to development histories

### Developer (frontier lab) — high ρ, low φ, accelerate
- **OpenAI:** ~\$852B valuation, ~\$122B Q1-2026 raise (anchored by Microsoft,
  Nvidia, SoftBank, Amazon), consumer lead via ChatGPT, anchor tenant of Stargate.
- **Anthropic:** ~\$30B raise, crossed OpenAI in enterprise spend share; publicly
  safety-positioned yet its private incentive is "cannot fall behind the frontier."
- **Reasoning:** pre-profit and valued on growth, each training run is justified by
  the valuation it unlocks. Falling behind collapses the valuation *and* the ability
  to raise the next round — racing is existential in cash-flow terms (the financing
  treadmill), not merely profit-seeking. Even the safety-positioned lab races.

### Government / state — high (reactive) ρ, moderate φ, accelerate
- **China:** Xi's self-reliance drive; Huawei/SMIC stack; "never accept Western-led
  verification." **USA:** export controls + backing for Stargate + "American AI
  dominance."
- **Reasoning:** capability is pursued as standing *relative* to the rival, not as
  absolute welfare. Each side races harder when the other does; verification is
  refused for sovereignty. φ is moderate (a state bears more of a national
  catastrophe than a single firm, but still discounts it against strategic position).

### Regulator / governance body — ρ≈0, high φ, brake (jurisdiction-bound)
- **US AISI (CAISI):** pre-deployment evals, but a domestic-only mandate and
  capture/defunding risk. **EU AI Office:** AI-Act enforcement with limited
  extraterritorial reach and open-weight carve-outs.
- **Reasoning:** the only category whose objective is to *lower* risk (high φ, so it
  restrains), but it cannot bind actors outside its jurisdiction — its restraint is
  real and structurally insufficient.

### Supplier (compute / chips) — high ρ, low φ, accelerate
- **Nvidia:** FY2026 revenue ~\$216B (data-center ~\$194B, +65% YoY); controls
  >70% of TSMC CoWoS-L packaging; lobbied to keep China revenue. **TSMC/ASML/HBM:**
  leading-edge fab, EUV, and high-bandwidth-memory bottlenecks, all sold out.
- **Reasoning:** revenue scales with *field-wide* AI capex, so the supplier profits
  from the race regardless of who wins ("picks and shovels"). It has no incentive to
  slow the field and every incentive to route around controls.

### Investor / capital — high ρ, low φ, accelerate
- **SoftBank/Son:** Stargate co-funder, ~\$40B-scale OpenAI exposure, energy+DC
  buildout. **MGX:** \$100B vehicle (Mubadala + G42), ~\$7B to Stargate.
- **Reasoning:** returns accrue to frontier progress and rising valuations, so
  capital funds and accelerates the race; the downside is a portfolio loss, not the
  social cost.

### Open-source / civil society — high ρ, low φ, accelerate (erodes coverage)
- **Meta Llama:** largest open-weight frontier releases, ~\$115–135B capex.
  **DeepSeek:** efficient open weights (V3 ~\$5.6M; V4 ~1.6T params) on domestic
  Huawei silicon, 1%→~15% global usage with Qwen.
- **Reasoning:** open release commoditizes closed rivals and is ideologically
  favored (anti-concentration). Its externality is that it erodes coverage for
  everyone — the one move no treaty, tax, or chip control can claw back.

## The through-line
Once the rewards are grounded in real histories, the collapse is over-determined:
developers ride a financing treadmill, suppliers and investors profit from the race
itself, states chase relative standing, open release erodes coverage, and the lone
restraining category (regulators) cannot reach outside its jurisdiction. No actor
is irrational or malicious; each is acting on a documented, economically grounded
reward, and their *heterogeneous* objectives are what make the field collapse.

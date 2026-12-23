# ProfitMax — FINAL BUILD PLAN (evidence-backed)

*Grounded in: (a) ~1 hr of empirical analysis of your 30-year, 81-name NSE dataset
(`sleeve_research.py`, `overlay_test.py`, cost-aware), and (b) a 5-stream external
research sweep of methods/systems/confirmations with real, documented track records.
Every component below has a live or peer-reviewed track record. Everything excluded is
named, with the evidence for excluding it.*

---

## 0. The one-paragraph thesis

Build a **long-only, monthly-rebalanced, momentum + low-volatility multi-factor NSE
equity portfolio**, weighted by **inverse volatility**, wrapped in a **portfolio-level
trend + volatility de-risk overlay**, with **hard risk caps**. The honest goal is **not
to beat the index on return** — the evidence says you can't, net of costs, in liquid
names at any scale. The goal is **index-like-or-slightly-below returns with roughly half
the drawdown** (≈ −25% instead of −57%), achieved by mechanically removing the two things
that actually destroy real traders: **un-sized risk** and **discretionary/emotional
timing**. If even that doesn't clear validation, the proven fallback — **a low-cost index
fund + the same de-risk overlay** — is itself a legitimate, evidence-backed product.

---

## 1. What the evidence actually says (the foundation the plan rests on)

### 1.1 "How people trade" is two populations — and we already tested the losing one
- **Retail/educator tier** (pullbacks, breakouts, ORB, RSI divergence, pinbars,
  gap-and-go, Connors RSI2, inside bars, three-white-soldiers, VWAP, MACD+RSI+volume
  "confirmation" stacks): **this is your 41 dead strategies.** Independent academic
  evidence confirms *why* they died — candlesticks show no net-of-cost value
  (Marshall-Young-Rose 2006), indicator stacks raise the *appearance* of a win rate while
  shrinking sample size and inviting data-snooping (Sullivan-Timmermann-White 1999),
  oscillator timing has no risk-corrected edge net of costs. **This tier is folklore.**
- **Professional/institutional tier** (cross-sectional & time-series momentum, low-vol,
  volatility targeting, risk parity, disciplined sizing, trend regime filters): audited
  multi-decade and multi-century track records. **This is what my data analysis
  independently landed on.** Your instinct — "automate what actually works" — is right;
  it just points at this tier, not the first one.

### 1.2 My empirical results on your data (cost-aware, survivorship-affected)

> **⚠ PRE-VALIDATION HYPOTHESIS — not a result.** Every number in this table is from a
> *single in-sample run* over the full history (~1 hr of analysis). It has NOT been through
> walk-forward, Deflated Sharpe, or PBO. Until it clears the Phase 4 gauntlet (§4) it is a
> promising hypothesis, not a finding — do not treat 1.25 / −23.5% as real, and don't read
> the two-decimal precision as confidence about the live number. See `report/output/gauntlet.json`
> for the OOS-corrected numbers once Phase 4 has run.

| Portfolio | CAGR | Sharpe | MaxDD | Notes |
|---|---|---|---|---|
| Equal-weight universe ("index") | 22.9% | 1.14 | **−57%** | the beta everything is measured against |
| MOM sleeve (long-only) | 24.5% | 1.11 | −50% | corr to index **0.84** |
| LOWVOL sleeve | 18.5% | 1.19 | −42% | best single Sharpe, lowest DD |
| REV / TREND sleeves | 21.8% / 25.8% | 0.94 / 1.11 | −70% / −58% | REV turnover 2028%/yr |
| **MOM long/short (beta-stripped)** | −0.0% | **0.11** | −72% | pure factor ≈ **dead** |
| **LOWVOL / REV long/short** | −7% / −7% | **−0.17 / −0.26** | −84% / −89% | pure factors **negative** |
| EW + overlay (net of rescale cost) | 13.6% | 1.10 | **−26%** | overlay = pure DD cut, no Sharpe gain |
| **4-sleeve blend + overlay (HEADLINE, net)** | **16.3%** | **1.25** | **−23.5%** | beat index 1/4 five-yr periods |

**Three findings, each confirmed twice (my data + literature):**
1. **Long-only single factors are ~just the market** (0.79–0.86 correlation; mean pairwise
   0.73; MOM≈TREND at 0.97). No selection alpha over the index net of costs. √N
   diversification multiple is only **1.12×** long-only — there's nothing to diversify.
2. **Beta-stripped (long/short) factors are dead-to-negative on this data.** Strip the
   market and nothing remains. (Partly a survivorship artifact — you can't short the
   delisted losers — but it means **market-neutral alpha is untradeable here.**)
3. **The overlay is a drawdown machine, not a return machine.** Vol-target + trend regime
   converts −57% → −24% reliably and robustly (tight 1.07–1.25 Sharpe band across 27
   parameter settings), but **net of rescaling cost it does not raise Sharpe on a plain
   basket** (1.14 → 1.10). Selection adds a *small* real increment on top (1.10 → 1.25).

### 1.3 External evidence — the reality check (this is where it gets sobering)
- **Momentum is the one real, India-*live* edge — but it's largely an illiquidity
  premium.** *(Numbers verified directly against the freefincal source, Aug 2026 — see §7.)*
  Nifty200 Momentum 30, net-of-cost, 18.5-yr backtest (Dec 2006–Jun 2025, annual rebalance,
  equal weight): **14.60% CAGR / −70.61% MaxDD** vs Nifty 50 **10.41% / −55.12%**. Split by
  liquidity: illiquid-tilt half **19.43% / −66.41%**; **liquid-tilt half only 8.51% CAGR —
  ~2pp *below* a Nifty 50 index fund**, with a deeper −75.09% drawdown. **Nuance found on
  verification:** on the broader Nifty 500 universe the liquid half did **11.89%**
  (marginally *above* Nifty 50), so the strong "below the index" result is specific to the
  tighter Momentum-30 universe — the robust, direction-invariant finding across both studies
  is **liquid momentum earns materially less than illiquid momentum**. → **The premium
  concentrates exactly where scale can't reach.** Matches my own finding that selection adds
  little net over the liquid basket. *(Unverified, treat as anecdote: a research-agent claim
  that live momentum index funds since ~2022 returned ~12% 3-yr and lagged large&midcap — I
  did not independently confirm this and it is not load-bearing.)*
- **Low-volatility is a real, defensive India factor** — Nifty 100 Low Vol 30: 13.2% vs
  Nifty 100 11.3%, vol 12.2% vs 13.7%, **worst year −26% vs −33%.** A risk-adjusted /
  drawdown play, **not** a return maximizer; lags in bull runs.
- **Momentum + low-vol blend is the most robust automatable design** — Nifty Alpha Low
  Vol 30: **56% downside capture, 138% upside capture, beat Nifty 100 in 100% of rolled
  3-yr windows since 2014.** Factors pay off in different regimes → blending diversifies
  *timing*, which is the only diversification long-only actually offers.
- **Risk management is a genuine, separable improvement — with a hard long-only caveat.**
  Vol targeting lifts equity Sharpe ~20–25% *in-sample* (Moreira-Muir 2017; Harvey et al
  2018) and "≈doubles momentum's Sharpe" by killing crashes (Daniel-Moskowitz 2016 —
  ✅ verified: the NBER abstract states the dynamic strategy "approximately doubles the alpha
  and Sharpe Ratio of a static momentum strategy"). **But
  in a long-only cash account you can only scale *down* (can't lever calm periods), so you
  keep the drawdown-protection half and forfeit the Sharpe-boost half** — exactly what my
  `overlay_test` showed. And cross-sectional vol-timing "fails out-of-sample / doesn't
  survive costs" for most factors (Cederburg et al 2020; Barroso-Detzel). → **Use it for
  crash control, not as alpha.**
- **200-DMA / trend timing = risk control, not return.** Faber Sharpe 1.06 / −29% DD. But
  rigorous India tests (freefincal) find 200-DMA/PE/10-month timing "does not reliably beat
  buy-and-hold net of costs and often deepens drawdowns"; use **monthly (10-month), not
  daily** (7× fewer whipsaws); it **backfires in V-shaped recoveries** (de-risks at the
  bottom, e.g. Mar 2020).
- **Trend-following (CTA) is real over 2 centuries (Sharpe ~0.7–1.3) — but its Sharpe comes
  from long/short + multi-asset futures + diversification, none of which we have.**
  Long-only, equities-only, the realistic trend Sharpe is **~0.5–0.8, ~fully correlated to
  Nifty — not a hedge.** Fast/short-term trend "has withered"; pyramiding and
  indicator-confirmation stacks are decorative. Don't over-optimize lookbacks.

### 1.4 Confirmations — the direct answer to "which confirmations actually work"

| Confirmation | Verdict | Why |
|---|---|---|
| Inverse-volatility position sizing | ✅ **real** | robust Sharpe lift, cheap, automatable (AQR 2012) |
| Portfolio 200-DMA / 10-month regime gate | ✅ **real (risk only)** | Faber 1.06 Sharpe / −29% DD; cuts drawdown, not CAGR |
| Volatility scaling as **crash control on momentum** | ✅ **real (risk only)** | ≈doubles momentum Sharpe by killing crashes (Daniel-Moskowitz) |
| Fractional-Kelly / hard risk & leverage cap | ✅ **real** | prevents ruin; overbetting is strictly dominated (Thorp) |
| Risk-adjusted (vol-scaled) momentum score vs raw return | ✅ **real** | the NSE index itself uses return/σ (Capitalmind SSRN) |
| Blend momentum + low-vol (diversify factor timing) | ✅ **real** | Alpha Low Vol 30, 100% of rolled 3-yr windows |
| Abnormal-volume tilt (high-volume return premium) | 🟨 marginal | real but small, long-leg only (GKM 2001) |
| Multi-indicator stack (RSI+MACD+volume+candles) | ❌ **folklore** | no added expectancy; data-snooping trap; cuts frequency only |
| Candlestick patterns | ❌ **folklore** | no net-of-cost value on daily bars (Marshall-Young-Rose 2006) |
| "Volume must confirm the breakout" | ❌ folklore | unproven; the real volume effect is a *standalone* premium |
| Round-number support/resistance | ❌ folklore (for us) | mechanism is FX-intraday order flow (Osler 2003), not NSE daily |
| Pyramiding / fast trend / discretionary timing | ❌ folklore | decayed or no net edge; raises cost & concentration |
| Dual-momentum GEM applied to India | ❌ unproven | no robust Indian live record |

---

## 2. The system to build (architecture)

**Universe** — the liquid Nifty-200-style large/midcap pool, with a **causal** trailing
liquidity + price filter (already fixed in `data/quality_guard.py`); each symbol trimmed to
its first genuinely-liquid date; delisted/removed names retained where data exists.

**Signal layer (the return source) — two static sleeves, held together, never timed:**
- **Momentum:** rank by a **risk-adjusted score** = z(6-month return/σ) + z(12-month
  return/σ), skip the most recent month; hold the top ~30 (≈ decile). *(This is the NSE
  Nifty200 Momentum 30 construction — the one India-live edge.)*
- **Low-volatility:** hold the lowest-trailing-volatility ~30, inverse-vol weighted.
  *(The defensive diversifier; pays off when momentum crashes.)*

**Weighting** — **inverse-volatility** within and across sleeves (stock-level risk parity;
no covariance matrix needed, robust on daily data).

**Risk overlay (drawdown control, sized as risk not alpha):**
- **Regime gate:** Nifty vs its **10-month/200-day SMA**, checked **monthly** — full weight
  above, de-gear toward cash (≈0.35×) below.
- **Volatility de-risk:** scale the book **down** when trailing realized vol spikes
  (down-only — a cash account can't lever up). Target ~12–13% portfolio vol.
- **Hard caps:** max gross 1.0× (cash account), per-name ≤5%, per-sector cap,
  fractional-Kelly-style total-risk ceiling.

**Cost model** — Zerodha-exact (STT/brokerage/exchange/SEBI/stamp/GST) **plus an honest
slippage/impact model** and a **turnover cap** (monthly rebalance + minimum-hold). Turnover
is the single biggest live-vs-backtest gap in India (STT + 20% STCG + impact).

**Explicitly EXCLUDED (with evidence, §1.4):** indicator-confirmation stacks, candlesticks,
volume-confirms-breakout, round-number S/R, opening-range/intraday patterns, pyramiding,
fast trend, discretionary timing, single-stock **shorting / market-neutral L/S** (dead on
this data + untradeable at our scale/cost via SLB), and dual-momentum GEM.

**Unvalidated candidate (explicitly NOT core):** a gold-ETF sleeve. The rationale here is
thinner than everything above — "permanent-portfolio" evidence is suggestive, not held to
the same standard as the momentum / low-vol / overlay components, and it isn't derived from
this dataset. **Deferred:** considered only if it earns its place through the same Phase 4
gauntlet as everything else. Flagged as a nice-to-have, not part of the proven core.

---

## 3. Honest, pre-committed target spec (gates — never lowered)

**Backtest (survivorship-corrected as far as the data allows):**
- OOS Sharpe **0.9–1.2** (>1.5 = a bug, investigate)
- Net CAGR **12–16%**
- **MaxDD < 30% (hard, non-negotiable)**
- Beat **Nifty TRI on Sharpe *and* drawdown** (NOT required to beat on CAGR)
- Factor blend beats each single sleeve on **rolled-window consistency**

**Live/paper expectation (the number that actually matters — deliberately below backtest):**
- Net CAGR **~10–13%**, live Sharpe **~0.7–0.9**, MaxDD **~25–30%**
- **Expect multi-year stretches of lagging the index** (momentum funds ran ~flat for a year;
  Capitalmind's live momentum PMS had an 18-month lag stretch). This is normal, not failure.

**KILL / fallback rule (pre-committed):** if net-of-honest-cost momentum on the *liquid*
universe cannot beat Nifty TRI on a risk-adjusted basis (the freefincal 8.5% warning), **do
not deploy stock selection** — deploy **index fund + the §2 de-risk overlay**. That product
(index-like return, ~−25% DD instead of −57%) is the validated floor and a legitimate result.

---

## 4. Phased build (mapped to MASTER_PLAN Phases 2–6, hard gates at each)

**Phase 2 — Fix the foundation & rebuild the signal honestly**
- Wire the **honest cost + slippage/impact** model into the engine.
- Build momentum (risk-adjusted score) + low-vol sleeves on the causal universe;
  reproduce the `sleeve_research` blend inside `backtest/engine.py` (not a side script).
- **Survivorship:** the repo's "PIT" data is only 2 recent snapshots — a genuine
  point-in-time membership history **cannot** be reconstructed here. Mitigate what we can
  (causal liquidity/price filters, trim backfilled pre-listing history) and **explicitly
  discount** all backtest CAGRs by the documented illiquidity/survivorship gap. State this
  in every report.
- *Gate:* signal reproduces the analysis within tolerance; costs are honest; survivorship
  caveat quantified.

**Phase 3 — Risk overlay & sizing**
- Inverse-vol sizing; down-only portfolio vol-target; monthly 10-month regime gate; hard caps.
- Validate the **failure modes** the literature names: whipsaw, rescaling cost, V-shaped
  recovery lag (measure the Mar-2020-type give-back explicitly).
- *Gate:* **MaxDD < 30%** on the full history and in each 5-yr sub-period.

**Phase 4 — The validation gauntlet (this is where "multiple confirmations" actually belong)**
- Confirmations that matter aren't stacked on entries — they're **independent statistical
  validations before capital:** anchored walk-forward (OOS-only scoring); Deflated Sharpe /
  best-of-N noise hurdle; PBO via CSCV; regime & sub-period stability; **cost/slippage
  sensitivity**; and the full benchmark battery (Nifty TRI, EW, Nifty200 Momentum 30 TRI,
  Nifty 100 Low Vol 30). Pre-committed KEEP/KILL, never lowered.
- *Gate:* clears §3 backtest spec under multiple-testing correction, or we take the fallback.

**Phase 5 — Paper/live ladder**
- Paper-trade ≥ 6–12 months; **measure live fills vs modeled slippage** (the real test).
- Only after **500+ real trades** consider ML — and only to *refine weighting*, never as a
  new signal source.
- *Gate:* live slippage within model; live Sharpe/DD tracking backtest within tolerance.

**Phase 6 — Deploy discipline & security**
- `core/engine.py` **enforces** the KEEP/KILL registry (a killed rule physically cannot
  trade). Hard-coded position/risk limits + a drawdown circuit-breaker + monitoring.
- **Security debt (must fix before any live key):** the 70 unauthenticated REST routes and
  `allow_origins=["*"]`/`allow_credentials=True` in `api/main.py`; broker/Telegram secrets
  stay in `.env`, never logged.

---

## 5. What I'd add on top (my knowledge layered over the evidence — your "+more" ask)

1. **Don't time factors.** Hold momentum + low-vol *statically*. Factor timing fails OOS
   (Cederburg et al). The only "timing" that survives is the coarse market regime gate.
2. **Turnover is the silent killer.** In India, STT + 20% STCG + impact is the biggest
   live-vs-backtest gap. Cap turnover hard; prefer monthly + minimum-hold, consider
   semi-annual. This single discipline matters more than any signal tweak.
3. **Right-size the ambition to the capital.** The edge lives in less-liquid names and
   decays with AUM. A small book can chase the illiquidity premium honestly; a large one
   should accept it's really running "index + overlay." Be explicit about which you are.
4. **The real, underrated edge is behavioral automation.** The system's genuine value is
   removing the disposition effect and discretionary-timing errors that cost real traders
   ~2%/yr+ (Odean 1998; Capitalmind timing study). Automating *discipline* is the edge you
   can actually keep.
5. **Report like a skeptic, always.** Data range, bar count, N-trials, the benchmark it
   beat *or didn't*, and the survivorship discount — on every report. "Proven" means
   honestly validated, even when the honest answer is modest.

---

## 6. Bottom line

The proven system is **not** ten strategies with stacked confirmations — that's the tier
that already failed, twice over. It's **one honest engine**: momentum + low-vol, inverse-vol
sized, wrapped in a trend + volatility de-risk overlay, costed brutally, validated against a
pre-committed gate. It won't beat the index on return. It will take **roughly half the
drawdown** and remove the human errors that actually lose money — and if it can't clear the
bar, **index + overlay** is the validated floor. That is a system that *works* in the only
sense that survives contact with real markets: it's honest about what it is.

---

## 7. Citation verification log (provenance — added after review pushback)

The external numbers in §1.3 originally came from research subagents (summary provenance,
not primary). The two load-bearing ones were pulled and checked directly (Aug 2026):

| Claim | Source pulled | Verdict |
|---|---|---|
| Vol-scaling ≈doubles momentum's Sharpe | NBER w20439 abstract (Daniel-Moskowitz, "Momentum Crashes") | ✅ **Confirmed** — "approximately doubles the alpha and Sharpe Ratio of a static momentum strategy" |
| Liquid-tilt momentum 8.51% < Nifty 50 | freefincal, "Is Indian momentum investing just a liquidity illusion?" | ✅ **Confirmed** for Nifty200 Momentum 30 (8.51%/−75.09% vs Nifty 50 10.41%/−55.12%; illiquid 19.43%). **Nuance:** on Nifty 500 the liquid half did 11.89% (just above Nifty 50) — the robust claim is "liquid ≪ illiquid," not "liquid < index" universally |

**Still unverified (do NOT treat as load-bearing until pulled):** the Faber 1.06 Sharpe /
−29% DD figure, Moreira-Muir/Harvey vol-target magnitudes, Marshall-Young-Rose candlestick
result, Osler round-number result, the "live momentum funds ~12%" anecdote, and the Nifty
100 Low Vol 30 / Alpha Low Vol 30 factor-index numbers. These are consistent with the
literature as I know it, but each should be pulled to primary source before it informs a
real capital decision.

---

## 8. Status of the headline numbers (added after review pushback)

The §1.2 table (Sharpe 1.25 / MaxDD −23.5%) is a **single in-sample run**, not a
walk-forward result. It is a hypothesis awaiting the Phase 4 gauntlet. The gauntlet
(anchored walk-forward OOS-only, Deflated Sharpe against the number of configs tried, PBO
via CSCV, and a σ-estimator stress grid) is being run against this specific 4-sleeve blend
*before* any of these numbers are treated as real. Results land in
`report/output/gauntlet.json` and are summarized back into this document. Until then: the
*shape* of the system is evidence-backed; the *magnitude* is not yet earned.

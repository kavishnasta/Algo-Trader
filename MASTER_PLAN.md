# ProfitMax — MASTER PLAN
### End-to-end rebuild of an unprofitable system into a measured one

**Date:** 2026-08-20
**Status:** Phase 0 complete, Phase 1 in progress
**Rule that governs this document:** every number below is either measured on real
data and cited to the file that produced it, or explicitly labelled as a target.
No number is aspirational-but-unlabelled. That confusion is what produced the
₹11.06L report that could not be reproduced.

---

## 0. Where we actually stand (measured, not claimed)

### What was wrong
| Finding | Evidence |
|---|---|
| Headline report was unreproducible | `full_strategy_report.json` claims 18.4y / 14,271 trades. The parquets it read held **174 bars** (6–12 months). Cache was overwritten 2026-08-13. |
| Old system underperformed an index fund | ~3.2% CAGR vs Nifty 9.65% same window. Best Sharpe 0.31. |
| Best-of-41 selection was worse than noise | With N=41 trials and ~30y data, expected max **pure-noise** Sharpe ≈ √(2·ln 41) × √(1/30) ≈ **0.50**. Best actual = 0.31. |
| No ML existed | No `model.pkl`. 6 distinct `ml_score` values across 740 signals, constant per strategy. `signal_features`: 28 rows, **0** outcomes — `update_outcome()` never called. |
| Live trading lost money | 9 trades, 1 winner, net ≈ −₹2,480. Fees ate 96% of the only winner's gross. |
| KEEP/KILL was advisory only | 3 of 4 strategies that traded live were KILL-rated with **zero** backtest trades. Nothing in the live path reads the report. |
| Live engine was dead | `blocked_cats` NameError at `core/engine.py:237`, introduced 2026-08-13 12:03. Zero signals since. `except Exception` disguised it as "no setups". |

### What has been fixed (verified)
| Fix | File | Verification |
|---|---|---|
| 30-year data foundation | `build_history.py` → `data/history/` | 85 symbols, median **24.1y**, max 30.6y, 81 with ≥15y, manifest + never-shrink guard |
| **Data destroyer killed** | `data/pull_nse_data.py` | Was unconditional `to_parquet`; engine calls it with `period='6mo'`. This is *how* the 18y dataset died. Now never-shrink + atomic. |
| Live engine revived | `core/engine.py` | `blocked_cats`/`blocked_types` now read from `self._regime_dict` |
| Code collision | `strategies/options/weekly_iron_condor.py` | OPT-01 → OPT-04. Verified: 41 strategies, **41 unique codes** |
| Dead strategies revived | `supertrend_pullback.py`, `bb_squeeze_v2.py`, `weekly_iron_condor.py` | `optimal_regimes` used `bull`/`sideways`, a vocabulary the engine never emits → could never fire. Verified: **0 bad regime vocab** |
| Strategy census | `diagnose_truth.py` | 41 registered, **0 broken**, 5 no-setup, 2 timeframe-mismatch |

### The first honest result — `proven_momentum.py`
81 symbols, **2003-07-01 → 2026-08-19 (23.1y)**, net of Indian delivery costs,
survivorship-corrected, no fitted parameters.

| | CAGR | Sharpe | MaxDD | Vol |
|---|---|---|---|---|
| **Momentum (net)** | **24.50%** | **1.21** | **−42.7%** | 20.2% |
| Equal-weight benchmark (same cadence, same costs) | 22.90% | 1.14 | −57.2% | 20.2% |

- **Robustness:** Sharpe **1.08 – 1.24** across all 9 configs. Tight band = real effect.
- **Skill component:** **+1.60 pp/yr** and **−14.5 pp** drawdown. The rest is beta.
- **Cost drag:** 1.62 pp/yr at 812% turnover. Intraday equivalent would be ~37.5 pp/yr.
- **⚠ Momentum has decayed in India:** excess was +14.1pp (2005-10), +6.0pp (2010-15),
  then **−0.2pp (2015-20)** and **−8.3pp (2020-26)**. This is the single most
  important risk in the entire plan and it is not optional to address.
- **Verdict: NOT DEPLOYABLE.** Fails pre-committed gate on MaxDD (−42.7% vs <35%)
  and periods-beaten (3/5 vs ≥4).

---

## 1. Target specification

Set now, before building, so it cannot be moved later.

| Metric | Target | Rationale |
|---|---|---|
| OOS Sharpe | **0.8 – 1.2** | Best public multi-decade records (Winton, AQR) run 0.4–0.8. Above 1.5 on a backtest = bug. |
| CAGR | **16 – 22%** net | Benchmark is 22.9% beta; the goal is *comparable return with materially less drawdown*, plus real excess. |
| Max drawdown | **< 30%** | Non-negotiable. −57% is what buy-and-hold already gives you for free. |
| Excess vs EW benchmark | **> 4 pp/yr** | +1.6pp is not worth the operational risk of running a system. |
| Cost drag | **< 4 pp/yr** | Forces low turnover. Hard-blocks intraday. |
| Periods beaten | **≥ 4 of 5** | Consistency, not one lucky decade. |
| Live-vs-backtest tracking | within **±30%** of expected Sharpe over 6m | Auto-de-gear trigger. |

**Explicitly rejected as a goal:** "100% sure shot." No system in history has it.
If a backtest shows Sharpe > 2 on Indian equities, the correct response is to hunt
for the bug — we already found two of mine this week that way.

---

## 2. Architecture — end to end

Six layers. Each answers a **different question** from a **different information
source**. That is what makes stacking them legitimate confirmation rather than
one signal counted six times.

```
┌─ L0  TRADABILITY ───────────────────────────────────────────────┐
│  Can we afford to trade this at all?                            │
│  turnover, spread, price floor, expected cost vs expected edge   │
│  → data/quality_guard.py + backtest/india_fees.py  (both KEEP)   │
└──────────────────────────────────────────────────────────────────┘
                              ↓  ~81 → ~65 tradable names
┌─ L1  REGIME ─────────────────────────────────────────────────────┐
│  How much risk should the PORTFOLIO carry today?                 │
│  index vs 200DMA, realized-vol percentile, breadth, VIX          │
│  ONE decision/day. Scales gross exposure. Never vetoes a name.    │
│  → core/regime_detector.py (consolidate the duplicate)           │
└──────────────────────────────────────────────────────────────────┘
                              ↓  gross 0.35 – 1.0
┌─ L2  SELECTION  ← THE ALPHA LIVES HERE ──────────────────────────┐
│  WHICH names?  Grade-A evidence only.                            │
│  12-1 momentum + 52wk-high proximity  (measured: Sharpe 1.21)     │
│  + quality overlay, + PEAD event tilt                            │
│  → proven_momentum.py  (the new core)                            │
└──────────────────────────────────────────────────────────────────┘
                              ↓  top 10-15 names, monthly
┌─ L3  TIMING & STOPS  ← YOUR PATTERN TAXONOMY LIVES HERE ─────────┐
│  WHEN to enter, WHERE does the stop go?                          │
│  All 7 families as ~60 CONTINUOUS features, weights fitted OOS.   │
│  Not entry triggers. Swing lows are where other people's stops    │
│  sit — that makes them good stop locations, not good predictors.  │
│  → features/price_action.py  (TO BUILD)                          │
└──────────────────────────────────────────────────────────────────┘
                              ↓  entry price, stop price
┌─ L4  SIZING & RISK  ← LARGEST SHARPE GAIN PER LINE OF CODE ──────┐
│  HOW MUCH?  Vol targeting (Moreira & Muir 2017), correlation cap, │
│  sector cap, portfolio vol budget, drawdown de-gearing, cooldown  │
│  → risk/sizer.py  (REWRITE — delete hardcoded STRAT_RISK)        │
└──────────────────────────────────────────────────────────────────┘
                              ↓  quantities
┌─ L5  EXECUTION & MONITORING ─────────────────────────────────────┐
│  Fill, log, and KILL when live diverges from backtest.           │
│  → core/engine.py, execution/, api/main.py                       │
└──────────────────────────────────────────────────────────────────┘
```

**Orthogonality is enforced, not assumed.** Compute the correlation matrix between
layer scores every run. Any pair with |ρ| > 0.5 means one of them is redundant and
must be dropped. Stacking RSI + MACD + Stochastic fails this test by construction
(they correlate 0.7–0.95) — that is why the old system's confirmations were fake.

---

## 3. The existing system: keep / rewrite / delete

### KEEP — genuinely good work, do not touch
| File | Why |
|---|---|
| `backtest/india_fees.py` | Zerodha-exact 4-segment fee model. Best file in the repo. |
| `backtest/engine.py` | Gap-aware fills (`min(sl_price, low[i])`) — correctly pessimistic. |
| `backtest/walk_forward.py:318` `_compute_verdict()` | Rigorous gate already exists: KEEP needs OOS CAGR>8% **and** WFE>0.40 **and** Sharpe>0.5. **It has never been run for a headline report.** |
| `data/quality_guard.py` | Verified: drops 0 of 48 on clean data. Works. |
| `strategies/registry.py` | Clean plugin auto-discovery. |
| `dashboard-next/` | Fully typed client, correct Indian Cr/L formatting. |
| `build_history.py`, `diagnose_truth.py`, `proven_momentum.py` | New foundation. |

### REWRITE
| File | Problem | Fix |
|---|---|---|
| `scripts/run_wf.py` | Calls a *weaker* function than `_compute_verdict()`; `except Exception: pass` swallows every failure; JSON written with no flush → the 88-byte truncated file | Call the rigorous path, typed exceptions, atomic write |
| `risk/sizer.py` | `STRAT_RISK` hardcodes in-sample P&L from the **destroyed** dataset as a live prior. Circular. Also ignores `settings.RISK_PCT`, and has a dead `ml_score >= 0.80` branch | Delete the table. Vol-targeted sizing. Read settings. |
| `ml/signal_scorer.py` | `STRATEGY_BASE_RATES` same circularity. `features.get(fn, 0.0)` silently zero-fills missing features | Delete table. **Hard assert** on missing features. |
| `core/regime_detector.py` + `ml/regime_detector.py` | Two implementations | Consolidate to one |
| `api/main.py` | **70 routes, zero auth**, incl. `/api/trading/start` and `/api/broker/credentials`. `allow_origins=["*"]` **with** `allow_credentials=True`. `/api/regime` defined twice (line 891 dead) | Add auth. Fix CORS. Delete dead route. |

### DELETE or DEMOTE TO FEATURES
| What | Why |
|---|---|
| `strategies/pa/*` (all 6) | Layer-3 tools masquerading as Layer-2 alpha. PA-01 WFE = **0.025** — 97.5% curve fit. Their logic survives as features in `features/price_action.py`. |
| `OPT-02 NiftyShortStraddle` (1,147 signals), `OPT-03 BankNiftyStrangle` (1,084) | **Index-option strategies run on 48 individual equities.** The two largest signal generators in the system and structurally meaningless. |
| `HY-11`/`HY-11S` ORB | `timeframe="1d"` but `timeframe_required="15m"`. 373 signals computed on the wrong timeframe. |
| 34 remaining strategies | Must pass Phase 1's honest gate or be deleted. Expect almost all to die — best-of-41 noise Sharpe is 0.50 and the best actual was 0.31. |

---

## 4. Where your pattern taxonomy fits — and how it gets decided

**The principle:** don't build 60 pattern *strategies*. Build 60 pattern
**features**, encode them **continuously**, and let 23 years of data assign the
weights. This converts every unvalidated belief into a measured quantity.

Continuous beats boolean because booleans throw away magnitude — and one good
encoding subsumes a whole family:

| Encoding | Subsumes |
|---|---|
| `close_pos_in_range = (C−L)/(H−L)` | Doji, Hammer, Inverted Hammer, Shooting Star, Hanging Man, Marubozu direction, Spinning Top |
| `body_over_atr = \|C−O\|/ATR` | Marubozu vs Doji vs Spinning Top |
| `engulf_ratio = signed body_t / body_{t−1}` | Bullish/Bearish Engulfing, Harami, Harami Cross |
| `range_position = (C−swing_low)/(swing_high−swing_low)` | **"Premium/Discount zones"** in one number |
| `sweep_flag` = exceeded swing extreme then closed back inside within k bars | **"Liquidity sweep"** — the one SMC concept with real academic support (Osler 2003) |
| `retrace_pct = (swing_high−C)/(swing_high−swing_low)` | **The Fibonacci test** (see below) |

### The honest test for the unproven families
Do **not** hardcode 0.618. Encode the *actual* retracement depth continuously,
then bucket forward returns by decile of `retrace_pct`. If the Fibonacci thesis is
true, there is a visible bump at 0.382 and 0.618. If the curve is flat, Fibonacci
adds nothing — and we will **know**, on 23 years of Indian data, instead of
believing or dismissing it.

Same design for harmonics: detect every XABCD swing sequence, record the actual
B and D ratios as continuous features, and test whether forward returns depend on
proximity to the Gartley / Bat / Butterfly / Crab bands. If they don't, harmonics
add nothing beyond "there was a pullback in a trend" — which is Grade-A momentum
in a costume.

### Prior expectations, recorded now so we cannot rationalise later
| Family | Published evidence | Prediction |
|---|---|---|
| HH/HL/LH/LL, BOS, CHoCH | **A** (this *is* time-series momentum) | Will carry signal |
| Liquidity sweep, equal highs/lows, S/R, gaps/FVG, premium/discount | **B** (Osler 2003; gap literature) | Small but real |
| Chart patterns (H&S, double top, triangles) | **C** (Lo/Mamaysky/Wang 2000 — statistically detectable, **never shown profitable net of costs**) | Marginal |
| Candlestick patterns | **D** (Marshall/Young/Rose 2006; Marshall/Young/Cahan 2008 on *Japanese* equities; Horton 2009 — all negative) | Near zero |
| Harmonics, Fibonacci levels | **F** (no peer-reviewed evidence; ratio bands unfalsifiable) | Zero |
| Oscillators (RSI/MACD/Stoch/CCI/%R) | Deterministic functions of price | Keep RSI only; rest are 0.7–0.95 correlated duplicates |

**Whatever the data says overrides the table above.** The table exists so that if
candlesticks *do* show signal, we know it's a surprise worth double-checking
rather than a confirmation we went looking for.

---

## 5. Build phases with gates

A phase does not start until the previous phase's gate passes. If a gate fails,
we stop and fix — we do **not** lower the gate. That discipline is the entire
difference between this plan and the previous system.

### Phase 0 — Measurement foundation ✅ **COMPLETE**
30y data, never-shrink guard, integration bugs fixed, first honest benchmark run.

### Phase 1 — Purge the old strategy set 🔄 **IN PROGRESS**
1. Rewrite `scripts/run_wf.py` to call `_compute_verdict()` properly
2. Add purged/embargoed CV (overlapping labels leak across fold boundaries —
   plain `TimeSeriesSplit` does not fix this)
3. Add Deflated Sharpe with **honest trial count N**, and PBO
4. Add a **Nifty / EW-benchmark row to every report** — the old report showed
   3.2% against a 9.65% index and still said KEEP
5. Run all 41 on the 23-year data. Delete everything that fails.

**Gate:** every report states data range, bar count, N-trials, and the benchmark
it beat or didn't. Expect ≤3 survivors.

### Phase 2 — Fix the momentum core's drawdown
Currently −42.7%, target <30%. **One pre-specified change:** volatility targeting
at 15% (Moreira & Muir 2017). Current code does inverse-vol weighting *across
names*, which is not the same as targeting *portfolio* vol.

**Gate:** MaxDD < 30% with Sharpe ≥ 1.0 retained. Report the result whatever it
is — no iterating until it passes.

### Phase 3 — Add genuinely diversifying return sources
This is the phase that addresses **momentum's decay** (−8.3pp in 2020-26) and the
thin +1.6pp excess. The Winton lesson: edge comes from *diversification*, not
entry precision. 41 correlated equity strategies is not diversification.
- Nifty/BankNifty futures trend (time-series momentum, Grade A)
- Gold, and a bond/duration proxy
- Short-vol sleeve, strictly capacity- and tail-capped
- Cross-sectional **short** leg, if borrow is realistically available

**Gate:** pairwise correlation of sleeve returns < 0.5; combined Sharpe > best
single sleeve; excess vs EW benchmark > 4 pp/yr.

### Phase 4 — Layer 3: the pattern taxonomy, measured
Build `features/price_action.py` (~60 continuous features, all 7 families) and
`test_pattern_edge.py` (rank every feature by Spearman IC against forward 5/10/20d
cross-sectionally-demeaned returns, with hit-rate-by-decile and t-stats).

One canonical `build_features()` shared by train and serve — the train/serve split
is exactly why `signal_scorer.py` currently zero-fills.

**Gate:** the timing layer must add **> 0.1 Sharpe out-of-sample** over Phase 2/3.
If it doesn't, enter at the close and ship the simpler system. Publish the full IC
ranking either way — that table is the definitive answer to "which of these work."

### Phase 5 — Real ML
Nothing until Phases 2–4 produce **500+ real trades**. Then: hard assert on
missing features, wire `update_outcome()` (currently never called), delete
`STRATEGY_BASE_RATES`, keep the existing OOS-Sharpe ship guard and Platt
calibration (both already correct).

**Gate:** OOS Brier score beats the base rate. Otherwise ship without ML.

### Phase 6 — Deployment ladder
Paper 3 months → ₹50k live 3 months → scale only while live tracks backtest.
`core/engine.py` must **enforce** the KEEP/KILL list — today it is advisory and
the worst live loss came from a KILL-rated strategy.

**Gate:** live Sharpe within ±30% of backtest over 6 months. Auto-de-gear on
breach, no human discretion.

---

## 6. Kill rules (write these before deploying, not after losing money)

| Trigger | Action |
|---|---|
| Drawdown > 20% | Halve gross exposure |
| Drawdown > 30% | Flat, full review |
| Live 6m Sharpe < 0.3× backtest | De-gear to 25% |
| Any strategy: 3 consecutive months worse than its 5th-percentile backtest month | Suspend that strategy |
| Data manifest shows a shrunk cache | **Block all trading** until resolved |
| Feature missing at serve time | Raise, do not zero-fill, do not trade |

---

## 7. Honest expectation

**Sharpe 0.8–1.2, CAGR 16–22%, max drawdown under 30%, with 1–2 year stretches of
underperforming the index.** That is what the best public multi-decade records look
like, and it is a genuinely good outcome.

**The outcome we must be willing to accept:** if Phases 2–4 cannot beat the
equal-weight benchmark by more than ~4 pp/yr net of costs, the correct answer is a
low-cost index position with a volatility overlay — not a more complex system.
That is a legitimate result, not a failure, and refusing to accept it is precisely
how the previous system ended up with 41 strategies and a −₹2,480 live P&L.

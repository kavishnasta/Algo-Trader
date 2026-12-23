# ProfitMax — Complete Strategy Catalog

Every strategy the system has ever contained: **41 legacy codes** (29 files, 7 families) + the **cross-sectional momentum core**. All 41 were run through honest walk-forward validation in Phase 1 → **0 survivors** (all `KILL` or structurally un-testable). The momentum core is separate, is *not* registry-discovered, and survives as a Phase-2 *candidate* (not proven). This file records what each one actually does, from reading the source in `strategies/_quarantine/`.

## Five cross-cutting facts (true of almost all 41)

1. **All entries are `shift(1)`** — a signal computed on bar *t* trades on bar *t+1*. So there is no same-bar-close lookahead in the entries themselves. (Good.)
2. **Two code paths that disagree.** The *vectorized* `generate_signals()` used by the backtest almost always exits on **indicator crossovers with NO stop/target**; the *live* `generate_signal()` uses **ATR-based SL/TP brackets**. What was validated is not exactly what would trade live.
3. **Several are broken or stubs** — they produce zero or impossible signals: `IND-ORB` (entry `Close > High` is mathematically impossible), `OPT-01`/`OPT-04`/`OPT01` (vectorized path is a no-op / returns None), `HY-14F` (0 trades in 23y).
4. **Two have lookahead bias in their own signal** — `FACTOR-01` (uses full-sample quantiles as the gate) and `IN-06`/`IN-06S` (swing detection with `center=True` peeks 5 bars into the future). Both bias results *upward* — and both were still KILLED.
5. **The "pairs" strategies don't trade pairs** — `FACTOR-02`/`-02S` use a single stock's deviation from its own 60-day mean as a proxy spread; no second leg is traded in the backtest.

Verdict legend: **KILL** = validated and failed the OOS gate (numbers shown are OOS: Sharpe / CAGR / trades). **EXCL-15m** = excluded, needs intraday bars the system doesn't have. **STRUCT** = structurally invalid (index-option logic on single equities, or wrong timeframe). **STUB/BROKEN** = no working signal.

---

## Family 1 — CORE (trend / breakout) · 6 codes, all KILL

**CORE-01 — Trend Pullback** · `KILL: Sharpe −0.76, CAGR −7.94%, 12,243 trades`
- Idea: buy a quiet pullback into the EMA20 while EMA20>EMA50 uptrend holds.
- Entry: EMA20>EMA50 AND Low ≤ EMA20+0.5·ATR while Close>EMA20 AND RSI14 in [38,55] AND Vol_Ratio<1.2.
- Exit: backtest — Close<EMA50 or RSI>75 (no stop); live — SL entry−1.5·ATR / TP +2.5·ATR.

**CORE-01S — Short Pullback** · `KILL: Sharpe −0.96, CAGR −9.27%, 9,484 trades`
- Mirror of CORE-01: short a low-volume rally to EMA20 in an EMA20<EMA50 downtrend. RSI14 in [45,62]. Exit Close>EMA50 or RSI<25.

**CORE-01v4 — Supertrend Pullback** · `KILL: Sharpe −0.35, CAGR −2.65%, 5,688 trades`
- The most complete strategy in the set (real scale-out logic). Entry: Supertrend(10,3) bullish two bars, EMA20>EMA50 rising, pullback to EMA20·1.015, next-bar confirmation, ADX>20.
- Exit: SL at pullback low−0.2·ATR (clamped 0.5–3·ATR); scale half at 2R + move stop to breakeven, full exit at 4R; also Supertrend flip or 35-bar time stop.

**CORE-02 — Turtle Breakout Long** · `KILL: Sharpe −0.38, CAGR −4.0%, 9,105 trades`
- Turtle System-1: long on a 20-day-high breakout, Close>EMA50, volume>20d-avg, ADX>20. Exit: 2·ATR trailing stop or 10-day-low break.

**CORE-02S — Turtle Breakout Short** · `KILL: Sharpe −0.62, CAGR −6.23%, 6,058 trades`
- Mirror: short a 20-day-low breakdown, Close<EMA50. Exit: 2·ATR trailing stop or 10-day-high break.

**CORE-05 — Momentum Continuation** · `KILL: Sharpe −0.45, CAGR −5.14%, 9,303 trades`
- Ride an established trend: EMA20>EMA50>EMA200 stacked AND ADX>25 AND two consecutive higher-highs & higher-lows AND RSI14 in [50,72]. Exit: Close<EMA50 or ADX<18 or RSI>80 (live: SL 1.5·ATR / TP 3·ATR).

---

## Family 2 — FACTOR (cross-sectional / stat-arb) · 4 codes, all KILL

**FACTOR-01 — Cross-Sectional Momentum** · `KILL: Sharpe −0.61, CAGR −8.28%, 7,946 trades`
- Idea: Jegadeesh-Titman — buy top-quintile 6-month (skip 1-month) return names.
- Entry: momentum = pct_change(126).shift(21); long when > 80th percentile. Exit: < 50th percentile.
- ⚠️ Uses **full-sample quantiles** as the per-bar gate → lookahead bias (still failed).

**FACTOR-01v2 — Monthly Momentum** · `KILL: Sharpe −0.13, CAGR −1.27%, 2,132 trades`
- Rebuild of FACTOR-01 to stop overtrading: monthly rebalance, 6m return>15%, gated by regime (Nifty>200-EMA AND VIX≤22). Top-8, max 2/sector. Emergency exit if Nifty >3% below its 200-EMA. Downloads ^NSEI/^INDIAVIX live.

**FACTOR-02 — Pairs Cointegration Long** · `KILL: Sharpe −0.21, CAGR −5.38%, 6,137 trades`
- Mean-reversion long: z = (logClose − 60d mean)/60d std; long when z<−2.0. Exit z>−0.5 (reverted) or z<−3.5 (blowout). ⚠️ Trades a single-stock proxy, not an actual pair.

**FACTOR-02S — Pairs Cointegration Short** · `KILL: Sharpe −0.54, CAGR −8.47%, 7,834 trades`
- Mirror: short when z>2.0. Exit z<0.5 or z>3.5. Same single-stock-proxy caveat.

---

## Family 3 — HYBRID (multi-signal) · 8 codes

**HY-10 — VWAP + RSI + Vol** · `EXCL-15m` — buy a fresh Close>VWMA20 cross with RSI14>50 and Vol_Ratio>1.5. Exit Close<VWMA20 or RSI<40.

**HY-11 — ORB Long** · `STRUCT (declares 15m)` — daily proxy of opening-range breakout: bullish bar breaks Open+0.38·ATR, vol>1.5×, EMA20 rising, |gap|<2%, Close>EMA20.

**HY-11S — ORB Short** · `STRUCT (declares 15m)` — mirror: break Open−0.38·ATR, EMA20 falling.

**HY-12 — EMA Pullback Long** · `KILL: Sharpe −0.42, CAGR −3.32%, 5,411 trades`
- EMA21>EMA50>EMA200 stack, dip tags EMA21+0.5·ATR closing above, RSI14 in [38,55], Vol_Ratio<1.2, MACD histogram rising. Exit Close<EMA50 or RSI>75.

**HY-12S — EMA Pullback Short** · `KILL: Sharpe −0.64, CAGR −6.08%, 5,629 trades`
- Inverse stack; rally tags EMA21−0.5·ATR closing below; RSI14 in [45,62]. (Omits the MACD filter the long side has.)

**HY-14 — Gap And Go Long** · `KILL: Sharpe −0.44, CAGR −2.44%, 2,826 trades`
- Gap-up 0.5–2% + bullish follow-through + Close>prev-High + vol>1.8× + EMA20>EMA50. Exit Close<Open or Close<EMA20.

**HY-14S — Gap And Go Short** · `KILL: Sharpe −0.18, CAGR −0.91%, 726 trades`
- Mirror: gap-down 0.5–2%, Close<prev-Low, EMA20<EMA50.

**HY-14F — Gap Fill Long** · `KILL: 0 trades in 23 years`
- Contrarian: fade a 1–3% gap-down inside an uptrend (Close>EMA50), expecting the gap to fill. Never triggered in the backtest.

---

## Family 4 — INDICATOR (single-indicator) · 8 codes

**IN-06 — RSI Divergence Bull** · `KILL: Sharpe 0.10, CAGR +0.61%, 795 trades` *(the "best" of all 41 — still below the 0.62 noise hurdle)*
- Price lower-low while RSI14 higher-low, RSI<45, Vol_Ratio>1.0. Exit RSI>65 or a >3% single-bar drop. ⚠️ Swing detection uses `center=True` → lookahead bias.

**IN-06S — RSI Divergence Bear** · `KILL: Sharpe 0.10, CAGR +0.61%, 1,570 trades`
- Mirror: price higher-high while RSI lower-high, RSI>55. Same lookahead caveat.

**IN-07 — Supertrend + ADX** · `EXCL-15m` — long on Supertrend bullish flip + ADX>25 + Vol_Ratio>1.2. Exit on Supertrend flip or ADX<20.

**IN-08 — BB Reversion Long** · `KILL: Sharpe −0.01, CAGR −0.13%, 131 trades`
- Pierce below lower Bollinger yesterday, reclaim today, RSI<35, ADX<30 (range only). Exit Close≥BB-mid or RSI>55.

**IN-08S — BB Reversion Short** · `KILL: Sharpe −0.07, CAGR −0.43%, 360 trades`
- Mirror: pierce+reclaim upper band, RSI>65, ADX<30. Exit Close≤BB-mid or RSI<45.

**IN-09 — Connors RSI2 Long** · `KILL: Sharpe −0.03, CAGR −0.34%, 647 trades`
- Connors mean-reversion: Close>SMA200 & >EMA50, RSI(2)<10, ConnorsRSI<15, down day. Exit RSI(2)>70 or 5-bar time stop. (Complete, well-formed logic.)

**IN-09S — Connors RSI2 Short** · `KILL: Sharpe −0.04, CAGR −0.35%, 414 trades`
- Mirror: Close<SMA200 & <EMA50, RSI(2)>90, ConnorsRSI>85, up day.

**IND-ORB — ORB Breakout** · `EXCL-15m + BROKEN` — intended opening-range breakout, but as coded the "range" is the current bar's own High/Low, so entry `Close > bar-High` is impossible → **never fires**. Only the long side is implemented.

---

## Family 5 — OPTIONS · 5 codes (all STRUCT / STUB — index-option logic, never validatable on equities)

**OPT-01 — Intraday Short Straddle** · `EXCL` — vectorized path is a no-op; live path sells only on the 9:20 bar with ±2.5%-of-spot proxy stops. No strike/credit logic.

**OPT-02 — Nifty Short Straddle** · `STRUCT` — genuinely implemented signal: sell when realized-range/implied-range<1.0 AND ADX<28. Credit via a rough Black-Scholes approx; 50%-of-credit target, 1.5× combined stop. Only valid on the Nifty index.

**OPT-03 — BankNifty Strangle** · `STRUCT` — like OPT-02 but stricter (ratio<0.9, ADX<30); sells ~1σ OTM strangle + 2σ protective wings (iron condor). Only valid on BankNifty.

**OPT-04 — Weekly Iron Condor** · `EXCL + STUB` — both signal methods non-functional (all-False / None); the strike-selection helpers exist but are never called.

**OPT01 — Iron Condor (stub)** · `DEAD CODE` — abstract class, no signal implementation, never registered, never one of the 41 validated. Pure placeholder.

---

## Family 6 — PRICE ACTION (candlestick / level) · 10 codes

**PA-01 — Pinbar Volume** · `KILL: Sharpe −0.19, CAGR −1.36%, 1,456 trades`
- Bullish pinbar (lower shadow>2× body) within 3% of 20-day low, Vol_Ratio>1.5, RSI<40. Exit RSI>60 or Close<prev-Low (live: SL prev-Low−0.2·ATR, TP +3·ATR).

**PA-01S — Short Pinbar Volume** · `KILL: Sharpe −0.48, CAGR −3.18%, 2,742 trades`
- Mirror: bearish pinbar at 20-day high, RSI>60.

**PA-02 — Volume Breakout** · `EXCL-15m` — Close>prev 20-day high + Vol_Ratio>2.0 + ATR%>0.3. Exit first Close<EMA20.

**PA-02S — Volume Breakdown** · `KILL: Sharpe −0.43, CAGR −2.96%, 2,238 trades`
- Mirror: Close<prev 20-day low + vol>2× + ATR%>0.3. Exit first Close>EMA20.

**PA-03 — Inside Bar Breakout** · `KILL: Sharpe −0.32, CAGR −2.16%, 3,046 trades`
- Inside bar then Close>mother-bar high, Vol_Ratio>1.3, ADX>20. Exit Close<EMA20 (live: 2.5R target).

**PA-03S — Inside Bar Breakdown** · `KILL: Sharpe −0.38, CAGR −2.10%, 1,797 trades`
- Mirror: Close<mother-bar low.

**PA-04 — Three White Soldiers** · `KILL: Sharpe −0.02, CAGR −0.08%, 111 trades`
- Three rising candles closing near highs, escalating volume, Close>EMA50, RSI 45–70. Exit Close<EMA20 or RSI>78.

**PA-04S — Three Black Crows** · `KILL: Sharpe −0.06, CAGR −0.27%, 228 trades`
- Mirror: three falling candles, Close<EMA50, RSI 30–55.

**PA-05 — Support Bounce** · `KILL: Sharpe −0.53, CAGR −5.39%, 5,543 trades`
- Bounce off 20-day support (Low within ±1%), bullish candle, RSI<45. Exit BB-mid touch / RSI>65 / Close<20d-low.

**PA-05S — Resistance Rejection** · `KILL: Sharpe −1.01, CAGR −10.26%, 9,818 trades` *(the single worst of all 41)*
- Mirror: rejection off 20-day resistance, bearish candle, RSI>55.

---

## Family 7 — VOLATILITY · 1 code, KILL

**VOL-01v2 — BB Squeeze V2** · `KILL: Sharpe −0.01, CAGR −0.05%, 75 trades`
- TTM-style squeeze breakout: Bollinger fully inside Keltner ≥4 bars + BB-width percentile<30, then Close breaks the upper band on vol>1.5×50d-avg, with RSI/MACD/ADX/weekly-EMA/52w-high confirmations. SL min(prev-low, entry−1.2·ATR), TP +3.5·ATR. ⚠️ A double-`shift(1)` misaligns the recorded entry price with the actual execution bar.

---

## The one that isn't one of the 41 — the alpha core

**`proven_momentum.py` — Cross-Sectional Momentum Core (L2)** · `NOT DEPLOYABLE (own verdict)`
- Idea: own the strongest relative-strength names in the universe, monthly.
- Signal: z-score(12-1 momentum) + z-score(52-week-high proximity), summed 1:1 → **top 10** names.
- Execution: monthly rebalance, **inverse-volatility weighted**, **200-day trend regime overlay** (gross 1.0 in uptrend, 0.35 otherwise), double-lagged (no lookahead).
- Costs: 16 bps/side on turnover.
- Result: net **Sharpe 1.21, CAGR 24.5%, MaxDD −42.7%** over 23 years.
- **Why NOT DEPLOYABLE:** MaxDD −42.7% (gate <35%); beat the equal-weight benchmark in only 3 of 5 five-year periods (gate ≥4); excess over an equal-weight basket of the *same* names is only +1.60 pp/yr (~93% shared beta), and has been **negative for the last decade**. The 1.21 Sharpe is additionally **survivorship-inflated** (end-of-sample universe). This is the Phase-2 starting point, not a finished edge.

---

## Verdict summary

| Family | Codes | KILL | Excluded/Structural | Stub/Broken |
|---|---|---|---|---|
| CORE | 6 | 6 | 0 | 0 |
| FACTOR | 4 | 4 | 0 | 0 |
| HYBRID | 8 | 5 | 3 (HY-10, HY-11, HY-11S) | (HY-14F: 0 trades) |
| INDICATOR | 8 | 5 | 2 (IN-07, IND-ORB) | (IND-ORB broken) |
| OPTIONS | 5 | 0 | 4 | 1 (OPT01) |
| PRICE ACTION | 10 | 9 | 1 (PA-02) | 0 |
| VOLATILITY | 1 | 1 | 0 | 0 |
| **Total (41)** | **41** | **31 KILL** | **10 excluded/structural** | — |

**Best single result across all 41:** IN-06 RSI Divergence, OOS Sharpe **0.10** — versus a best-of-31-noise hurdle of **0.62**. Deflated Sharpe of the whole set: **0.042**. Nothing beat the equal-weight benchmark (Sharpe 1.01) or even Nifty buy-and-hold (0.55).

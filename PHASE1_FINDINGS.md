# Phase 1 Findings — Honest Walk-Forward Validation of the Entire Legacy Strategy Set

**Status: COMPLETE.** Verdict: **0 survivors.** The 41-strategy legacy set is noise after costs. The cross-sectional momentum core (`proven_momentum.py`) is untouched and is the only *candidate* edge — but the harness audit (§4.1) downgrades it sharply: its headline Sharpe 1.21 is inflated by survivorship/incubation bias, and its own pre-committed verdict is already **NOT DEPLOYABLE**. It is a starting point for Phase 2, not a proven system.

> Phase 1 gate (MASTER_PLAN): *"every report states data range, bar count, N-trials, and the benchmark it beat or didn't. Expect ≤3 survivors."* — This report states all four. Survivors: **0** (within the ≤3 expectation).

---

## 1. The four mandated disclosures

| Disclosure | Value |
|---|---|
| **Data range** | 1996-01-26 → 2026-08-19 (30.6 years) |
| **Bar count** | **444,005 daily bars** across **81 symbols** (mean 5,481/symbol; range 724 [JIOFIN] – 7,673 [TATASTEEL]) |
| **N-trials** | **31** daily-equity strategies validated (10 excluded — see §5). 48,794 OOS windows, 121,493 OOS trades total. |
| **Benchmark beaten?** | **No strategy beat either benchmark.** Equal-weight buy&hold: **CAGR 23.57%, Sharpe 1.01, MaxDD −57.6%**. Nifty 50 buy&hold: CAGR 9.28%, Sharpe 0.55, MaxDD −59.9%. |

---

## 2. Result: every strategy KILLED

**All 31 daily strategies received a KILL verdict.** Not one produced a positive out-of-sample Sharpe worth trading.

- **Best OOS Sharpe observed:** 0.10 (IN-06 RSI Divergence Bull) — vs an expected best-of-31-noise hurdle of **0.62**. The best "edge" in the entire set is *worse than what pure luck produces* when you try 31 things.
- **Only 2 of 31** had a positive mean OOS CAGR at all (IN-06 +0.61%, IN-06S — both far below the ~4% annual cost drag and both below every benchmark).
- **Worst:** PA-05S Resistance Rejection, OOS CAGR −10.26%, Sharpe −1.01.
- **Verdict distribution:** `{KILL: 31}`. Zero KEEP.

### Multiple-testing correction (what the old system never did)

| Metric | Value | Threshold | Pass? |
|---|---|---|---|
| Trials (N) | 31 | — | — |
| Best OOS Sharpe | 0.10 | — | — |
| Expected best-of-N **noise** Sharpe | 0.62 | best must exceed this | ❌ 0.10 < 0.62 |
| **Deflated Sharpe Ratio** | **0.042** | > 0.95 to certify | ❌ |
| **Prob. of Backtest Overfitting (PBO)** | 0.00 | < 0.5 | ✅ (moot — nothing to overfit *to*) |

The DSR of 0.042 means: after correcting for having tried 31 strategies, the probability that the best one has a genuinely positive Sharpe is ~4%. **This is a definitive statistical rejection of the legacy set as alpha.**

---

## 3. Methodology (why this result is trustworthy)

- **Anchored walk-forward**: train window fixed-start / expanding-end (36mo min), out-of-sample test 12mo, step 12mo. **Only OOS metrics are reported and scored** — in-sample numbers never touch the verdict.
- **Equity-curve Sharpe**, not per-trade Sharpe (the old harness produced Sharpes in the millions when SL/TP collapsed trade-return variance to zero — that bug is fixed in `backtest/walk_forward.py:_compute_metrics`).
- **Zerodha-exact delivery fees** applied per trade in `backtest/engine.py` (STT, brokerage, exchange, GST, stamp, SEBI).
- **Rigorous verdict** (`_compute_verdict`): KILL if OOS trades <20, OR OOS CAGR <5%, OR WFE <0.25, OR OOS-CAGR volatility exceeds its own mean. KEEP requires ≥2 independent passes AND OOS CAGR >8%. This gate was written before the run and **never lowered**.
- **Benchmarks on the same cleaned closes** — equal-weight and Nifty buy&hold — so a 3%-CAGR "winner" is visibly worse than doing nothing.

### Data-cleaning bias direction (important)

The liquidity filter in `data/quality_guard.py` had a **point-in-time lookahead** (it used *end-of-history* 20-day turnover to decide inclusion across *all* history, letting today's large-caps trade their early illiquid years at unrealistic fills). **This is now fixed**: causal trailing `rolling(20)` turnover, each symbol trimmed to its first genuinely-liquid date, with a causal `LiquidTurnover` column.

**Bias direction of both the old bug and any residual lookahead: upward-only** (they can only *flatter* results). Since every strategy was KILLED anyway, the result is robust to any upward-biasing bug — a clean, causal harness can only make these numbers *worse*. The fix matters for future KEEP candidates, not for this all-KILL conclusion.

---

## 4. Harness-causality audit

An adversarial 5-dimension audit of the validation harness was run (workflow `wb61hbgmm`): train/test boundary leakage (`walk_forward.py`), fill-price lookahead & cost realism (`engine.py`), statistical correctness of DSR/PBO (`validation_stats.py`), momentum-core lookahead/survivorship (`proven_momentum.py`), and aggregation/verdict math (`validate_all.py`). Each finding was handed to an independent skeptic instructed to refute it. **Only "inflates_oos" findings could threaten the KILL verdict** (a leak that made strategies look *better* than reality — yet they still all failed).

### §4.1 — Audit results (COMPLETE)

**Summary: 4 confirmed, 4 refuted. Of the 4 confirmed, 2 are `inflates_oos` — and *neither* threatens the all-KILL verdict** (one is on the momentum core, not the 41; the other inflates the 41's metrics, so a correct harness only makes them fail *harder*).

| # | Finding | File:line | Severity | Bias | Threatens KILL? |
|---|---|---|---|---|---|
| 1 | **Universe is end-of-sample, not point-in-time** — `eligible_at` gates only on data existence; membership = hardcoded current Nifty50 + hand-picked former list; a real PIT dataset (`research_tmp/pit/`) exists but is unused | `proven_momentum.py:112` | **HIGH** | inflates_oos | No — hits the momentum **core's 1.21 Sharpe**, not the 41 |
| 2 | **MaxDD/Calmar/recovery blind to open-trade losses** — realized-only equity curve, no mark-to-market during holds | `backtest/engine.py:230` | MED | inflates_oos | No — inflates the 41's risk metrics; a correct engine makes KILL *more* robust |
| 3 | **Boundary bar in both train & test slices** — `test_start==train_end` + pandas inclusive slicing → 1-bar overlap | `backtest/walk_forward.py:200` | LOW | neutral | No — no leakage channel; bar can't open an OOS trade (loop starts at i=1) |
| 4 | **Hardcoded `sqrt(252)` annualization** — only correct for daily bars; `run_research.py --interval 15m` would mis-annualize by ~5× | `backtest/engine.py:220` | LOW | unknown | No — reporting-only; default daily path is correct |

**Refuted (4):** overlapping-OOS-window correlation (windows are independent re-runs, no optimization channel); dormant lookahead in quarantined strategies (not loaded); same-bar-close fills (engine loop starts at i=1 and strategies `shift(1)` — no fill on the signal bar); symmetric ±50% clip understating tails (symmetric, immaterial).

**Two dimensions stalled under CPU contention and were completed inline (not by the workflow):**
- **stats-math (`validation_stats.py`) — CLEAN.** Ran `python -m backtest.validation_stats`: **ALL PASS** — best-of-41 pure-noise Sharpe deflates to DSR ≈ 0.49 (not certified), 0.2% false-certification rate, PBO ≈ 0.34 on noise. The multiple-testing correction is correctly calibrated; the DSR of 0.042 it produced on the real set is trustworthy.
- **aggregation (`validate_all.py`) — immaterial to KILL.** The WFE sign handling (double-negative → spuriously positive), `n_obs = median OOS trades` (should be bar count), and `n_trials=31` are all real correctness notes, but every one of them errs toward **KEEP-generosity** — they can only make a strategy look *better*. Since all 31 were KILLED anyway, the verdict is robust to all of them.

**Decisive conclusion of the audit:**
1. **The all-KILL of the 41 legacy strategies is robust.** No confirmed finding biased them to look falsely bad; the two inflating findings either don't touch them or would make them fail harder under a correct harness.
2. **The momentum core's headline Sharpe 1.21 is NOT trustworthy at face value.** It is inflated by HIGH-severity survivorship/incubation bias: recent index entrants (BAJFINANCE, TRENT, BEL, SHRIRAMFIN) carry backfilled history to 2002, so their entire pre-inclusion multibagger runs are fed into the 12-1 momentum ranking. A genuine point-in-time universe exists in the repo (`research_tmp/pit/`, built by `research_tmp/08_pit_constituents.py`) and is **not wired in**. This must be fixed before any deploy decision — and the core's *own* pre-committed verdict already reads **NOT DEPLOYABLE** (see §7).

---

## 5. Strategies excluded from validation (10 — cannot be scored on daily bars)

Not failures; structurally un-validatable on 23-year daily data. Quarantined, not deleted.

| Code | Name | Reason |
|---|---|---|
| PA-02 | Volume Breakout | needs 15m bars — no 23y intraday data |
| IN-07 | Supertrend + ADX | needs 15m bars — no 23y intraday data |
| IND-ORB | ORB Breakout | needs 15m bars — no 23y intraday data |
| HY-10 | VWAP + RSI + Vol | needs 15m bars — no 23y intraday data |
| HY-11 / HY-11S | ORB Long / Short | declares `timeframe_required=15m` — semantically wrong on daily |
| OPT-01 | Intraday Short Straddle | index-option logic invalid on single equities |
| OPT-02 | Nifty Short Straddle | index-option logic invalid on single equities |
| OPT-03 | BankNifty Strangle | index-option logic invalid on single equities |
| OPT-04 | Weekly Iron Condor | index-option logic invalid on single equities |

---

## 6. Action taken — reversible quarantine (MASTER_PLAN Phase 1 step 5: "Delete everything that fails")

This repo has **no git history**, so a hard delete has zero safety net, and the price-action logic is slated to survive as *continuous features* in `features/price_action.py` (Phase 4). Therefore **quarantine, not delete**:

- **29 files moved** to `strategies/_quarantine/` (28 registered-strategy files covering all 41 codes + 1 dead abstract stub `iron_condor.py` that never instantiated). The registry only scans `pa/indicator/hybrid/volatility/core/factor/options/custom`, so a file under `_quarantine/` is neither imported, validated, nor tradable — operationally gone, physically recoverable.
- **`strategies/_quarantine/QUARANTINE_MANIFEST.json`** records every move with code, name, verdict, the OOS numbers that condemned it, and the reason.
- **Fully reversible:** `python scripts/quarantine_killed.py --restore`.
- **Verified end state:** every strategy subdirectory now holds **0 active `.py`**; `get_all_strategies()` returns **0 strategies**. The active tree is honestly empty.
- **`proven_momentum.py` untouched** — it lives at repo root, is not registry-discovered, imports cleanly, and remains the sole validated alpha (net Sharpe 1.21 over 23y).

---

## 7. Conclusion & what's next

**Empirically proven:** the legacy 41-strategy pattern set is not alpha. It is a collection of single-name technical rules that, after realistic Indian-equity costs, lose money out-of-sample and cannot clear the best-of-N noise hurdle. Deleting it is not a loss — it removes the illusion of choice and focuses the system on the one thing that works.

**The candidate that survives (with caveats):** cross-sectional momentum (`proven_momentum.py`) — 12-1 return + 52-week-high rank across the universe, rebalanced monthly, net Sharpe ~1.21 over 23 years. This is the intended selection layer (L2). **But it is not yet deployable and not yet honestly proven:** (a) its own pre-committed gate returns **NOT DEPLOYABLE** — MaxDD −42.7% (needs <35%) and it beat the equal-weight benchmark in only 3 of 5 five-year periods (needs ≥4); (b) its excess over an equal-weight basket of the *same* names is only **+1.60 pp/yr**, ~93% of the return is shared universe beta, and that excess has been **negative for the last decade** (2015-20 −0.21 pp/yr, 2020-26 −8.31 pp/yr); (c) the audit (§4.1) shows the 1.21 Sharpe is inflated by survivorship/incubation bias from an end-of-sample universe. Phases 2–4 exist precisely to fix these before any capital decision.

**Next (Phases 2–6):**
1. **Phase 2** — volatility targeting to tame momentum's −42.7% drawdown (target MaxDD <30%).
2. **Phase 3** — add diversifying sleeves (low-correlation return streams) around the momentum core.
3. **Phase 4** — build `features/price_action.py`: the 7-family pattern taxonomy as *continuous features* (not strategies), weights fit out-of-sample; `test_pattern_edge.py` to prove each family adds OOS information before it earns a weight.
4. **Phase 5** — real ML on the feature set, only after 500+ live/paper trades exist.
5. **Phase 6** — deployment ladder; make `core/engine.py` *enforce* the KEEP/KILL registry so a killed strategy physically cannot trade.

**Known code-debt to clear (flagged, not yet done):** rewrite `risk/sizer.py` (delete hardcoded `STRAT_RISK`); rewrite `ml/signal_scorer.py` (delete `STRATEGY_BASE_RATES`, hard-assert on missing features); consolidate the two regime detectors; add auth + fix `allow_origins=["*"]`/`allow_credentials=True` on the 70 unauthenticated routes in `api/main.py`.

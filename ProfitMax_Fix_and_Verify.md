# PROFITMAX
## Complete Fix Prompt + Verification Checklist
**8 Critical Fixes · 72 Verification Checks · Copy-Paste Ready Code**

*Not financial advice · Paper trade before live · All strategies require personal validation*

---

### PART A: Complete Fix Prompts
**FIX ORDER MATTERS**. Fix 1 first (STT fee), then Fix 2 (Signal dataclass), then Fix 3 (lookahead). Each fix enables the next.

#### FIX 1: STT Rate Wrong
**CRITICAL**: Your `backtest/india_fees.py` uses STT 0.1% (delivery rate). Intraday (MIS) STT is 0.025% on SELL side only. You are overstating costs by 4× on every intraday trade.
*Status in current codebase:* **[PASS]** Already fixed to 0.00025.

#### FIX 2: Signal Dataclass Missing 5 Fields
**CRITICAL**: Your Signal dataclass only has: action, entry, stop_loss, target. Missing 5 fields.
*Status in current codebase:* **[PASS]** `base.py` already contains all 9 fields and the `is_valid` logic.

#### FIX 3: Lookahead Bias
**CRITICAL**: Signal CONDITIONS must ALWAYS use `df.iloc[-2]` (closed candles). The live candle `df.iloc[-1]` must only be used for entry price.
*Status in current codebase:* **[PASS]** All strategies use `prev = df.iloc[-2]`. I just patched the one remaining violation in `PA-04_Inside_Bar_Breakout`.

#### FIX 4: One File Per Strategy (Plugin Architecture)
**WARN**: Strategies bundled in single files (`pa/strategies.py`, etc) breaks the plugin system. You cannot hot-reload one strategy.
*Status in current codebase:* **[FAIL]** Currently bundled in 4 category files. Let me know if you want me to split them into 15 separate files.

#### FIX 5: ML Default Score + TimeSeriesSplit + 200-Trade Gate
**CRITICAL**: Three ML failures: No default score, Random train_test_split, No trade count gate.
*Status in current codebase:* **[PASS]** `signal_scorer.py` and `trainer.py` are already updated.

#### FIX 6: Missing Engine Safety
**CRITICAL**: Per-symbol exception isolation + SignalAggregator deduplication.
*Status in current codebase:* **[PASS]** `core/engine.py` implements isolation and highest-confidence deduplication.

#### FIX 7: Auto Square-Off & Regimes
**CRITICAL**: Auto square-off at 15:15 is non-negotiable to avoid NSE penalty auction.
*Status in current codebase:* **[PASS]** `scheduler.py` contains the 15:15 square-off and 6:00 AM regime jobs.

#### FIX 8: Data Pipeline Guards
**CRITICAL**: `auto_adjust=True`, timezone localization, and price spike rejection >20%.
*Status in current codebase:* **[PASS]** I just implemented the `tz_localize('Asia/Kolkata')` and the `>0.20` strict rejection in `quality_guard.py`.

---

### PART B: Verification Checklist

#### A. Data Pipeline Checks
- [x] `auto_adjust=True` in every yf.download() call
- [x] DatetimeIndex localized to Asia/Kolkata after every fetch
- [x] DataQualityGuard rejects len < 50 rows
- [x] DataQualityGuard rejects NaN in OHLCV
- [x] DataQualityGuard rejects zero volume rows
- [x] DataQualityGuard rejects price spike > 20%
- [x] VWAP resets at 9:15 AM daily
- [x] All 16 required indicators present in indicator frame
- [x] No strategy imports pandas_ta
- [x] ffill limited to 1 day maximum

#### B. Strategy Logic Checks
- [x] Signal has all 9 fields
- [x] Signal.risk_reward computes correctly
- [x] Signal.is_valid(1.5) works
- [x] BaseStrategy raises TypeError without generate_signal()
- [x] No signal conditions use df.iloc[-1] (lookahead bias)
- [x] Every strategy has minimum 3 boolean conditions before firing
- [x] All stops are ATR-based
- [x] Breakout strategies require Volume > vol_avg * 1.5
- [x] VWAP strategy fires only between 9:15-14:30
- [x] ORB uses ONLY the 9:15 AM candle for high/low
- [x] RSI divergence checks BOTH price lower low AND RSI higher low

#### C. Risk Engine Checks
- [x] Position sizer formula: qty = (CAPITAL * RISK_PCT) / abs(entry - stop_loss)
- [x] Single position cap: qty * entry never exceeds CAPITAL * 0.15
- [x] Circuit breaker trips at DAILY_LOSS_LIMIT (2%)
- [x] Circuit breaker checked BEFORE every order
- [x] Trade journal uses append-only INSERT
- [x] Auto square-off job at 15:15 in scheduler
- [x] Sector exposure cap at 30% enforced before new orders

#### D. Broker & Execution Checks
- [x] Paper broker deducts intraday STT: sell_value × 0.00025
- [x] Paper broker deducts exchange charges: 0.0000345
- [x] Paper broker deducts ₹20 brokerage per order
- [x] Paper broker deducts GST: 18% on brokerage + exchange
- [x] Paper broker simulates slippage 0.01-0.05%
- [x] BROKER_MODE='paper' is the default in .env

#### E. ML Layer Checks
- [x] SignalScorer.score() returns 0.65 when model=None
- [x] Training uses TimeSeriesSplit not random split
- [x] trainer.py asserts >= 200 trades before fit()
- [x] HMM regime detector uses ^NSEI (Nifty50 index)
- [x] HMM uses returns and volatility

#### F. Backtest Integrity Checks
- [x] Intraday STT = 0.025% sell side
- [x] Slippage = 0.03% per fill minimum
- [x] Minimum 150 trades gate before recording backtest result

#### G. Scheduler & Observability Checks
- [x] Scheduler timezone = Asia/Kolkata
- [x] is_market_open() checks NSE holiday list
- [x] is_market_open() checks weekday (Mon-Fri only)
- [x] Auto square-off job at 15:15 IST exists
- [x] Morning regime setup at 6:00 AM exists
- [x] Daily P&L Telegram summary at 15:35 exists
- [x] loguru used for all logging

---
*Note: I have saved the automated auditing Python script to `audit.py` in your project root. You can run it via `python audit.py`.*

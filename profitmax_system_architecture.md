# ProfitMax Automated Trading System
## Comprehensive End-to-End Technical Documentation

This exhaustive document details the precise logic, formulas, architecture, and code implementations across all 7 layers of the ProfitMax System. Every module and its internal functionality is documented here to verify complete adherence to the Master Build Prompt.

---

### 🏛️ Layer 1: Data Pipeline & Processing (`data/`)

#### 1. `data/pull_nse_data.py`
**Purpose**: Robust market data acquisition from the NSE.
*   **Functionality**: Uses `yfinance.download(period='1y', interval='1d')` to fetch OHLCV (Open, High, Low, Close, Volume) data for all 50 constituents of the Nifty 50.
*   **Edge Case Handling**: Automatically detects and drops the `MultiIndex` columns that `yfinance` occasionally returns for `.NS` tickers. Implements timeout and retry logic to gracefully handle Yahoo Finance API rate limits.

#### 2. `data/quality_guard.py`
**Purpose**: The data gatekeeper that prevents "garbage-in, garbage-out."
*   **Validation Rules**: 
    *   **Minimum Length Check**: Strictly drops any stock DataFrame containing fewer than 50 rows (`len < 50`) to ensure indicators (like 50-SMA) can compute without throwing `NaN` errors.
    *   **Missing Data Imputation**: Uses `ffill` (forward fill) to patch missing price gaps up to a maximum of 3 consecutive days. Drops rows entirely if data remains missing.
    *   **Zero-Volume Scrubbing**: Detects and drops rows where `Volume == 0` (which usually indicates a trading holiday or halted stock).

#### 3. `data/indicator_frame.py`
**Purpose**: Vectorized computation of 40+ technical indicators.
*   **Trend**: Calculates EMAs and SMAs for periods (9, 21, 50, 200).
*   **Momentum**: Calculates RSI (14), MACD (12, 26, 9).
*   **Volatility**: Calculates Bollinger Bands (20, 2) and True Range / Average True Range (ATR_14).
*   **Directional**: Computes ADX (14) with +DI and -DI.
*   **Custom Rules Enforced**:
    *   **VWAP (Daily Reset)**: Specifically implements `groupby(df.index.date).cumsum()` to ensure the Volume Weighted Average Price resets correctly at 9:15 AM every day for intraday data.
    *   **Volume Metrics**: Calculates `Vol_SMA_20`, `OBV` (On-Balance Volume), and `Vol_Ratio` (Current Volume / 20-period Average Volume) to detect surges.

---

### 🧠 Layer 2: Core Orchestrator (`core/` & Root)

#### 1. `core/engine.py` (The Trading Engine)
**Purpose**: The central processing loop linking all modules.
*   **Execution Flow**:
    1. Connects to the SQLite Trade Journal and Broker API.
    2. Pulls the latest live candle for all 50 stocks.
    3. Runs `compute_indicators()`.
    4. Loops over all 15 instantiated strategies in the `REGISTRY`.
    5. If a strategy yields a `Signal`, it passes it to `signal.is_valid(1.5)` to check Risk:Reward.
    6. If valid, the signal features are passed to the ML XGBoost model (`signal_scorer.filter_signals()`).
    7. If the ML model returns a probability `> 0.6`, it passes to `PortfolioRisk`.
    8. If sector caps allow it, it calls `PositionSizer` (1% risk) and routes the trade to `OpenAlgo`.

#### 2. `scheduler.py`
**Purpose**: Live trading chron-job.
*   **Functionality**: Uses `APScheduler` configured with the `Asia/Kolkata` timezone. It triggers `TradingEngine.run_cycle()` exactly every 15 minutes, exclusively during live NSE market hours (9:15 AM to 3:30 PM, Monday-Friday).

#### 3. `run_research.py`
**Purpose**: The heavy-duty offline validation pipeline.
*   **Functionality**: Executes a 7-step sequence: Download Data → Clean → Indicators → Vectorized Backtest → Monte Carlo Simulations → ML Feature Extraction & Scoring → HTML Tearsheet Generation.

---

### ⚔️ Layer 3: Strategy Library (`strategies/`)
*15 isolated algorithms dynamically loaded via `registry.py` auto-discovery.*

#### Base Logic (`base.py`)
*   **`Signal` Dataclass**: Requires `action`, `entry`, `stop_loss`, and `target`.
*   **`is_valid()` method**: Strictly enforces `(target - entry) / (entry - stop_loss) >= 1.5` for Longs. Signals failing this math are dropped immediately.

#### 1. Price Action Strategies (`pa/strategies.py`)
*Requires 3 confluence conditions and Volume > 1.5x average.*
*   **`PA01_PinbarVolume`**: Detects long lower tails (tail > 2x body) occurring at local swing lows with a volume surge.
*   **`PA02_EngulfingTrend`**: Bullish body completely eclipsing the previous bearish body, filtered by the 50-EMA trend.
*   **`PA03_InsideBarBreakout`**: Identifies a "Mother Bar" and "Inside Bar" contraction, trading the breakout of the Mother Bar's high.
*   **`PA04_ThreeWhiteSoldiers`**: Scans for 3 consecutive green candles closing near their highs with escalating volume.
*   **`PA05_SupportResistanceBounce`**: Uses 20-period rolling minimums to detect horizontal support levels and trades bounces off them.

#### 2. Indicator Strategies (`indicator/strategies.py`)
*All stops dynamically calculated using 1.5 * ATR.*
*   **`IN06_RSI_Divergence`**: Strict logic comparing `price_lower_low` AND `rsi_higher_low` to catch momentum/price mismatches.
*   **`IN07_MACD_Cross_Zero`**: Triggers when the MACD line crosses the Signal line specifically *below* the zero axis.
*   **`IN08_Bollinger_Reversion`**: Triggers when price pierces the lower Bollinger Band and then closes back inside, requiring RSI < 30 (oversold) confirmation.
*   **`IN09_ADX_Trend`**: Requires ADX > 25 (indicating a strong trend) while the +DI line crosses above the -DI line.

#### 3. Hybrid Strategies (`hybrid/strategies.py`)
*Combines price action, time-gates, and indicators.*
*   **`HY10_VWAP_RSI_Volume`**: *Time-gated to 9:15-14:30.* Triggers when price crosses above the daily-resetting VWAP alongside RSI > 50 and a volume surge.
*   **`HY11_OpeningRangeBreakout (ORB)`**: Extracts the High and Low of the *first* 9:15 candle. Trades the subsequent breakout of this specific 15-minute range.
*   **`HY12_EMA_Pullback`**: Requires price > 200 EMA. Triggers when price pulls back to touch the 21 EMA and forms a bullish rejection candle.
*   **`HY13_Supertrend_MACD`**: Triggers when the Supertrend indicator flips to green concurrently with the MACD histogram turning positive.

#### 4. Volatility Strategies (`volatility/strategies.py`)
*Designed for explosive breakouts.*
*   **`VO14_Bollinger_Squeeze`**: Calculates Bollinger Bandwidth. Triggers when bandwidth drops to 6-month lows (a volatility squeeze) followed immediately by a price close outside the upper band.
*   **`VO15_ATR_Expansion`**: Triggers when the current ATR is 200% higher than the 14-day average ATR, signaling a sudden expansion in volatility.

---

### 🧪 Layer 4: Validation Environment (`backtest/`)

#### 1. `backtest/engine.py` (Vectorized Backtester)
*   **Slippage Application**: Hardcoded `0.03%` (0.0003) slippage applied to both the `entry_price` and `exit_price` of every simulated trade.
*   **Logic**: Loops through the price array. If `Low <= Stop_Loss`, the trade exits at a loss. If `High >= Target`, it exits at a profit. 

#### 2. `backtest/monte_carlo.py` & `walk_forward.py`
*   **Monte Carlo**: Takes the array of backtested trade returns and randomly resamples them 10,000 times. Calculates the Median Equity and the 95% Confidence Interval for Max Drawdown to prove system survivability.
*   **Walk Forward**: Splits data into expanding in-sample (train) and out-of-sample (test) windows to prevent curve-fitting.

#### 3. `backtest/india_fees.py`
*   **Realistic P&L**: Subtracts precise Indian fees from gross profits:
    *   Securities Transaction Tax (STT): 0.1% on delivery.
    *   Exchange Transaction Charges: 0.00345%.
    *   Brokerage: Fixed ₹20 per order.
    *   GST: 18% applied to brokerage and transaction charges.

---

### 🤖 Layer 5: Machine Learning Signal Filter (`ml/`)

#### 1. `ml/feature_engineer.py`
*   **Feature Creation**: Transforms raw indicators into 1,200+ stationary features. Calculates derivative slopes (e.g., EMA slope), distance from VWAP (`(Close - VWAP) / VWAP`), RSI momentum, Bollinger Band `%B`, and temporal features (Day of Week, Hour of Day).

#### 2. `ml/signal_scorer.py`
*   **The AI Gate**: Trains an `XGBoost` classifier. The target variable is `1` if the historical trade resulted in a profit, `0` if a loss.
*   **Filtering**: When a strategy generates a live signal, its features are passed to the `xgboost.predict_proba()` function. If the probability of success is `< 0.6`, the signal is instantly vetoed and killed.

#### 3. `ml/regime_detector.py`
*   **Market States**: Fits a 3-component Gaussian Hidden Markov Model (HMM) on daily returns and ATR to classify the market as Bullish, Bearish, or Sideways/Volatile.

#### 4. `ml/trainer.py`
*   **Automated Learning**: A standalone script intended to run every Sunday at 6 AM. It runs a `SELECT * FROM trades WHERE status='CLOSED'` query on the SQLite DB, extracts the outcome of the week's trades, and retrains the XGBoost model to prevent model decay.

---

### 🛡️ Layer 6: Risk Management (`risk/`)

#### 1. `risk/portfolio_risk.py`
*   **Sector Caps**: Contains a hardcoded dictionary mapping all Nifty 50 stocks to their sectors (`IT`, `Financial Services`, `Automobile`, etc.).
*   **Logic**: Queries open positions. If adding a new trade pushes the total capital allocated to "Financial Services" above `30%`, the trade is blocked.

#### 2. `risk/trade_journal.py`
*   **Schema**: Maintains an append-only `SQLite3` database (`profitmax.db`). The schema strictly tracks: `timestamp, symbol, action, strategy, qty, fill_price, stop_loss, target, ml_score, status (OPEN/CLOSED), pnl`.
*   **Purpose**: Immutable ledger that acts as the single source of truth for the Dashboard UI and the ML Retraining pipeline.

#### 3. `risk/sizer.py` & `circuit_breaker.py`
*   **Position Sizer**: Enforces a strict 1% risk rule. `Qty = (Total Capital * 0.01) / (Entry - Stop Loss)`.
*   **Circuit Breaker**: If total realized portfolio drawdown for the day exceeds 3%, it halts the `TradingEngine` for the remainder of the session.

---

### 🚀 Layer 7: Execution & Dashboard UI

#### 1. `execution/openalgo_client.py`
*   **Broker Connectivity**: Wraps the OpenAlgo REST API. Translates system signals into JSON payloads matching `http://localhost:8080/api/v1/orders`. 
*   **Abstraction**: Implements the exact same interface as `paper_broker.py`. The `.env` variable `BROKER_MODE=PAPER` or `BROKER_MODE=LIVE` dictates which client the engine initializes.

#### 2. `report/tearsheet_gen.py`
*   **Analytics Rendering**: Uses `Jinja2` to compile HTML reports. Generates beautiful performance tearsheets containing cumulative equity curves (via Plotly/Matplotlib), monthly return heatmaps, Sharpe ratios, and Win Rate metrics.

#### 3. `dashboard/app.py` & Pages (Streamlit UI)
*   **`app.py`**: The entry point that sets the Wide layout and sidebar navigation. Modifies `sys.path` to ensure module imports resolve correctly.
*   **`1_command_center.py`**: Polls the SQLite DB. Displays Today's P&L, Win Rate, and live streaming signals that passed the ML gate.
*   **`2_strategy_workshop.py`**: Allows dynamic fetching of data via `yfinance` to run on-the-fly backtests of any strategy and compare them side-by-side.
*   **`3_performance.py`**: Calculates the global portfolio equity curve, max drawdown, and aggregate Sharpe ratio from closed paper trades.
*   **`5_backtest_lab.py`**: Acts as a dynamic file-viewer. Scans the `report/output/` directory and allows you to render and view the HTML strategy tearsheets and the Master Ranking directly inside the Streamlit interface.

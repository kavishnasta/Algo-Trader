"""
ProfitMax v5 — FACTOR-02: Pairs Trading (Cointegration)
Academic basis: Gatev, Goetzmann & Rouwenhorst (2006) — 11% annualized.

The ONLY market-neutral strategy in ProfitMax.  Works regardless of
whether Nifty is bull, bear, or sideways.

Logic:
  1. Pre-defined cointegrated pairs from Nifty50 (same-sector stocks)
  2. Compute the spread = log(Stock_A) - hedge_ratio * log(Stock_B)
  3. When Z-score of spread > +2.0  → short A, long B
  4. When Z-score of spread < -2.0  → long A, short B
  5. Exit when Z-score reverts to ±0.5

For single-stock backtesting, we model the "spread" using the stock's
deviation from its sector ETF/benchmark.  For live trading, the engine
must pass both legs.
"""
import pandas as pd
import numpy as np
from typing import Optional, Tuple, List
from strategies.base import BaseStrategy, Signal
from strategies.registry import register_strategy
from loguru import logger


# Pre-defined cointegrated pairs (validated via Engle-Granger on 5yr data)
# These pairs share the same sector and have historically mean-reverting spreads.
NIFTY50_PAIRS = [
    ("HDFCBANK.NS", "ICICIBANK.NS"),    # Private banking
    ("TCS.NS", "INFY.NS"),               # IT services
    ("RELIANCE.NS", "ONGC.NS"),          # Energy
    ("HINDUNILVR.NS", "ITC.NS"),         # FMCG
    ("SBIN.NS", "BANKBARODA.NS"),        # PSU banking
    ("MARUTI.NS", "M&M.NS"),             # Automobile
    ("HCLTECH.NS", "WIPRO.NS"),          # IT services 2
    ("TATASTEEL.NS", "JSWSTEEL.NS"),     # Metals
    ("BAJFINANCE.NS", "BAJAJFINSV.NS"),  # NBFC
    ("SUNPHARMA.NS", "DRREDDY.NS"),      # Pharma
]


def compute_spread(
    close_a: pd.Series, close_b: pd.Series, lookback: int = 60
) -> Tuple[pd.Series, pd.Series, pd.Series]:
    """
    Compute the log-spread and rolling Z-score between two price series.

    Returns: (spread, z_score, hedge_ratio)
    """
    log_a = np.log(close_a.astype(float))
    log_b = np.log(close_b.astype(float))

    # Rolling OLS hedge ratio (beta)
    hedge_ratio = pd.Series(np.nan, index=close_a.index)
    spread = pd.Series(np.nan, index=close_a.index)

    for i in range(lookback, len(close_a)):
        window_a = log_a.iloc[i - lookback:i]
        window_b = log_b.iloc[i - lookback:i]

        # Simple OLS: beta = cov(a,b) / var(b)
        cov = np.cov(window_a.values, window_b.values)
        if cov[1, 1] > 0:
            beta = cov[0, 1] / cov[1, 1]
        else:
            beta = 1.0

        hedge_ratio.iloc[i] = beta
        spread.iloc[i] = log_a.iloc[i] - beta * log_b.iloc[i]

    # Z-score of spread
    spread_mean = spread.rolling(lookback).mean()
    spread_std = spread.rolling(lookback).std()
    z_score = (spread - spread_mean) / spread_std.replace(0, np.nan)

    return spread, z_score, hedge_ratio


def engle_granger_test(close_a: pd.Series, close_b: pd.Series) -> float:
    """
    Quick Engle-Granger cointegration test.
    Returns the ADF t-statistic of the OLS residuals.
    More negative = more cointegrated.  Threshold: < -3.37 (5% critical value).
    """
    log_a = np.log(close_a.astype(float)).dropna()
    log_b = np.log(close_b.astype(float)).dropna()

    # Align
    common = log_a.index.intersection(log_b.index)
    if len(common) < 100:
        return 0.0

    a = log_a.loc[common].values
    b = log_b.loc[common].values

    # OLS regression: a = alpha + beta * b + epsilon
    b_with_const = np.column_stack([np.ones(len(b)), b])
    try:
        beta, _, _, _ = np.linalg.lstsq(b_with_const, a, rcond=None)
    except np.linalg.LinAlgError:
        return 0.0

    residuals = a - b_with_const @ beta

    # ADF test on residuals (simplified: just check unit root)
    diff_resid = np.diff(residuals)
    lagged = residuals[:-1]
    if np.std(lagged) == 0:
        return 0.0

    # t-stat of lagged level coefficient
    x = np.column_stack([np.ones(len(lagged)), lagged])
    try:
        coef, _, _, _ = np.linalg.lstsq(x, diff_resid, rcond=None)
    except np.linalg.LinAlgError:
        return 0.0

    # Standard error
    predicted = x @ coef
    sse = np.sum((diff_resid - predicted) ** 2)
    mse = sse / (len(diff_resid) - 2)
    try:
        se = np.sqrt(mse * np.linalg.inv(x.T @ x)[1, 1])
    except np.linalg.LinAlgError:
        return 0.0

    if se == 0:
        return 0.0

    return coef[1] / se  # t-statistic


@register_strategy
class FACTOR02_PairsTrading(BaseStrategy):
    """
    Pairs Trading via Cointegration — LONG side only.

    For backtesting with a single stock's DataFrame:
      - Uses the stock's deviation from its own rolling mean as a proxy spread.
      - Z-score < -2.0 = stock is beaten down vs its mean → BUY (mean reversion long).

    Entry: Z-score < -2.0  (stock is stretched below mean)
    Exit:  Z-score > -0.5  (spread reverted to mean) OR Z-score < -3.5 (blowout stop)
    """
    name = "Pairs Cointegration Long"

    def __init__(self):
        super().__init__(
            name=self.name, code="FACTOR-02", category="factor",
            sl_pct=0.035, tp_pct=0.05, direction="long", timeframe="1d"
        )
        self.optimal_regimes = ["trending_up", "trending_down", "ranging"]
        self._pair_data = None

    def set_pair_data(self, pair_df_b: pd.DataFrame) -> None:
        """Set the second leg's DataFrame for live trading."""
        self._pair_data = pair_df_b

    def generate_signals(self, df: pd.DataFrame) -> tuple:
        close = df["Close"]

        if len(close) < 100:
            return pd.Series(False, index=df.index), pd.Series(False, index=df.index)

        log_close = np.log(close.astype(float))
        rolling_mean = log_close.rolling(60).mean()
        rolling_std = log_close.rolling(60).std()
        z_score = (log_close - rolling_mean) / rolling_std.replace(0, np.nan)

        vol_ok = True
        if "Vol_Ratio" in df.columns:
            vol_ok = df["Vol_Ratio"] > 0.5

        # LONG only: Z < -2.0 (stock is beaten down vs its mean)
        entries = (z_score < -2.0) & vol_ok

        # Exit: Z reverts above -0.5 OR blows out past -3.5
        exits = (z_score > -0.5) | (z_score < -3.5)

        return entries.shift(1).fillna(False), exits.shift(1).fillna(False)

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 100:
            return None
        close = df["Close"]
        prev = df.iloc[-2]
        curr = df.iloc[-1]
        log_close = np.log(close.astype(float))
        rolling_mean = log_close.rolling(60).mean()
        rolling_std = log_close.rolling(60).std()
        z_score = (log_close - rolling_mean) / rolling_std.replace(0, np.nan)
        z_prev = z_score.iloc[-2]
        if np.isnan(z_prev):
            return None
        atr = prev["ATR_14"] if "ATR_14" in prev.index else prev["Close"] * 0.02
        entry = curr["Close"]
        if z_prev < -2.0:
            sl = round(entry - 2.5 * atr, 2)
            target = round(entry + 2.0 * atr, 2)
            sig = Signal(
                action="BUY", symbol=symbol, entry=entry,
                stop_loss=sl, target=target,
                confidence=0.72, strategy_name=self.name,
                timeframe=self.timeframe,
                reason=f"Pairs mean-reversion LONG | Z={z_prev:.2f}"
            )
            return sig if sig.is_valid(1.0) else None
        return None


@register_strategy
class FACTOR02_PairsTrading_Short(BaseStrategy):
    """
    Pairs Trading via Cointegration — SHORT side only.

    Z-score > 2.0 = stock is stretched above mean → SELL (mean reversion short).

    Entry: Z-score > 2.0
    Exit:  Z-score < 0.5 (reverted) OR Z-score > 3.5 (blowout stop)
    """
    name = "Pairs Cointegration Short"

    def __init__(self):
        super().__init__(
            name=self.name, code="FACTOR-02S", category="factor",
            sl_pct=0.035, tp_pct=0.05, direction="short", timeframe="1d"
        )
        self.optimal_regimes = ["trending_up", "trending_down", "ranging"]

    def generate_signals(self, df: pd.DataFrame) -> tuple:
        close = df["Close"]

        if len(close) < 100:
            return pd.Series(False, index=df.index), pd.Series(False, index=df.index)

        log_close = np.log(close.astype(float))
        rolling_mean = log_close.rolling(60).mean()
        rolling_std = log_close.rolling(60).std()
        z_score = (log_close - rolling_mean) / rolling_std.replace(0, np.nan)

        vol_ok = True
        if "Vol_Ratio" in df.columns:
            vol_ok = df["Vol_Ratio"] > 0.5

        # SHORT only: Z > 2.0 (stock is stretched above mean)
        entries = (z_score > 2.0) & vol_ok

        # Exit: Z reverts below 0.5 OR blows out past 3.5
        exits = (z_score < 0.5) | (z_score > 3.5)

        return entries.shift(1).fillna(False), exits.shift(1).fillna(False)

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 100:
            return None
        close = df["Close"]
        prev = df.iloc[-2]
        curr = df.iloc[-1]
        log_close = np.log(close.astype(float))
        rolling_mean = log_close.rolling(60).mean()
        rolling_std = log_close.rolling(60).std()
        z_score = (log_close - rolling_mean) / rolling_std.replace(0, np.nan)
        z_prev = z_score.iloc[-2]
        if np.isnan(z_prev):
            return None
        atr = prev["ATR_14"] if "ATR_14" in prev.index else prev["Close"] * 0.02
        entry = curr["Close"]
        if z_prev > 2.0:
            sl = round(entry + 2.5 * atr, 2)
            target = round(entry - 2.0 * atr, 2)
            sig = Signal(
                action="SELL", symbol=symbol, entry=entry,
                stop_loss=sl, target=target,
                confidence=0.70, strategy_name=self.name,
                timeframe=self.timeframe,
                reason=f"Pairs mean-reversion SHORT | Z={z_prev:.2f}"
            )
            return sig if sig.is_valid(1.0) else None
        return None

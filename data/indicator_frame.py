"""
ProfitMax Research — Indicator Frame
Computes 40+ technical indicators from scratch using numpy/pandas.
Zero external indicator dependencies — fully self-contained.
All strategies read from this shared frame.
"""
import pandas as pd
import numpy as np
from loguru import logger


# ─────────────────────── Core Indicator Functions ───────────────────────

def ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(span=period, adjust=False).mean()


def sma(series: pd.Series, period: int) -> pd.Series:
    return series.rolling(window=period).mean()


def rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0).ewm(alpha=1/period, min_periods=period).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1/period, min_periods=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))


def macd(series: pd.Series, fast=12, slow=26, signal=9):
    ema_fast = ema(series, fast)
    ema_slow = ema(series, slow)
    macd_line = ema_fast - ema_slow
    signal_line = ema(macd_line, signal)
    histogram = macd_line - signal_line
    return macd_line, signal_line, histogram


def atr(high: pd.Series, low: pd.Series, close: pd.Series, period=14) -> pd.Series:
    tr1 = high - low
    tr2 = (high - close.shift(1)).abs()
    tr3 = (low - close.shift(1)).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.ewm(span=period, adjust=False).mean()


def bollinger_bands(series: pd.Series, period=20, std_dev=2.0):
    mid = sma(series, period)
    std = series.rolling(window=period).std()
    upper = mid + std_dev * std
    lower = mid - std_dev * std
    bandwidth = (upper - lower) / mid * 100
    return upper, mid, lower, bandwidth


def adx(high: pd.Series, low: pd.Series, close: pd.Series, period=14) -> pd.Series:
    plus_dm = high.diff()
    minus_dm = -low.diff()
    plus_dm = plus_dm.where((plus_dm > minus_dm) & (plus_dm > 0), 0.0)
    minus_dm = minus_dm.where((minus_dm > plus_dm) & (minus_dm > 0), 0.0)

    atr_val = atr(high, low, close, period)

    plus_di = 100 * ema(plus_dm, period) / atr_val
    minus_di = 100 * ema(minus_dm, period) / atr_val

    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).abs()
    adx_val = ema(dx, period)
    return adx_val, plus_di, minus_di


def supertrend(high: pd.Series, low: pd.Series, close: pd.Series, period=10, multiplier=3.0):
    atr_val = atr(high, low, close, period)
    hl2 = (high + low) / 2

    upper_band = hl2 + multiplier * atr_val
    lower_band = hl2 - multiplier * atr_val

    st = pd.Series(0.0, index=close.index)
    direction = pd.Series(1, index=close.index)

    for i in range(1, len(close)):
        if close.iloc[i] > upper_band.iloc[i - 1]:
            direction.iloc[i] = 1
        elif close.iloc[i] < lower_band.iloc[i - 1]:
            direction.iloc[i] = -1
        else:
            direction.iloc[i] = direction.iloc[i - 1]
            if direction.iloc[i] == 1 and lower_band.iloc[i] < lower_band.iloc[i - 1]:
                lower_band.iloc[i] = lower_band.iloc[i - 1]
            if direction.iloc[i] == -1 and upper_band.iloc[i] > upper_band.iloc[i - 1]:
                upper_band.iloc[i] = upper_band.iloc[i - 1]

        st.iloc[i] = lower_band.iloc[i] if direction.iloc[i] == 1 else upper_band.iloc[i]

    return st, direction


def stochastic(high: pd.Series, low: pd.Series, close: pd.Series, k_period=14, d_period=3):
    lowest = low.rolling(window=k_period).min()
    highest = high.rolling(window=k_period).max()
    k = 100 * (close - lowest) / (highest - lowest)
    d = k.rolling(window=d_period).mean()
    return k, d


def vwma(close: pd.Series, volume: pd.Series, period=20) -> pd.Series:
    return (close * volume).rolling(window=period).sum() / volume.rolling(window=period).sum()


def ichimoku(high: pd.Series, low: pd.Series, tenkan=9, kijun=26, senkou_b=52):
    tenkan_sen = (high.rolling(tenkan).max() + low.rolling(tenkan).min()) / 2
    kijun_sen = (high.rolling(kijun).max() + low.rolling(kijun).min()) / 2
    senkou_a = ((tenkan_sen + kijun_sen) / 2).shift(kijun)
    senkou_b_val = ((high.rolling(senkou_b).max() + low.rolling(senkou_b).min()) / 2).shift(kijun)
    chikou = close_series_placeholder = None  # chikou = close.shift(-kijun)
    return tenkan_sen, kijun_sen, senkou_a, senkou_b_val


def keltner_channels(high: pd.Series, low: pd.Series, close: pd.Series, period=20, multiplier=1.5):
    mid = ema(close, period)
    atr_val = atr(high, low, close, period)
    upper = mid + multiplier * atr_val
    lower = mid - multiplier * atr_val
    return upper, mid, lower


def pivot_points(high: pd.Series, low: pd.Series, close: pd.Series):
    pp = (high.shift(1) + low.shift(1) + close.shift(1)) / 3
    r1 = 2 * pp - low.shift(1)
    s1 = 2 * pp - high.shift(1)
    r2 = pp + (high.shift(1) - low.shift(1))
    s2 = pp - (high.shift(1) - low.shift(1))
    return pp, r1, s1, r2, s2


# ─────────────────────── Master Indicator Builder ───────────────────────

def compute_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """
    Computes ALL indicators needed by the 15 strategies.
    Call once per stock, all strategies read from this shared frame.
    """
    # ── Flatten MultiIndex columns from yfinance (Price, Ticker) → Price ──
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    # ── Deduplicate column names (yfinance may produce duplicate 'Close', etc.) ──
    if df.columns.duplicated().any():
        df = df.loc[:, ~df.columns.duplicated()]

    h, l, c, v = df["High"], df["Low"], df["Close"], df["Volume"]
    o = df["Open"]

    # ── EMAs ──
    for p in [8, 13, 20, 21, 34, 50, 55, 200]:
        df[f"EMA_{p}"] = ema(c, p)

    # ── SMAs ──
    df["SMA_20"] = sma(c, 20)
    df["SMA_50"] = sma(c, 50)

    # ── RSI ──
    df["RSI_14"] = rsi(c, 14)

    # ── MACD ──
    df["MACD"], df["MACD_Signal"], df["MACD_Hist"] = macd(c)

    # ── ATR ──
    df["ATR_14"] = atr(h, l, c, 14)
    df["ATR_pct"] = (df["ATR_14"] / c * 100).squeeze()

    # ── Bollinger Bands ──
    df["BB_Upper"], df["BB_Mid"], df["BB_Lower"], df["BB_Width"] = bollinger_bands(c)

    # ── ADX ──
    df["ADX"], df["DI_Plus"], df["DI_Minus"] = adx(h, l, c, 14)

    # ── Supertrend ──
    df["Supertrend"], df["ST_Direction"] = supertrend(h, l, c, 10, 3)

    # ── Stochastic ──
    df["Stoch_K"], df["Stoch_D"] = stochastic(h, l, c)

    # ── VWMA ──
    df["VWMA_20"] = vwma(c, v, 20)

    # ── Ichimoku ──
    df["Ichi_Tenkan"], df["Ichi_Kijun"], df["Ichi_SenkouA"], df["Ichi_SenkouB"] = ichimoku(h, l)

    # ── Keltner Channels ──
    df["KC_Upper"], df["KC_Mid"], df["KC_Lower"] = keltner_channels(h, l, c)

    # ── Pivot Points ──
    df["Pivot"], df["R1"], df["S1"], df["R2"], df["S2"] = pivot_points(h, l, c)

    # ── Volume indicators ──
    df["Vol_SMA_20"] = sma(v, 20)
    df["vol_avg"] = df["Vol_SMA_20"]  # alias for spec compatibility
    df["Vol_Ratio"] = v / df["Vol_SMA_20"]

    # ── OBV (On-Balance Volume) — vectorized ──
    direction = np.sign(c.diff())
    obv = (direction * v).fillna(0).cumsum()
    df["OBV"] = obv

    # ── VWAP (Volume Weighted Average Price) ──
    # Resets daily for intraday data
    typical = (h + l + c) / 3
    if isinstance(df.index, pd.DatetimeIndex):
        df["VWAP"] = (typical * v).groupby(df.index.date).cumsum() / v.groupby(df.index.date).cumsum()
    else:
        df["VWAP"] = (typical * v).cumsum() / v.cumsum()

    # ── Price action helpers ──
    df["Prev_High"] = h.shift(1)
    df["Prev_Low"] = l.shift(1)
    df["Prev_Open"] = o.shift(1)
    df["Prev_Close"] = c.shift(1)
    df["High_20"] = h.rolling(20).max()
    df["Low_20"] = l.rolling(20).min()
    df["Body"] = (c - o).abs()
    df["Upper_Shadow"] = h - pd.concat([o, c], axis=1).max(axis=1)
    df["Lower_Shadow"] = pd.concat([o, c], axis=1).min(axis=1) - l
    df["Is_Bullish"] = c > o
    df["Is_Bearish"] = c < o

    # ── Inside bar detection ──
    df["Is_Inside_Bar"] = (h < df["Prev_High"]) & (l > df["Prev_Low"])

    # ── Engulfing detection ──
    df["Bullish_Engulf"] = (
        df["Is_Bearish"].shift(1) & df["Is_Bullish"] &
        (o <= df["Prev_Close"]) & (c >= df["Prev_Open"])
    )
    df["Bearish_Engulf"] = (
        df["Is_Bullish"].shift(1) & df["Is_Bearish"] &
        (o >= df["Prev_Close"]) & (c <= df["Prev_Open"])
    )

    # ── BB Squeeze detection (BB inside Keltner) ──
    df["BB_Squeeze"] = (df["BB_Upper"] < df["KC_Upper"]) & (df["BB_Lower"] > df["KC_Lower"])
    df["BB_Squeeze_Off"] = df["BB_Squeeze"].shift(1) & ~df["BB_Squeeze"]

    # ── Hour/Day features (for ML) ──
    if isinstance(df.index, pd.DatetimeIndex):
        df["Hour"] = df.index.hour
        df["DayOfWeek"] = df.index.dayofweek

    return df


def compute_all_indicators(all_data: dict) -> dict:
    """Computes indicators for all stocks."""
    result = {}
    for symbol, df in all_data.items():
        try:
            result[symbol] = compute_indicators(df.copy())
        except Exception as e:
            logger.exception(f'[{symbol}] Indicator error: {e}')
    logger.info(f'Computed indicators for {len(result)} stocks')
    return result

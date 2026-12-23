"""
ProfitMax — Multi-Timeframe Indicator Pipeline
Calculates technical indicators across Daily and Intraday (15m) timeframes.
Provides VWAP, ATR, Supertrend, EMA alignment, and Opening Range Breakout (ORB) columns.
"""
import pandas as pd
import numpy as np
from loguru import logger
from typing import Dict, Any, Tuple, Optional


def compute_vwap(df: pd.DataFrame) -> pd.Series:
    """
    Compute Volume Weighted Average Price (VWAP) for intraday data.
    Resets at market open (9:15 AM IST) each day.
    """
    if 'Volume' not in df.columns or df['Volume'].sum() == 0:
        return (df['High'] + df['Low'] + df['Close']) / 3.0

    typical_price = (df['High'] + df['Low'] + df['Close']) / 3.0
    tp_vol = typical_price * df['Volume']

    # Group by date to reset cumulative sums daily
    if isinstance(df.index, pd.DatetimeIndex):
        dates = df.index.date
        cum_tp_vol = tp_vol.groupby(dates).cumsum()
        cum_vol = df['Volume'].groupby(dates).cumsum()
    else:
        cum_tp_vol = tp_vol.cumsum()
        cum_vol = df['Volume'].cumsum()

    vwap = cum_tp_vol / cum_vol.replace(0, np.nan)
    return vwap.fillna(typical_price)


def compute_supertrend(df: pd.DataFrame, period: int = 10, multiplier: float = 3.0) -> Tuple[pd.Series, pd.Series]:
    """
    Compute Supertrend line and direction (1 for bullish, -1 for bearish).
    """
    high = df['High']
    low = df['Low']
    close = df['Close']

    # ATR calculation
    tr = pd.DataFrame({
        'hl': high - low,
        'hc': abs(high - close.shift(1)),
        'lc': abs(low - close.shift(1))
    }).max(axis=1)
    atr = tr.rolling(period).mean()

    hl2 = (high + low) / 2.0
    basic_upper = hl2 + (multiplier * atr)
    basic_lower = hl2 - (multiplier * atr)

    upper_band = pd.Series(0.0, index=df.index)
    lower_band = pd.Series(0.0, index=df.index)
    direction = pd.Series(1, index=df.index)

    for i in range(1, len(df)):
        if basic_upper.iloc[i] < upper_band.iloc[i-1] or close.iloc[i-1] > upper_band.iloc[i-1]:
            upper_band.iloc[i] = basic_upper.iloc[i]
        else:
            upper_band.iloc[i] = upper_band.iloc[i-1]

        if basic_lower.iloc[i] > lower_band.iloc[i-1] or close.iloc[i-1] < lower_band.iloc[i-1]:
            lower_band.iloc[i] = basic_lower.iloc[i]
        else:
            lower_band.iloc[i] = lower_band.iloc[i-1]

        if direction.iloc[i-1] == 1:
            if close.iloc[i] < lower_band.iloc[i]:
                direction.iloc[i] = -1
            else:
                direction.iloc[i] = 1
        else:
            if close.iloc[i] > upper_band.iloc[i]:
                direction.iloc[i] = 1
            else:
                direction.iloc[i] = -1

    supertrend_line = pd.Series(
        np.where(direction == 1, lower_band, upper_band),
        index=df.index
    )
    return supertrend_line, direction


def compute_opening_range(df: pd.DataFrame, num_bars: int = 1) -> Tuple[Optional[float], Optional[float]]:
    """
    Computes first N 15-minute bars high/low (Opening Range).
    Returns (orb_high, orb_low).
    """
    if df.empty or len(df) < num_bars:
        return None, None

    if isinstance(df.index, pd.DatetimeIndex):
        today_date = df.index[-1].date()
        today_bars = df[df.index.date == today_date]
        if len(today_bars) >= num_bars:
            orb_bars = today_bars.iloc[:num_bars]
            return float(orb_bars['High'].max()), float(orb_bars['Low'].min())

    # Fallback to last N rows if date index unavailable
    orb_bars = df.iloc[:num_bars]
    return float(orb_bars['High'].max()), float(orb_bars['Low'].min())


class MultiTimeframeAnalyzer:
    """
    Combines Daily trend context with 15m intraday price action.
    """

    @staticmethod
    def process_intraday_frame(df_15m: pd.DataFrame) -> pd.DataFrame:
        """Add intraday indicators to 15m dataframe."""
        df = df_15m.copy()
        if len(df) < 5:
            return df

        # VWAP
        df['VWAP'] = compute_vwap(df)

        # EMAs
        df['EMA_9'] = df['Close'].ewm(span=9).mean()
        df['EMA_20'] = df['Close'].ewm(span=20).mean()
        df['EMA_50'] = df['Close'].ewm(span=50).mean()

        # Supertrend
        st_line, st_dir = compute_supertrend(df, period=10, multiplier=3.0)
        df['Supertrend'] = st_line
        df['Supertrend_Dir'] = st_dir

        # ATR (14)
        tr = pd.DataFrame({
            'hl': df['High'] - df['Low'],
            'hc': abs(df['High'] - df['Close'].shift(1)),
            'lc': abs(df['Low'] - df['Close'].shift(1))
        }).max(axis=1)
        df['ATR_14'] = tr.rolling(14).mean().fillna(tr.mean())

        # RSI (14)
        delta = df['Close'].diff()
        gain = (delta.where(delta > 0, 0)).rolling(14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(14).mean()
        rs = gain / loss.replace(0, np.nan)
        df['RSI_14'] = 100 - (100 / (1 + rs)).fillna(50)

        return df

    @staticmethod
    def confirm_signal(
        df_daily: pd.DataFrame,
        df_15m: Optional[pd.DataFrame],
        action: str
    ) -> Tuple[bool, str]:
        """
        Multi-timeframe signal confirmation check.
        Returns (is_confirmed, confirmation_reason).
        """
        if df_daily is None or df_daily.empty:
            return True, "No daily context, single TF pass"

        current_close = float(df_daily['Close'].iloc[-1])
        ema_20_daily = float(df_daily['Close'].ewm(span=20).mean().iloc[-1])
        ema_50_daily = float(df_daily['Close'].ewm(span=50).mean().iloc[-1])

        # Daily Trend Confirmation
        daily_bullish = current_close > ema_20_daily and ema_20_daily > ema_50_daily
        daily_bearish = current_close < ema_20_daily and ema_20_daily < ema_50_daily

        if action == "BUY" and not daily_bullish:
            if current_close < ema_50_daily:
                return False, f"BUY rejected: Daily trend is bearish (Close ₹{current_close:.1f} < 50EMA ₹{ema_50_daily:.1f})"

        if action == "SELL" and not daily_bearish:
            if current_close > ema_50_daily:
                return False, f"SELL rejected: Daily trend is bullish (Close ₹{current_close:.1f} > 50EMA ₹{ema_50_daily:.1f})"

        # 15m Intraday VWAP Confirmation (if 15m data available)
        if df_15m is not None and not df_15m.empty and 'VWAP' in df_15m.columns:
            last_15m = df_15m.iloc[-1]
            close_15m = float(last_15m['Close'])
            vwap_15m = float(last_15m['VWAP'])

            if action == "BUY" and close_15m < vwap_15m * 0.995:
                return False, f"BUY rejected: Intraday 15m price ₹{close_15m:.1f} is below VWAP ₹{vwap_15m:.1f}"

            if action == "SELL" and close_15m > vwap_15m * 1.005:
                return False, f"SELL rejected: Intraday 15m price ₹{close_15m:.1f} is above VWAP ₹{vwap_15m:.1f}"

        return True, "Multi-timeframe context confirmed"

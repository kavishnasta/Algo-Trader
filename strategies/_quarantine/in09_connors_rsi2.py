"""
ProfitMax v5 — IN09: Connors RSI(2) Mean Reversion
Academic basis: Larry Connors Research — 70-80% documented win rate.

Long: Price > SMA200 + RSI(2) < 10  → mean reversion buy.
Short: Price < SMA200 + RSI(2) > 90 → mean reversion sell.

Key insight: RSI(14) is too slow for mean-reversion.  RSI(2) catches
the extreme 1-2 bar pullbacks that snap back within 2-5 days.
Connors also adds "streak" counting and magnitude percentile
(ConnorsRSI composite) for higher accuracy.
"""
import pandas as pd
import numpy as np
from typing import Optional
from strategies.base import BaseStrategy, Signal
from strategies.registry import register_strategy


def _rsi(series: pd.Series, period: int) -> pd.Series:
    """Wilder-smoothed RSI."""
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))


def _streak(close: pd.Series) -> pd.Series:
    """
    Consecutive up/down streak count.
    +1,+2,+3... for consecutive up-closes; -1,-2,-3... for down.
    """
    diff = close.diff()
    streak = pd.Series(0, index=close.index, dtype=float)
    for i in range(1, len(close)):
        if diff.iloc[i] > 0:
            streak.iloc[i] = max(streak.iloc[i - 1], 0) + 1
        elif diff.iloc[i] < 0:
            streak.iloc[i] = min(streak.iloc[i - 1], 0) - 1
        else:
            streak.iloc[i] = 0
    return streak


def _percentile_rank(series: pd.Series, lookback: int = 100) -> pd.Series:
    """Rolling percentile rank of today's 1-day return."""
    ret = series.pct_change()
    result = pd.Series(np.nan, index=series.index)
    for i in range(lookback, len(series)):
        window = ret.iloc[i - lookback:i + 1]
        val = ret.iloc[i]
        if np.isnan(val):
            continue
        result.iloc[i] = (window < val).sum() / lookback * 100
    return result


def _connors_rsi(close: pd.Series) -> pd.Series:
    """
    ConnorsRSI = (RSI(3) of close + RSI(2) of streak + PercentileRank) / 3
    This is the full Connors composite — higher accuracy than RSI(2) alone.
    """
    rsi3 = _rsi(close, 3)
    streak_series = _streak(close)
    rsi2_streak = _rsi(streak_series, 2)
    pct_rank = _percentile_rank(close, 100)
    return (rsi3 + rsi2_streak + pct_rank) / 3


# ──────────────────────────────────────────────────────────────────
# LONG: Price > SMA200 + RSI(2) < 10  →  Buy the dip
# ──────────────────────────────────────────────────────────────────

@register_strategy
class IN09_ConnorsRSI2_Long(BaseStrategy):
    """
    Connors RSI(2) Mean Reversion — Long.

    Entry conditions (ALL must be true on bar i-1):
      1. Close > SMA(200) — we are in a long-term uptrend
      2. RSI(2) < 10     — price is extremely stretched downward
      3. ConnorsRSI < 15  — composite confirms extreme
      4. Close > EMA(50)  — intermediate trend intact
      5. Today's close < yesterday's close (pullback in progress)

    Exit conditions:
      - RSI(2) > 70 (snap-back complete)
      - OR 5 trading days elapsed (time stop)
      - OR stop-loss hit (2× ATR below entry)
    """
    name = "Connors RSI2 Long"

    def __init__(self):
        super().__init__(
            name=self.name, code="IN-09", category="indicator",
            sl_pct=0.035, tp_pct=0.04, direction="long", timeframe="1d"
        )
        self.optimal_regimes = ["trending_up", "ranging"]

    def generate_signals(self, df: pd.DataFrame) -> tuple:
        close = df["Close"]

        # Compute indicators
        sma200 = close.rolling(200).mean()
        ema50 = close.ewm(span=50, adjust=False).mean()
        rsi2 = _rsi(close, 2)
        crsi = _connors_rsi(close)

        # Conditions
        uptrend = close > sma200
        intermediate_ok = close > ema50
        rsi2_extreme = rsi2 < 10
        crsi_extreme = crsi < 15
        pullback = close < close.shift(1)

        raw_entries = uptrend & intermediate_ok & rsi2_extreme & crsi_extreme & pullback

        # Iterative loop to add 5-day time stop
        entries = pd.Series(False, index=df.index)
        exits = pd.Series(False, index=df.index)
        in_position = False
        bars_held = 0

        for i in range(1, len(df)):
            if in_position:
                bars_held += 1
                # Exit: RSI(2) snaps back above 70 OR 5-day time stop
                if rsi2.iloc[i] > 70 or bars_held >= 5:
                    exits.iloc[i] = True
                    in_position = False
                    bars_held = 0
            elif raw_entries.iloc[i]:
                entries.iloc[i] = True
                in_position = True
                bars_held = 0

        return entries.shift(1).fillna(False), exits.shift(1).fillna(False)

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 210:
            return None

        close = df["Close"]
        prev = df.iloc[-2]
        curr = df.iloc[-1]

        sma200 = close.rolling(200).mean().iloc[-2]
        ema50 = close.ewm(span=50, adjust=False).mean().iloc[-2]
        rsi2 = _rsi(close, 2)
        crsi = _connors_rsi(close)

        uptrend = prev["Close"] > sma200
        intermediate_ok = prev["Close"] > ema50
        rsi2_extreme = rsi2.iloc[-2] < 10
        crsi_extreme = crsi.iloc[-2] < 15
        pullback = prev["Close"] < df.iloc[-3]["Close"]

        if uptrend and intermediate_ok and rsi2_extreme and crsi_extreme and pullback:
            entry = curr["Close"]
            atr = prev["ATR_14"] if "ATR_14" in prev.index else entry * 0.02

            # Tight stop (mean-reversion trades are high win-rate, tight risk)
            sl = round(entry - 2.0 * atr, 2)
            # Target: BB mid or +2 ATR
            target = round(entry + 2.5 * atr, 2)

            sig = Signal(
                action="BUY", symbol=symbol, entry=entry,
                stop_loss=sl, target=target,
                confidence=0.82, strategy_name=self.name,
                timeframe=self.timeframe,
                reason=f"ConnorsRSI2 extreme dip | RSI(2)={rsi2.iloc[-2]:.0f} | CRSI={crsi.iloc[-2]:.0f}"
            )
            return sig if sig.is_valid(1.0) else None
        return None


# ──────────────────────────────────────────────────────────────────
# SHORT: Price < SMA200 + RSI(2) > 90  →  Sell the rip
# ──────────────────────────────────────────────────────────────────

@register_strategy
class IN09_ConnorsRSI2_Short(BaseStrategy):
    """
    Connors RSI(2) Mean Reversion — Short.

    Entry: Price < SMA200 + RSI(2) > 90 + ConnorsRSI > 85
    Exit: RSI(2) < 30 or time stop
    """
    name = "Connors RSI2 Short"

    def __init__(self):
        super().__init__(
            name=self.name, code="IN-09S", category="indicator",
            sl_pct=0.035, tp_pct=0.04, direction="short", timeframe="1d"
        )
        self.optimal_regimes = ["trending_down", "ranging"]

    def generate_signals(self, df: pd.DataFrame) -> tuple:
        close = df["Close"]

        sma200 = close.rolling(200).mean()
        ema50 = close.ewm(span=50, adjust=False).mean()
        rsi2 = _rsi(close, 2)
        crsi = _connors_rsi(close)

        downtrend = close < sma200
        intermediate_ok = close < ema50
        rsi2_extreme = rsi2 > 90
        crsi_extreme = crsi > 85
        rally = close > close.shift(1)

        raw_entries = downtrend & intermediate_ok & rsi2_extreme & crsi_extreme & rally

        # Iterative loop to add 5-day time stop
        entries = pd.Series(False, index=df.index)
        exits = pd.Series(False, index=df.index)
        in_position = False
        bars_held = 0

        for i in range(1, len(df)):
            if in_position:
                bars_held += 1
                if rsi2.iloc[i] < 30 or bars_held >= 5:
                    exits.iloc[i] = True
                    in_position = False
                    bars_held = 0
            elif raw_entries.iloc[i]:
                entries.iloc[i] = True
                in_position = True
                bars_held = 0

        return entries.shift(1).fillna(False), exits.shift(1).fillna(False)

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 210:
            return None

        close = df["Close"]
        prev = df.iloc[-2]
        curr = df.iloc[-1]

        sma200 = close.rolling(200).mean().iloc[-2]
        ema50 = close.ewm(span=50, adjust=False).mean().iloc[-2]
        rsi2 = _rsi(close, 2)
        crsi = _connors_rsi(close)

        downtrend = prev["Close"] < sma200
        intermediate_ok = prev["Close"] < ema50
        rsi2_extreme = rsi2.iloc[-2] > 90
        crsi_extreme = crsi.iloc[-2] > 85
        rally = prev["Close"] > df.iloc[-3]["Close"]

        if downtrend and intermediate_ok and rsi2_extreme and crsi_extreme and rally:
            entry = curr["Close"]
            atr = prev["ATR_14"] if "ATR_14" in prev.index else entry * 0.02

            sl = round(entry + 2.0 * atr, 2)
            target = round(entry - 2.5 * atr, 2)

            sig = Signal(
                action="SELL", symbol=symbol, entry=entry,
                stop_loss=sl, target=target,
                confidence=0.75, strategy_name=self.name,
                timeframe=self.timeframe,
                reason=f"ConnorsRSI2 extreme rip | RSI(2)={rsi2.iloc[-2]:.0f} | CRSI={crsi.iloc[-2]:.0f}"
            )
            return sig if sig.is_valid(1.0) else None
        return None

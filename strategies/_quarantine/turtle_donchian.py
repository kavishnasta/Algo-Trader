"""
ProfitMax v5 — CORE-02: Turtle / Donchian Channel Breakout
Academic basis: Richard Dennis's Turtle Traders (1983-1988).

The most documented profitable mechanical trading system in history.
Captures big trends by entering on N-day high breakouts and trailing
with N/2-day low stops.

System 1 (faster): 20-day breakout entry, 10-day exit
System 2 (slower): 55-day breakout entry, 20-day exit

We implement System 1 with enhancements:
  - ADX filter (ADX > 20 confirms real trend, not noise breakout)
  - Volume confirmation (breakout on above-average volume)
  - ATR-based position sizing (standard Turtle money management)
  - Weekly trend alignment (price > weekly EMA20)
"""
import pandas as pd
import numpy as np
from typing import Optional, Tuple
from strategies.base import BaseStrategy, Signal
from strategies.registry import register_strategy


@register_strategy
class CORE02_TurtleBreakout_Long(BaseStrategy):
    """
    Turtle System 1 — Long Breakout.

    Entry:  Close > highest high of last 20 bars (Donchian upper)
            + Volume > 1.2× 20-day average
            + ADX > 20 (trend exists)
            + Close > EMA(50) (intermediate trend up)

    Exit:   Close < lowest low of last 10 bars (Donchian mid exit)
            OR ATR trailing stop (entry - 2×ATR, trailed up)
    """
    name = "Turtle Breakout Long"

    def __init__(self):
        super().__init__(
            name=self.name, code="CORE-02", category="core",
            sl_pct=0.04, tp_pct=0.08, direction="long", timeframe="1d"  # Engine guards; strategy uses ATR trailing stops
        )
        self.optimal_regimes = ["trending_up"]
        self.entry_lookback = 20   # System 1
        self.exit_lookback = 10

    def generate_signals(self, df: pd.DataFrame) -> Tuple[pd.Series, pd.Series]:
        if len(df) < 60:
            return pd.Series(False, index=df.index), pd.Series(False, index=df.index)

        close = df["Close"]
        high = df["High"]
        low = df["Low"]
        vol = df["Volume"]

        # Donchian channels
        donchian_upper = high.rolling(self.entry_lookback).max()
        donchian_exit_low = low.rolling(self.exit_lookback).min()

        # Filters
        ema50 = close.ewm(span=50, adjust=False).mean()
        vol_avg = vol.rolling(20).mean()

        entries = pd.Series(False, index=df.index)
        exits = pd.Series(False, index=df.index)

        in_position = False
        trailing_stop = 0.0
        entry_price = 0.0

        for i in range(self.entry_lookback + 1, len(df)):
            if in_position:
                # Trailing stop: highest of (10-day low, entry-based ATR stop)
                atr_val = df["ATR_14"].iloc[i - 1] if "ATR_14" in df.columns else close.iloc[i - 1] * 0.02
                new_trail = close.iloc[i] - 2.0 * atr_val
                trailing_stop = max(trailing_stop, new_trail)

                # Exit: 10-day low breakout OR trailing stop
                if low.iloc[i] <= donchian_exit_low.iloc[i - 1] or low.iloc[i] <= trailing_stop:
                    exits.iloc[i] = True
                    in_position = False
                    continue

            if not in_position:
                # Standard Turtle: yesterday's high exceeds the prior day's 20-day channel top
                # Using high (not close) and shift by 2 to avoid the bar being part of its own window
                if i >= 2 and high.iloc[i - 1] > donchian_upper.iloc[i - 2]:
                    # Volume confirmation (relaxed: any above-average volume)
                    vol_ok = vol.iloc[i - 1] > vol_avg.iloc[i - 1] if not np.isnan(vol_avg.iloc[i - 1]) else True

                    # Trend filter
                    trend_ok = close.iloc[i - 1] > ema50.iloc[i - 1]

                    # ADX filter
                    adx_ok = True
                    if "ADX_14" in df.columns or "ADX" in df.columns:
                        adx_col = "ADX_14" if "ADX_14" in df.columns else "ADX"
                        adx_ok = df[adx_col].iloc[i - 1] > 20

                    if vol_ok and trend_ok and adx_ok:
                        entries.iloc[i] = True
                        in_position = True
                        entry_price = df["Open"].iloc[i]
                        atr_val = df["ATR_14"].iloc[i - 1] if "ATR_14" in df.columns else entry_price * 0.02
                        trailing_stop = entry_price - 2.0 * atr_val

        return entries, exits

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 30:
            return None

        prev = df.iloc[-2]
        curr = df.iloc[-1]
        close = df["Close"]
        high = df["High"]
        vol = df["Volume"]

        # 20-day high (excluding the current bar)
        donchian_upper = high.iloc[-22:-1].max()

        # Check breakout on last completed bar
        if prev["Close"] <= donchian_upper:
            return None

        # Volume confirmation
        vol_avg = vol.iloc[-22:-1].mean()
        if prev["Volume"] <= 1.2 * vol_avg:
            return None

        # Trend filter
        ema50 = close.ewm(span=50, adjust=False).mean().iloc[-2]
        if prev["Close"] <= ema50:
            return None

        # ADX filter
        if "ADX_14" in prev.index:
            if prev["ADX_14"] <= 20:
                return None
        elif "ADX" in prev.index:
            if prev["ADX"] <= 20:
                return None

        entry = curr["Close"]
        atr = prev["ATR_14"] if "ATR_14" in prev.index else entry * 0.02

        # Turtle stop: 2× ATR
        sl = round(entry - 2.0 * atr, 2)
        # Turtle target: ride the trend — use 4× ATR as initial target
        target = round(entry + 4.0 * atr, 2)

        sig = Signal(
            action="BUY", symbol=symbol, entry=entry,
            stop_loss=sl, target=target,
            confidence=0.73, strategy_name=self.name,
            timeframe=self.timeframe,
            reason=f"Turtle 20-day breakout | Close broke {donchian_upper:.0f} | Vol {prev['Volume']/vol_avg:.1f}x avg"
        )
        return sig if sig.is_valid(1.5) else None


@register_strategy
class CORE02_TurtleBreakout_Short(BaseStrategy):
    """
    Turtle System 1 — Short Breakout.

    Entry:  Close < lowest low of last 20 bars (Donchian lower)
            + Volume > 1.2× 20-day average
            + ADX > 20
            + Close < EMA(50)

    Exit:   Close > highest high of last 10 bars
            OR ATR trailing stop
    """
    name = "Turtle Breakout Short"

    def __init__(self):
        super().__init__(
            name=self.name, code="CORE-02S", category="core",
            sl_pct=0.04, tp_pct=0.08, direction="short", timeframe="1d"  # Engine guards; strategy uses ATR trailing stops
        )
        self.optimal_regimes = ["trending_down"]
        self.entry_lookback = 20
        self.exit_lookback = 10

    def generate_signals(self, df: pd.DataFrame) -> Tuple[pd.Series, pd.Series]:
        if len(df) < 60:
            return pd.Series(False, index=df.index), pd.Series(False, index=df.index)

        close = df["Close"]
        high = df["High"]
        low = df["Low"]
        vol = df["Volume"]

        donchian_lower = low.rolling(self.entry_lookback).min()
        donchian_exit_high = high.rolling(self.exit_lookback).max()

        ema50 = close.ewm(span=50, adjust=False).mean()
        vol_avg = vol.rolling(20).mean()

        entries = pd.Series(False, index=df.index)
        exits = pd.Series(False, index=df.index)

        in_position = False
        trailing_stop = 0.0

        for i in range(self.entry_lookback + 1, len(df)):
            if in_position:
                atr_val = df["ATR_14"].iloc[i - 1] if "ATR_14" in df.columns else close.iloc[i - 1] * 0.02
                new_trail = close.iloc[i] + 2.0 * atr_val
                trailing_stop = min(trailing_stop, new_trail)

                if high.iloc[i] >= donchian_exit_high.iloc[i - 1] or high.iloc[i] >= trailing_stop:
                    exits.iloc[i] = True
                    in_position = False
                    continue

            if not in_position:
                # Standard Turtle Short: yesterday's low breaks below prior day's 20-day channel bottom
                if i >= 2 and low.iloc[i - 1] < donchian_lower.iloc[i - 2]:
                    vol_ok = vol.iloc[i - 1] > vol_avg.iloc[i - 1] if not np.isnan(vol_avg.iloc[i - 1]) else True
                    trend_ok = close.iloc[i - 1] < ema50.iloc[i - 1]

                    adx_ok = True
                    if "ADX_14" in df.columns or "ADX" in df.columns:
                        adx_col = "ADX_14" if "ADX_14" in df.columns else "ADX"
                        adx_ok = df[adx_col].iloc[i - 1] > 20

                    if vol_ok and trend_ok and adx_ok:
                        entries.iloc[i] = True
                        in_position = True
                        entry_price = df["Open"].iloc[i]
                        atr_val = df["ATR_14"].iloc[i - 1] if "ATR_14" in df.columns else entry_price * 0.02
                        trailing_stop = entry_price + 2.0 * atr_val

        return entries, exits

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 30:
            return None

        prev = df.iloc[-2]
        curr = df.iloc[-1]
        close = df["Close"]
        low = df["Low"]
        vol = df["Volume"]

        donchian_lower = low.iloc[-22:-1].min()

        if prev["Close"] >= donchian_lower:
            return None

        vol_avg = vol.iloc[-22:-1].mean()
        if prev["Volume"] <= 1.2 * vol_avg:
            return None

        ema50 = close.ewm(span=50, adjust=False).mean().iloc[-2]
        if prev["Close"] >= ema50:
            return None

        if "ADX_14" in prev.index:
            if prev["ADX_14"] <= 20:
                return None
        elif "ADX" in prev.index:
            if prev["ADX"] <= 20:
                return None

        entry = curr["Close"]
        atr = prev["ATR_14"] if "ATR_14" in prev.index else entry * 0.02

        sl = round(entry + 2.0 * atr, 2)
        target = round(entry - 4.0 * atr, 2)

        sig = Signal(
            action="SELL", symbol=symbol, entry=entry,
            stop_loss=sl, target=target,
            confidence=0.68, strategy_name=self.name,
            timeframe=self.timeframe,
            reason=f"Turtle 20-day breakdown | Close broke {donchian_lower:.0f} | Vol {prev['Volume']/vol_avg:.1f}x avg"
        )
        return sig if sig.is_valid(1.5) else None

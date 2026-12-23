"""
ProfitMax v5 — IN06: RSI Divergence
Catches trend exhaustion via price/RSI divergence.
Bullish: Price lower low + RSI higher low.
Bearish: Price higher high + RSI lower high.
"""
import pandas as pd
import numpy as np
from typing import Optional
from strategies.base import BaseStrategy, Signal
from strategies.registry import register_strategy


def _find_swing_lows(series: pd.Series, window: int = 5) -> pd.Series:
    """Find local minima within a rolling window."""
    return (series == series.rolling(window * 2 + 1, center=True).min())


def _find_swing_highs(series: pd.Series, window: int = 5) -> pd.Series:
    """Find local maxima within a rolling window."""
    return (series == series.rolling(window * 2 + 1, center=True).max())


@register_strategy
class IN06_RSI_Divergence_Bull(BaseStrategy):
    """
    Bullish RSI Divergence.
    Entry: Price makes lower low + RSI makes higher low + Volume > avg + EMA20 slope flattening.
    """
    name = "RSI Divergence Bull"

    def __init__(self):
        super().__init__(name=self.name, code="IN-06", category="indicator",
                         sl_pct=0.025, tp_pct=0.05, direction="long", timeframe="1d")
        self.optimal_regimes = ["ranging", "trending_down"]

    def generate_signals(self, df: pd.DataFrame) -> tuple:
        c, rsi = df["Close"], df["RSI_14"]

        # Find swing lows
        price_sl = _find_swing_lows(c, 5)
        rsi_sl = _find_swing_lows(rsi, 5)

        entries = pd.Series(False, index=df.index)

        # Look for divergence: price lower low, RSI higher low
        for i in range(20, len(df)):
            if not price_sl.iloc[i]:
                continue
            # Find previous swing low in price
            for j in range(i - 5, max(i - 30, 0), -1):
                if price_sl.iloc[j]:
                    # Price made lower low
                    if c.iloc[i] < c.iloc[j]:
                        # RSI made higher low → bullish divergence
                        if rsi.iloc[i] > rsi.iloc[j] and rsi.iloc[i] < 45:
                            if df["Vol_Ratio"].iloc[i] > 1.0:
                                entries.iloc[i] = True
                    break

        exits = (rsi > 65) | (c < c.shift(1) * 0.97)
        return entries.shift(1).fillna(False), exits.shift(1).fillna(False)

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 30:
            return None
        prev, curr = df.iloc[-2], df.iloc[-1]
        rsi_vals = df["RSI_14"].iloc[-30:-1]
        close_vals = df["Close"].iloc[-30:-1]

        # 1. Try swing low detection
        price_swings = close_vals[_find_swing_lows(close_vals, 2)]
        rsi_swings = rsi_vals[_find_swing_lows(rsi_vals, 2)]

        has_divergence = False
        lowest_price = float(prev["Low"])

        if len(price_swings) >= 2 and len(rsi_swings) >= 2:
            if price_swings.iloc[-1] < price_swings.iloc[-2] and rsi_swings.iloc[-1] > rsi_swings.iloc[-2]:
                has_divergence = True
                lowest_price = float(price_swings.iloc[-1])

        # 2. Fallback: 10-bar windowed divergence check
        if not has_divergence:
            price_old = float(close_vals.iloc[:-10].min())
            price_new = float(close_vals.iloc[-10:].min())
            rsi_old = float(rsi_vals.iloc[:-10].min())
            rsi_new = float(rsi_vals.iloc[-10:].min())
            if price_new < price_old and rsi_new > rsi_old and prev["RSI_14"] < 48:
                has_divergence = True
                lowest_price = min(price_new, float(prev["Low"]))

        if has_divergence and prev["RSI_14"] < 50:
            entry = float(curr["Close"])
            atr = float(prev.get("ATR_14", entry * 0.02))
            sig = Signal(
                action="BUY", symbol=symbol, entry=entry,
                stop_loss=round(lowest_price - 0.5 * atr, 2),
                target=round(entry + 3.0 * atr, 2),
                confidence=0.80, strategy_name=self.name,
                timeframe=self.timeframe,
                reason=f"Bullish RSI divergence | RSI={prev['RSI_14']:.1f}"
            )
            return sig if sig.is_valid(1.5) else None
        return None


@register_strategy
class IN06_RSI_Divergence_Bear(BaseStrategy):
    """
    Bearish RSI Divergence — SHORT variant.
    Price higher high + RSI lower high.
    """
    name = "RSI Divergence Bear"

    def __init__(self):
        super().__init__(name=self.name, code="IN-06S", category="indicator",
                         sl_pct=0.025, tp_pct=0.05, direction="short", timeframe="1d")
        self.optimal_regimes = ["ranging", "trending_up"]

    def generate_signals(self, df: pd.DataFrame) -> tuple:
        c, rsi = df["Close"], df["RSI_14"]
        price_sh = _find_swing_highs(c, 5)

        entries = pd.Series(False, index=df.index)

        for i in range(20, len(df)):
            if not price_sh.iloc[i]:
                continue
            for j in range(i - 5, max(i - 30, 0), -1):
                if price_sh.iloc[j]:
                    if c.iloc[i] > c.iloc[j]:
                        if rsi.iloc[i] < rsi.iloc[j] and rsi.iloc[i] > 55:
                            if df["Vol_Ratio"].iloc[i] > 1.0:
                                entries.iloc[i] = True
                    break

        exits = (rsi < 35) | (c > c.shift(1) * 1.03)
        return entries.shift(1).fillna(False), exits.shift(1).fillna(False)

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 40:
            return None
        prev = df.iloc[-2]
        close_vals = df["Close"].iloc[-30:-1]
        rsi_vals = df["RSI_14"].iloc[-30:-1]

        price_highs = close_vals[_find_swing_highs(close_vals, 3)]
        rsi_highs = rsi_vals[_find_swing_highs(rsi_vals, 3)]

        if len(price_highs) < 2 or len(rsi_highs) < 2:
            return None

        if price_highs.iloc[-1] > price_highs.iloc[-2]:
            if rsi_highs.iloc[-1] < rsi_highs.iloc[-2] and rsi_highs.iloc[-1] > 55:
                if prev.get("Vol_Ratio", 1.0) > 1.0:
                    entry = df.iloc[-1]["Close"]
                    atr = prev["ATR_14"] if "ATR_14" in prev.index else entry * 0.02
                    sig = Signal(
                        action="SELL", symbol=symbol, entry=entry,
                        stop_loss=round(price_highs.iloc[-1] + 0.3 * atr, 2),
                        target=round(entry - 3.0 * atr, 2),
                        confidence=0.68, strategy_name=self.name,
                        timeframe=self.timeframe,
                        reason=f"Bearish RSI divergence | RSI={prev['RSI_14']:.0f}"
                    )
                    return sig if sig.is_valid(1.5) else None
        return None

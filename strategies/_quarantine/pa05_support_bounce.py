"""
ProfitMax v5 — PA05: Support/Resistance Bounce
Horizontal level bounces using rolling highs/lows.
"""
import pandas as pd
from typing import Optional
from strategies.base import BaseStrategy, Signal
from strategies.registry import register_strategy


@register_strategy
class PA05_SupportBounce(BaseStrategy):
    """
    Support Bounce — Long.
    Price touches 20-day rolling low zone + Bullish candle + Volume > avg + RSI < 45.
    """
    name = "Support Bounce"

    def __init__(self):
        super().__init__(name=self.name, code="PA-05", category="pa",
                         sl_pct=0.02, tp_pct=0.04, direction="long", timeframe="1d")
        self.optimal_regimes = ["ranging", "trending_up"]

    def generate_signals(self, df: pd.DataFrame) -> tuple:
        c, o, l = df["Close"], df["Open"], df["Low"]
        low_20 = l.rolling(20).min()

        # Condition 1: Price near support (within 1% of 20-day low)
        near_support = (l <= low_20 * 1.01) & (l >= low_20 * 0.99)

        # Condition 2: Bullish rejection candle
        bullish = c > o

        # Condition 3: Volume > average
        vol_ok = df["Vol_Ratio"] > 1.0

        # Condition 4: RSI not overbought
        rsi_ok = df["RSI_14"] < 45

        entries = near_support & bullish & vol_ok & rsi_ok
        exits = (c >= df["BB_Mid"]) | (df["RSI_14"] > 65) | (c < low_20)

        return entries.shift(1).fillna(False), exits.shift(1).fillna(False)

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 25:
            return None
        prev = df.iloc[-2]
        curr = df.iloc[-1]

        low_20 = df["Low"].iloc[-22:-2].min()
        near_support = low_20 * 0.99 <= prev["Low"] <= low_20 * 1.01
        bullish = prev["Close"] > prev["Open"]
        vol_ok = prev.get("Vol_Ratio", 1.0) > 1.0
        rsi_ok = prev["RSI_14"] < 45

        if near_support and bullish and vol_ok and rsi_ok:
            entry = curr["Close"]
            atr = prev["ATR_14"] if "ATR_14" in prev.index else entry * 0.02
            sig = Signal(
                action="BUY", symbol=symbol, entry=entry,
                stop_loss=round(low_20 - 0.3 * atr, 2),
                target=round(entry + 2.5 * atr, 2),
                confidence=0.70, strategy_name=self.name,
                timeframe=self.timeframe,
                reason=f"Support bounce at 20-day low | RSI={prev['RSI_14']:.0f}"
            )
            return sig if sig.is_valid(1.5) else None
        return None


@register_strategy
class PA05_ResistanceRejection(BaseStrategy):
    """
    Resistance Rejection — SHORT variant.
    Price touches 20-day high zone + Bearish candle + Volume > avg.
    """
    name = "Resistance Rejection"

    def __init__(self):
        super().__init__(name=self.name, code="PA-05S", category="pa",
                         sl_pct=0.02, tp_pct=0.04, direction="short", timeframe="1d")
        self.optimal_regimes = ["ranging", "trending_down"]

    def generate_signals(self, df: pd.DataFrame) -> tuple:
        c, o, h = df["Close"], df["Open"], df["High"]
        high_20 = h.rolling(20).max()

        near_resist = (h >= high_20 * 0.99) & (h <= high_20 * 1.01)
        bearish = c < o
        vol_ok = df["Vol_Ratio"] > 1.0
        rsi_high = df["RSI_14"] > 55

        entries = near_resist & bearish & vol_ok & rsi_high
        exits = (c <= df["BB_Mid"]) | (df["RSI_14"] < 35) | (c > high_20)

        return entries.shift(1).fillna(False), exits.shift(1).fillna(False)

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 25:
            return None
        prev = df.iloc[-2]
        curr = df.iloc[-1]

        high_20 = df["High"].iloc[-22:-2].max()
        near_resist = high_20 * 0.99 <= prev["High"] <= high_20 * 1.01
        bearish = prev["Close"] < prev["Open"]
        vol_ok = prev.get("Vol_Ratio", 1.0) > 1.0
        rsi_high = prev["RSI_14"] > 55

        if near_resist and bearish and vol_ok and rsi_high:
            entry = curr["Close"]
            atr = prev["ATR_14"] if "ATR_14" in prev.index else entry * 0.02
            sig = Signal(
                action="SELL", symbol=symbol, entry=entry,
                stop_loss=round(high_20 + 0.3 * atr, 2),
                target=round(entry - 2.5 * atr, 2),
                confidence=0.68, strategy_name=self.name,
                timeframe=self.timeframe,
                reason=f"Resistance rejection at 20-day high | RSI={prev['RSI_14']:.0f}"
            )
            return sig if sig.is_valid(1.5) else None
        return None

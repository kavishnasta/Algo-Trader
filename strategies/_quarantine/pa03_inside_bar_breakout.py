"""
ProfitMax v5 — PA03: Inside Bar Breakout
Low-risk entry after volatility contraction.
Bidirectional: Long above mother bar high, Short below mother bar low.
"""
import pandas as pd
from typing import Optional
from strategies.base import BaseStrategy, Signal
from strategies.registry import register_strategy


@register_strategy
class PA03_InsideBarBreakout(BaseStrategy):
    """
    Inside Bar Breakout — Long.
    Entry: Inside bar (H < PrevH, L > PrevL) followed by close above Mother Bar High
    + Volume > 1.3× avg + ADX > 20.
    """
    name = "Inside Bar Breakout"

    def __init__(self):
        super().__init__(name=self.name, code="PA-03", category="pa",
                         sl_pct=0.03, tp_pct=0.06, direction="long", timeframe="1d")
        self.optimal_regimes = ["trending_up", "ranging"]

    def generate_signals(self, df: pd.DataFrame) -> tuple:
        h, l, c = df["High"], df["Low"], df["Close"]

        # Condition 1: Inside bar pattern (yesterday)
        is_inside = (h.shift(1) < h.shift(2)) & (l.shift(1) > l.shift(2))

        # Condition 2: Breakout above mother bar high (today)
        breakout_up = c > h.shift(2)

        # Condition 3: Volume confirmation
        vol_ok = df["Vol_Ratio"] > 1.3

        # Condition 4: Trend strength (not choppy)
        adx_ok = df["ADX"] > 20

        entries = is_inside & breakout_up & vol_ok & adx_ok
        exits = c < df["EMA_20"]

        return entries.shift(1).fillna(False), exits.shift(1).fillna(False)

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 5:
            return None
        prev = df.iloc[-2]   # Yesterday
        prev2 = df.iloc[-3]  # Day before yesterday (inside bar)
        prev3 = df.iloc[-4]  # Mother bar
        curr = df.iloc[-1]

        is_inside = prev2["High"] < prev3["High"] and prev2["Low"] > prev3["Low"]
        breakout = prev["Close"] > prev3["High"]
        vol_ok = prev.get("Vol_Ratio", 1.0) > 1.3
        adx_ok = prev.get("ADX", 25) > 20

        if is_inside and breakout and vol_ok and adx_ok:
            entry = curr["Close"]
            atr = prev["ATR_14"] if "ATR_14" in prev.index else entry * 0.02
            sl = prev2["Low"] - 0.2 * atr  # Below inside bar low
            tp = entry + 2.5 * (entry - sl)
            sig = Signal(
                action="BUY", symbol=symbol, entry=entry,
                stop_loss=round(sl, 2), target=round(tp, 2),
                confidence=0.72, strategy_name=self.name,
                timeframe=self.timeframe,
                reason="Inside bar breakout above mother bar high"
            )
            return sig if sig.is_valid(1.5) else None
        return None


@register_strategy
class PA03_Short_InsideBarBreakdown(BaseStrategy):
    """
    Inside Bar Breakdown — SHORT variant.
    Close below Mother Bar Low after inside bar contraction.
    """
    name = "Short Inside Bar Breakdown"

    def __init__(self):
        super().__init__(name=self.name, code="PA-03S", category="pa",
                         sl_pct=0.03, tp_pct=0.06, direction="short", timeframe="1d")
        self.optimal_regimes = ["trending_down", "ranging"]

    def generate_signals(self, df: pd.DataFrame) -> tuple:
        h, l, c = df["High"], df["Low"], df["Close"]
        is_inside = (h.shift(1) < h.shift(2)) & (l.shift(1) > l.shift(2))
        breakdown = c < l.shift(2)
        vol_ok = df["Vol_Ratio"] > 1.3
        adx_ok = df["ADX"] > 20

        entries = is_inside & breakdown & vol_ok & adx_ok
        exits = c > df["EMA_20"]

        return entries.shift(1).fillna(False), exits.shift(1).fillna(False)

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 5:
            return None
        prev = df.iloc[-2]
        prev2 = df.iloc[-3]
        prev3 = df.iloc[-4]
        curr = df.iloc[-1]

        is_inside = prev2["High"] < prev3["High"] and prev2["Low"] > prev3["Low"]
        breakdown = prev["Close"] < prev3["Low"]
        vol_ok = prev.get("Vol_Ratio", 1.0) > 1.3
        adx_ok = prev.get("ADX", 25) > 20

        if is_inside and breakdown and vol_ok and adx_ok:
            entry = curr["Close"]
            atr = prev["ATR_14"] if "ATR_14" in prev.index else entry * 0.02
            sl = prev2["High"] + 0.2 * atr
            tp = entry - 2.5 * (sl - entry)
            sig = Signal(
                action="SELL", symbol=symbol, entry=entry,
                stop_loss=round(sl, 2), target=round(tp, 2),
                confidence=0.70, strategy_name=self.name,
                timeframe=self.timeframe,
                reason="Inside bar breakdown below mother bar low"
            )
            return sig if sig.is_valid(1.5) else None
        return None

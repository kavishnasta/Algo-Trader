"""
ProfitMax v5 — IN08: Bollinger Band Reversion
Mean reversion strategy — buy at lower BB, short at upper BB.
Best in ranging/sideways markets.
"""
import pandas as pd
from typing import Optional
from strategies.base import BaseStrategy, Signal
from strategies.registry import register_strategy


@register_strategy
class IN08_BollingerReversion_Long(BaseStrategy):
    """
    Bollinger Band Reversion — Long.
    Entry: Price pierces lower BB + closes back inside + RSI < 30 + Volume > avg
    Exit: Price reaches BB mid or RSI > 55
    """
    name = "BB Reversion Long"

    def __init__(self):
        super().__init__(name=self.name, code="IN-08", category="indicator",
                         sl_pct=0.02, tp_pct=0.03, direction="long", timeframe="1d")
        self.optimal_regimes = ["ranging"]

    def generate_signals(self, df: pd.DataFrame) -> tuple:
        c = df["Close"]

        # Condition 1: Price pierced below lower BB (yesterday) and closed back inside (today)
        pierced_below = df["Low"].shift(1) < df["BB_Lower"].shift(1)
        closed_inside = c > df["BB_Lower"]

        # Condition 2: RSI oversold
        rsi_oversold = df["RSI_14"] < 35

        # Condition 3: Volume confirmation
        vol_ok = df["Vol_Ratio"] > 1.0

        # Condition 4: Not in a strong downtrend (ADX < 30 or EMA20 slope flat)
        not_strong_trend = df["ADX"] < 30

        entries = pierced_below & closed_inside & rsi_oversold & vol_ok & not_strong_trend

        # Exit at BB middle or RSI > 55
        exits = (c >= df["BB_Mid"]) | (df["RSI_14"] > 55)

        return entries.shift(1).fillna(False), exits.shift(1).fillna(False)

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 25:
            return None
        prev = df.iloc[-2]
        prev2 = df.iloc[-3]
        curr = df.iloc[-1]

        pierced = prev2["Low"] < prev2.get("BB_Lower", prev2["Close"] * 0.96)
        closed_inside = prev["Close"] > prev.get("BB_Lower", prev["Close"] * 0.96)
        rsi_ok = prev["RSI_14"] < 35
        vol_ok = prev.get("Vol_Ratio", 1.0) > 1.0
        not_trend = prev.get("ADX", 20) < 30

        if pierced and closed_inside and rsi_ok and vol_ok and not_trend:
            entry = curr["Close"]
            atr = prev["ATR_14"] if "ATR_14" in prev.index else entry * 0.02
            target = prev.get("BB_Mid", entry + 2 * atr)
            sig = Signal(
                action="BUY", symbol=symbol, entry=entry,
                stop_loss=round(prev2["Low"] - 0.3 * atr, 2),
                target=round(target, 2),
                confidence=0.68, strategy_name=self.name,
                timeframe=self.timeframe,
                reason=f"BB reversion at lower band | RSI={prev['RSI_14']:.0f}"
            )
            return sig if sig.is_valid(1.5) else None
        return None


@register_strategy
class IN08_BollingerReversion_Short(BaseStrategy):
    """
    Bollinger Band Reversion — Short.
    Price pierces upper BB + closes back inside + RSI > 70.
    """
    name = "BB Reversion Short"

    def __init__(self):
        super().__init__(name=self.name, code="IN-08S", category="indicator",
                         sl_pct=0.02, tp_pct=0.03, direction="short", timeframe="1d")
        self.optimal_regimes = ["ranging"]

    def generate_signals(self, df: pd.DataFrame) -> tuple:
        c = df["Close"]

        pierced_above = df["High"].shift(1) > df["BB_Upper"].shift(1)
        closed_inside = c < df["BB_Upper"]
        rsi_overbought = df["RSI_14"] > 65
        vol_ok = df["Vol_Ratio"] > 1.0
        not_strong_trend = df["ADX"] < 30

        entries = pierced_above & closed_inside & rsi_overbought & vol_ok & not_strong_trend
        exits = (c <= df["BB_Mid"]) | (df["RSI_14"] < 45)

        return entries.shift(1).fillna(False), exits.shift(1).fillna(False)

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 25:
            return None
        prev = df.iloc[-2]
        prev2 = df.iloc[-3]
        curr = df.iloc[-1]

        pierced = prev2["High"] > prev2.get("BB_Upper", prev2["Close"] * 1.04)
        closed_inside = prev["Close"] < prev.get("BB_Upper", prev["Close"] * 1.04)
        rsi_ok = prev["RSI_14"] > 65
        vol_ok = prev.get("Vol_Ratio", 1.0) > 1.0
        not_trend = prev.get("ADX", 20) < 30

        if pierced and closed_inside and rsi_ok and vol_ok and not_trend:
            entry = curr["Close"]
            atr = prev["ATR_14"] if "ATR_14" in prev.index else entry * 0.02
            target = prev.get("BB_Mid", entry - 2 * atr)
            sig = Signal(
                action="SELL", symbol=symbol, entry=entry,
                stop_loss=round(prev2["High"] + 0.3 * atr, 2),
                target=round(target, 2),
                confidence=0.65, strategy_name=self.name,
                timeframe=self.timeframe,
                reason=f"BB reversion at upper band | RSI={prev['RSI_14']:.0f}"
            )
            return sig if sig.is_valid(1.5) else None
        return None

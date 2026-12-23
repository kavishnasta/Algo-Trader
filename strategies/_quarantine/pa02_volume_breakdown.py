"""
ProfitMax v5 — PA02 Short: Volume Breakdown
Short variant of Volume Breakout — price breaks 20-day LOW with volume surge.
"""
import pandas as pd
from typing import Optional
from strategies.base import BaseStrategy, Signal
from strategies.registry import register_strategy


@register_strategy
class PA02_Volume_Breakdown(BaseStrategy):
    """
    Volume Breakdown — SHORT.
    Entry: Price breaks below 20-day low + Volume > 2× avg + ATR > 0.3%.
    """
    name = "Volume Breakdown"

    def __init__(self):
        super().__init__(name=self.name, code="PA-02S", category="pa",
                         sl_pct=0.025, tp_pct=0.05, direction="short", timeframe="1d")
        self.optimal_regimes = ["trending_down", "high_vol"]

    def generate_signals(self, df: pd.DataFrame) -> tuple:
        # Condition 1: Price breakdown below 20-day low
        breakdown = df["Close"] < df["Low_20"].shift(1)

        # Condition 2: Volume > 2x average
        vol_surge = df["Vol_Ratio"] > 2.0

        # Condition 3: ATR filter
        sufficient_atr = df["ATR_pct"] > 0.3

        entries = breakdown & vol_surge & sufficient_atr
        exits = df["Close"] > df["EMA_20"]
        exits = exits & ~exits.shift(1).fillna(False)

        return entries.shift(1).fillna(False), exits.shift(1).fillna(False)

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 25:
            return None
        prev = df.iloc[-2]
        curr = df.iloc[-1]

        breakdown = prev["Close"] < prev["Low_20"]
        vol_surge = prev.get("Vol_Ratio", 1.0) > 2.0
        sufficient_atr = prev.get("ATR_pct", 0.5) > 0.3

        if breakdown and vol_surge and sufficient_atr:
            entry = curr["Close"]
            atr = prev["ATR_14"] if "ATR_14" in prev.index else entry * 0.025
            sig = Signal(
                action="SELL", symbol=symbol, entry=entry,
                stop_loss=round(entry + 1.5 * atr, 2),
                target=round(entry - 2.5 * atr, 2),
                confidence=0.75, strategy_name=self.name,
                timeframe=self.timeframe,
                reason="Price breakdown below 20-day low with volume surge"
            )
            return sig if sig.is_valid(1.5) else None
        return None

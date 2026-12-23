"""
ProfitMax Research — Price Action Strategies (PA-01 through PA-05)
All strategies require MINIMUM 3 conditions to fire.
Volume confirmation is mandatory on all breakout strategies.
"""
import pandas as pd
from typing import Optional
from strategies.base import BaseStrategy, Signal
from strategies.registry import register_strategy

@register_strategy
class PA02_Volume_Breakout(BaseStrategy):
    """
    Breakout with Volume Surge.
    Entry: Price breaks 20-day high + volume > 2× 20-day avg + ATR filter.
    Exit: Price drops below EMA20.
    3 conditions: Price breakout + Volume > 2x + ATR > 0.3%.
    """
    name = "Volume Breakout"

    def __init__(self):
        super().__init__(name=self.name, code="PA-02", category="pa", sl_pct=0.025, tp_pct=0.05)

    def generate_signals(self, df: pd.DataFrame) -> tuple:
        # Condition 1: Price breakout above 20-day high
        breakout = df["Close"] > df["High_20"].shift(1)

        # Condition 2: Volume > 2x average (institutional conviction)
        vol_surge = df["Vol_Ratio"] > 2.0

        # Condition 3: ATR filter — not in dead zone
        sufficient_atr = df["ATR_pct"] > 0.3  # min 0.3% ATR

        entries = breakout & vol_surge & sufficient_atr

        exits = df["Close"] < df["EMA_20"]
        exits = exits & ~exits.shift(1).fillna(False)
        return entries.shift(1).fillna(False), exits.shift(1).fillna(False)

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 2: return None
        prev = df.iloc[-2]
        curr = df.iloc[-1]
        
        breakout = prev["Close"] > prev["High_20"]
        vol_surge = prev["Vol_Ratio"] > 2.0
        sufficient_atr = prev["ATR_pct"] > 0.3
        
        if breakout and vol_surge and sufficient_atr:
            entry = curr["Close"]
            atr = prev["ATR_14"] if "ATR_14" in prev.index else entry * self.sl_pct
            sig = Signal(
                action="BUY",
                symbol=symbol,
                entry=entry,
                stop_loss=round(entry - 1.5 * atr, 2),
                target=round(entry + 2.5 * atr, 2),
                confidence=0.8,
                strategy_name=self.name,
                timeframe=self.timeframe,
                reason="Price breakout above 20-day high with significant volume surge"
            )
            return sig if sig.is_valid(1.5) else None
        return None

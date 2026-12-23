"""
ProfitMax Research — Hybrid Strategies (HY-10 through HY-13)
All strategies require MINIMUM 3 conditions to fire.
"""
import pandas as pd
from typing import Optional
from strategies.base import BaseStrategy, Signal
from strategies.registry import register_strategy

@register_strategy
class HY10_VWAP_RSI_Volume(BaseStrategy):
    """
    VWAP + RSI + Volume.
    Entry: Price crosses above VWMA + RSI > 50 + Volume > 1.5× average.
    Exit: Price drops below VWMA or RSI < 40.
    3 conditions: VWMA cross + RSI bullish + Volume confirmation.
    """
    name = "VWAP + RSI + Vol"

    def __init__(self):
        super().__init__(name=self.name, code="HY-10", category="hybrid", sl_pct=0.02, tp_pct=0.04)

    def generate_signals(self, df: pd.DataFrame) -> tuple:
        # Condition 1: Price crosses above VWMA
        above_vwma = (df["Close"] > df["VWMA_20"]) & (df["Close"].shift(1) <= df["VWMA_20"].shift(1))

        # Condition 2: RSI confirms bullish momentum
        rsi_bullish = df["RSI_14"] > 50

        # Condition 3: Volume confirmation (institutional participation)
        vol_confirm = df["Vol_Ratio"] > 1.5

        entries = above_vwma & rsi_bullish & vol_confirm

        below_vwma = df["Close"] < df["VWMA_20"]
        rsi_weak = df["RSI_14"] < 40
        exits = below_vwma | rsi_weak
        exits = exits & ~exits.shift(1).fillna(False)
        return entries.shift(1).fillna(False), exits.shift(1).fillna(False)

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 2: return None
        
        # ── TIME GATE: Only 9:15-14:30 (intraday)
        from datetime import time
        current_time = df.index[-1].time() if hasattr(df.index[-1], 'time') else time(10,0)
        if not (time(9,15) <= current_time <= time(14,30)): return None
        
        prev = df.iloc[-2]
        prev2 = df.iloc[-3] if len(df) > 2 else prev
        curr = df.iloc[-1]
        
        above_vwma = (prev["Close"] > prev["VWAP"]) and (prev2["Close"] <= prev2["VWAP"])
        rsi_bullish = prev["RSI_14"] > 50
        vol_confirm = prev["Vol_Ratio"] > 1.5
        
        if above_vwma and rsi_bullish and vol_confirm:
            entry = curr["Close"]
            atr = prev["ATR_14"] if "ATR_14" in prev.index else entry * self.sl_pct
            sig = Signal(
                action="BUY",
                symbol=symbol,
                entry=entry,
                stop_loss=round(entry - 1.5 * atr, 2),
                target=round(entry + 2.5 * atr, 2),
                confidence=0.75,
                strategy_name=self.name,
                timeframe=self.timeframe,
                reason="VWAP breakout confirmed by bullish RSI and volume expansion"
            )
            return sig if sig.is_valid(1.5) else None
        return None

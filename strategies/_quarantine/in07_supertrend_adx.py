"""
ProfitMax Research — Indicator Strategies (IN-06 through IN-09)
All strategies require MINIMUM 3 conditions to fire.
"""
import pandas as pd
from typing import Optional
from strategies.base import BaseStrategy, Signal
from strategies.registry import register_strategy

@register_strategy
class IN07_Supertrend_ADX(BaseStrategy):
    """
    Supertrend + ADX Filter + Volume.
    Entry: Supertrend flips to buy + ADX > 25 (trending) + Volume > 1.2x avg.
    Exit: Supertrend flips to sell or ADX drops below 20.
    3 conditions: Supertrend flip + ADX strength + Volume confirmation.
    """
    name = "Supertrend + ADX"

    def __init__(self):
        super().__init__(name=self.name, code="IN-07", category="indicator", sl_pct=0.025, tp_pct=0.05)

    def generate_signals(self, df: pd.DataFrame) -> tuple:
        # Condition 1: Supertrend flips direction
        st_buy = (df["ST_Direction"] == 1) & (df["ST_Direction"].shift(1) == -1)

        # Condition 2: ADX confirms trend strength
        adx_strong = df["ADX"] > 25

        # Condition 3: Volume confirmation
        vol_confirmed = df["Vol_Ratio"] > 1.2

        entries = st_buy & adx_strong & vol_confirmed

        st_sell = (df["ST_Direction"] == -1) & (df["ST_Direction"].shift(1) == 1)
        adx_weak = df["ADX"] < 20
        exits = st_sell | adx_weak
        return entries.shift(1).fillna(False), exits.shift(1).fillna(False)

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 2: return None
        prev = df.iloc[-2]
        prev2 = df.iloc[-3] if len(df) > 2 else prev
        curr = df.iloc[-1]
        
        st_buy = (prev["ST_Direction"] == 1) and (prev2["ST_Direction"] == -1)
        adx_strong = prev["ADX"] > 25
        vol_confirmed = prev["Vol_Ratio"] > 1.2
        
        if st_buy and adx_strong and vol_confirmed:
            entry = curr["Close"]
            atr = prev["ATR_14"] if "ATR_14" in prev.index else entry * self.sl_pct
            sl = prev["Supertrend"] - 0.2 * atr  # Below supertrend line
            tp = entry + 2.0 * (entry - sl)
            sig = Signal(
                action="BUY",
                symbol=symbol,
                entry=entry,
                stop_loss=round(sl, 2),
                target=round(tp, 2),
                confidence=0.8,
                strategy_name=self.name,
                timeframe=self.timeframe,
                reason="Supertrend bullish flip confirmed by ADX trend strength"
            )
            return sig if sig.is_valid(1.5) else None
        return None

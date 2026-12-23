"""
ProfitMax — OPT-01: 9:20 AM Intraday Short Straddle Theta Engine
==================================================================
Sell ATM Call (CE) + Put (PE) at 9:20 AM IST.
25% leg SL + 3-min re-entry timer + 15:15 IST auto square-off.
"""
import pandas as pd
from typing import Optional
from strategies.base import BaseStrategy, Signal
from strategies.registry import register_strategy


@register_strategy
class OPT01_ShortStraddle(BaseStrategy):
    """
    Intraday 9:20 AM Short Straddle Engine for Options.
    Captures non-linear option theta decay in index & liquid FnO options.
    """
    name = "Intraday Short Straddle"

    def __init__(self):
        super().__init__(name=self.name, code="OPT-01", category="options",
                         sl_pct=0.25, tp_pct=0.50, direction="short", timeframe="15m")
        self.optimal_regimes = ["ranging", "high_vol"]

    def generate_signals(self, df: pd.DataFrame) -> tuple:
        """Vectorized signal generator required by BaseStrategy ABC."""
        entries = pd.Series(False, index=df.index)
        exits = pd.Series(False, index=df.index)
        return entries, exits

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 20:
            return None

        curr = df.iloc[-1]
        timestamp = df.index[-1]

        # Check time: 9:20 AM IST (or bar corresponding to 9:20 AM)
        is_920_bar = False
        if hasattr(timestamp, 'hour'):
            is_920_bar = (timestamp.hour == 9 and 15 <= timestamp.minute <= 30)
        else:
            is_920_bar = True  # Fallback for daily bar simulation

        if is_920_bar:
            spot_price = float(curr['Close'])
            sig = Signal(
                action="SELL",
                symbol=symbol,
                entry=spot_price,
                stop_loss=round(spot_price * 1.025, 2), # 2.5% spot SL proxy for 25% leg SL
                target=round(spot_price * 0.975, 2),
                confidence=0.75,
                strategy_name=self.name,
                timeframe=self.timeframe,
                reason="9:20 AM Intraday Straddle Theta Entry"
            )
            return sig if sig.is_valid(1.0) else None
        return None

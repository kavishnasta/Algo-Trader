"""
ProfitMax — Options Income Strategy: Iron Condor
Systematic theta collection. Sells OTM strangles on Nifty when VIX > 15.
"""
from typing import Optional
import pandas as pd
from loguru import logger
from strategies.base import BaseStrategy, Signal

class IronCondor(BaseStrategy):
    name = "OPT01_Iron_Condor"

    def __init__(self):
        super().__init__(
            name="Iron Condor",
            code="OPT01",
            category="options",
            sl_pct=0.05,  # Premium stop loss
            direction="neutral",
            timeframe="1d"
        )
        self.optimal_regimes = ["ranging", "high_vol"]

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        # Options data requires separate data feed from NSE/OpenAlgo
        # This is a placeholder for the live integration logic
        if symbol != "^NSEI":  # Only trade on Nifty index
            return None
            
        return None  # To be implemented when Options API is integrated

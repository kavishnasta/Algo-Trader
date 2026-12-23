"""
ProfitMax v4 — Strategy: Weekly Iron Condor
Options income strategy for Bucket A (₹55,000).
"""
import pandas as pd
import numpy as np
from math import sqrt
from datetime import datetime, timedelta
from typing import Optional, Tuple, Dict
from strategies.base import BaseStrategy, Signal
from strategies.registry import register_strategy
from loguru import logger


@register_strategy
class WeeklyIronCondorStrategy(BaseStrategy):
    name = "WeeklyIronCondor"

    def __init__(self):
        super().__init__(
            name="WeeklyIronCondor",
            code="OPT-04",
            category="options",
            direction="neutral",
            timeframe="1W",
            sl_pct=1.0,  # 100% of credit
            tp_pct=0.5,  # 50% of credit
        )
        self.strategy_type = "options_income"
        self.optimal_regimes = ["ranging", "trending_up"]
        self.max_simultaneous = 1
        self.capital_allocated = 55000

    def check_pre_conditions(self, vix: float, nifty_df: pd.DataFrame, pcr: float) -> Tuple[bool, str]:
        # Check 1: VIX Range
        if vix < 12:
            return False, "VIX < 12 (premiums too cheap)"
        if vix > 22:
            return False, "VIX > 22 (too volatile)"

        # Check 2: Trend / ADX
        if 'ADX_14' in nifty_df.columns:
            if nifty_df['ADX_14'].iloc[-1] >= 28:
                return False, "ADX >= 28 (strong trend)"
                
        # 5-day Nifty return
        ret_5d = (nifty_df['Close'].iloc[-1] / nifty_df['Close'].iloc[-6]) - 1
        if not (-0.018 <= ret_5d <= 0.018):
            return False, f"5d return {ret_5d*100:.2f}% outside limits"

        # Check 3: PCR sanity
        if not (0.70 <= pcr <= 1.45):
            return False, f"PCR {pcr} extreme"

        # Check 4: Event calendar (stubbed for now)
        # Ideally load event_calendar.json here
        return True, "OK"

    def select_strikes(self, nifty_spot: float, vix: float) -> dict:
        weekly_1sd = nifty_spot * (vix / 100) * sqrt(7 / 365)
        
        ce_sell = round((nifty_spot + 1.3 * weekly_1sd) / 50) * 50
        pe_sell = round((nifty_spot - 1.3 * weekly_1sd) / 50) * 50

        ce_buy = ce_sell + 100
        pe_buy = pe_sell - 100

        if ce_sell - nifty_spot < 100:
            ce_sell += 50
            ce_buy  += 50
        if nifty_spot - pe_sell < 100:
            pe_sell -= 50
            pe_buy  -= 50

        return {
            "ce_sell": ce_sell, "ce_buy": ce_buy,
            "pe_sell": pe_sell, "pe_buy": pe_buy,
        }

    def generate_signals(self, df: pd.DataFrame) -> Tuple[pd.Series, pd.Series]:
        # Options backtesting is proxy-based per the P03 prompt.
        # Implemented in the backtester/simulator, not here.
        entries = pd.Series(False, index=df.index)
        exits = pd.Series(False, index=df.index)
        return entries, exits

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        # Called live on Monday 10:00 AM
        return None

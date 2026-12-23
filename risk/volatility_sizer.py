"""
ProfitMax — Institutional Volatility Position Sizer (ATR Volatility Parity)
===========================================================================
Sizes every trade such that the DOLLAR RISK is identical across all assets,
regardless of individual stock volatility. High-beta stocks (e.g., Adani) get
smaller share size, low-beta stocks (e.g., HUL) get larger share size.

Formula:
  Risk Capital = Total Equity * Risk_Per_Trade_Pct (e.g. 1% of ₹14L = ₹14,000)
  Stop Distance = max(Entry * min_sl_pct, 2.0 * ATR_14)
  Quantity = int(Risk Capital / Stop Distance)
  Position Value = Quantity * Entry Price (capped at max_position_pct, e.g. 15%)
"""

import math
from typing import Optional, Dict
import pandas as pd
from loguru import logger


class VolatilityPositionSizer:
    """
    Institutional Volatility Sizer implementing Risk-Parity per trade.
    Ensures no single stock's volatility disproportionately impacts the portfolio.
    """

    def __init__(
        self,
        risk_per_trade_pct: float = 0.01,
        max_position_pct: float = 0.15,
        default_atr_multiplier: float = 2.0,
        min_sl_pct: float = 0.02
    ):
        self.risk_per_trade_pct = risk_per_trade_pct
        self.max_position_pct = max_position_pct
        self.default_atr_multiplier = default_atr_multiplier
        self.min_sl_pct = min_sl_pct

    def calculate_position_size(
        self,
        symbol: str,
        entry_price: float,
        stop_loss_price: Optional[float] = None,
        atr_14: Optional[float] = None,
        total_equity: float = 1400000.0,
        strategy_budget: Optional[float] = None,
    ) -> Dict[str, float]:
        """
        Computes the exact share quantity, stop distance, and dollar risk for a signal.
        """
        if entry_price <= 0:
            return {"qty": 0, "stop_loss": 0, "dollar_risk": 0, "position_value": 0}

        # 1. Determine base risk capital (e.g., 1% of total equity or strategy budget)
        base_capital = min(total_equity, strategy_budget) if strategy_budget else total_equity
        target_risk_amount = base_capital * self.risk_per_trade_pct

        # 2. Determine Stop Loss distance
        if stop_loss_price and stop_loss_price > 0:
            stop_distance = abs(entry_price - stop_loss_price)
        elif atr_14 and atr_14 > 0:
            stop_distance = atr_14 * self.default_atr_multiplier
        else:
            stop_distance = entry_price * self.min_sl_pct

        # Ensure minimum stop distance to prevent division explosion
        min_distance = entry_price * self.min_sl_pct
        if stop_distance < min_distance:
            stop_distance = min_distance

        # 3. Calculate Quantity from Volatility Risk
        qty_raw = target_risk_amount / stop_distance
        qty = math.floor(qty_raw)

        # 4. Apply Portfolio Concentration Cap (e.g. no single trade > 15% capital)
        max_position_value = base_capital * self.max_position_pct
        max_qty_cap = math.floor(max_position_value / entry_price)

        final_qty = max(1, min(qty, max_qty_cap))
        final_position_value = final_qty * entry_price
        actual_dollar_risk = final_qty * stop_distance

        computed_sl = round(entry_price - stop_distance if stop_loss_price is None or stop_loss_price < entry_price else entry_price + stop_distance, 2)

        return {
            "symbol": symbol,
            "qty": final_qty,
            "entry_price": round(entry_price, 2),
            "stop_loss": computed_sl,
            "stop_distance": round(stop_distance, 2),
            "stop_distance_pct": round((stop_distance / entry_price) * 100, 2),
            "dollar_risk": round(actual_dollar_risk, 2),
            "position_value": round(final_position_value, 2),
            "position_pct": round((final_position_value / base_capital) * 100, 2),
        }


# Singleton instance
volatility_sizer = VolatilityPositionSizer()

"""
ProfitMax — Advanced Volatility & Correlation Position Sizer
Implements ATR-based volatility position sizing, Half-Kelly optimization,
and Sector Correlation Shielding to enforce portfolio risk caps.
"""
import numpy as np
import pandas as pd
from typing import Dict, Any, Tuple
from loguru import logger
from config.settings import settings


class AdvancedPositionSizer:
    """
    Sizes trade positions dynamically based on stock volatility (ATR),
    account risk percentage, regime multiplier, and sector exposure caps.
    """

    def __init__(self, risk_pct: float = 0.01):
        self.risk_pct = risk_pct

    def calculate_qty(
        self,
        capital: float,
        price: float,
        stop_loss: float,
        atr: float = 0.0,
        regime_multiplier: float = 1.0,
        sector: str = "",
        current_sector_exposure: float = 0.0,
        max_sector_cap: float = 0.30,
        ml_score: float = 0.60
    ) -> Tuple[int, Dict[str, Any]]:
        """
        Calculate target quantity with ATR volatility buffer & sector checks.

        Returns:
            Tuple of (quantity, metadata_dict)
        """
        if price <= 0:
            return 0, {"reason": "invalid_price"}

        # 1. Calculate risk per share
        risk_per_share = abs(price - stop_loss)
        if atr > 0:
            # Use max of explicit SL or 1.5x ATR to avoid undersized SL noise
            atr_sl_buffer = 1.5 * atr
            risk_per_share = max(risk_per_share, atr_sl_buffer)

        if risk_per_share <= 0:
            risk_per_share = price * 0.02  # Fallback to 2% risk per share

        # 2. Risk amount in INR (adjusted by regime multiplier and ML score)
        base_risk_amount = capital * self.risk_pct
        confidence_factor = min(1.3, max(0.7, (ml_score / 0.60)))
        effective_risk_amount = base_risk_amount * regime_multiplier * confidence_factor

        # 3. Calculate raw quantity
        raw_qty = int(effective_risk_amount / risk_per_share)

        # 4. Enforce Single Position Exposure Cap (e.g. max 15% of capital per trade)
        max_pos_value = capital * settings.MAX_POSITION_PCT
        max_qty_by_cap = int(max_pos_value / price)
        qty = min(raw_qty, max_qty_by_cap)

        # 5. Enforce Sector Correlation Shield
        remaining_sector_capacity = (capital * max_sector_cap) - current_sector_exposure
        if remaining_sector_capacity < (price * qty):
            max_sector_qty = max(0, int(remaining_sector_capacity / price))
            logger.warning(
                f"Sector Shield ({sector}): Exposure ₹{current_sector_exposure:,.0f} "
                f"near cap ₹{capital * max_sector_cap:,.0f}. Reducing qty {qty} -> {max_sector_qty}"
            )
            qty = max_sector_qty

        # Final sanity checks
        if qty * price < 500:  # Minimum trade value check
            return 0, {"reason": "trade_value_too_small", "calculated_qty": qty}

        details = {
            "entry_price": round(price, 2),
            "stop_loss": round(stop_loss, 2),
            "risk_per_share": round(risk_per_share, 2),
            "effective_risk_amount": round(effective_risk_amount, 2),
            "regime_multiplier": round(regime_multiplier, 2),
            "confidence_factor": round(confidence_factor, 2),
            "position_value": round(qty * price, 2),
            "position_pct": round((qty * price) / capital * 100, 2),
        }

        return qty, details


position_sizer = AdvancedPositionSizer()

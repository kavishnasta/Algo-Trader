"""
ProfitMax — Institutional Chandelier & ATR Trailing Stop Engine
===============================================================
Implements the Chandelier Exit (developed by Chuck LeBeau) + Multi-Stage Profit Taking.
Enables strategies to capture fat-tail multi-day runners (20-30%+ moves) while
locking in profits on partial position at initial target.

Rules:
  Long Chandelier Stop  = Highest High since Entry - (Multiplier * ATR_14)
  Short Chandelier Stop = Lowest Low since Entry + (Multiplier * ATR_14)
  Ratchet Rule: Stop Loss only ever moves in the profitable direction (never widens).
"""

from dataclasses import dataclass
from typing import Optional, Dict, Tuple
from loguru import logger


@dataclass
class TrailingPositionState:
    symbol: str
    direction: str          # 'long' or 'short'
    entry_price: float
    entry_date: str
    initial_sl: float
    initial_tp: float
    current_trailing_stop: float
    highest_price_seen: float
    lowest_price_seen: float
    partial_tp_taken: bool = False
    atr_multiplier: float = 2.5


class ChandelierTrailingEngine:
    """
    Manages dynamic Chandelier ATR trailing stops for all open positions.
    """

    def __init__(self, atr_multiplier: float = 2.5, partial_tp_pct: float = 0.50):
        self.atr_multiplier = atr_multiplier
        self.partial_tp_pct = partial_tp_pct
        self._positions: Dict[str, TrailingPositionState] = {}

    def register_position(
        self,
        symbol: str,
        direction: str,
        entry_price: float,
        entry_date: str,
        initial_sl: float,
        initial_tp: float,
        atr_14: float,
        multiplier: Optional[float] = None
    ) -> TrailingPositionState:
        """Initializes a new position in the trailing tracker."""
        mult = multiplier or self.atr_multiplier
        if direction.lower() == "long":
            trail_stop = max(initial_sl, entry_price - mult * atr_14)
        else:
            trail_stop = min(initial_sl, entry_price + mult * atr_14)

        state = TrailingPositionState(
            symbol=symbol,
            direction=direction.lower(),
            entry_price=entry_price,
            entry_date=entry_date,
            initial_sl=initial_sl,
            initial_tp=initial_tp,
            current_trailing_stop=round(trail_stop, 2),
            highest_price_seen=entry_price,
            lowest_price_seen=entry_price,
            atr_multiplier=mult
        )
        self._positions[symbol] = state
        return state

    def update_bar(
        self,
        symbol: str,
        high: float,
        low: float,
        close: float,
        atr_14: float
    ) -> Dict[str, any]:
        """
        Updates the position with the latest price bar and returns exit signals if hit.
        """
        if symbol not in self._positions:
            return {"action": "HOLD", "current_stop": 0.0}

        pos = self._positions[symbol]
        action = "HOLD"
        reason = ""

        if pos.direction == "long":
            # Update Highest High seen
            pos.highest_price_seen = max(pos.highest_price_seen, high)

            # Check if Initial Target Hit for Partial Profit
            if not pos.partial_tp_taken and high >= pos.initial_tp:
                pos.partial_tp_taken = True
                # Move trailing stop to Breakeven + small buffer
                pos.current_trailing_stop = max(pos.current_trailing_stop, pos.entry_price * 1.005)
                action = "PARTIAL_TP"
                reason = f"Initial TP Hit ({pos.initial_tp:.2f}) -> Scaled 50% Profit, Stop Moved to Breakeven"

            # Compute new Chandelier Stop
            new_chandelier_stop = pos.highest_price_seen - (pos.atr_multiplier * atr_14)
            # Ratchet rule: Stop can only move UP
            if new_chandelier_stop > pos.current_trailing_stop:
                pos.current_trailing_stop = round(new_chandelier_stop, 2)

            # Check if Stop Hit on current bar
            if low <= pos.current_trailing_stop:
                action = "EXIT_STOP"
                reason = f"Chandelier Trailing Stop Triggered at {pos.current_trailing_stop:.2f}"

        else:  # SHORT
            pos.lowest_price_seen = min(pos.lowest_price_seen, low)

            if not pos.partial_tp_taken and low <= pos.initial_tp:
                pos.partial_tp_taken = True
                pos.current_trailing_stop = min(pos.current_trailing_stop, pos.entry_price * 0.995)
                action = "PARTIAL_TP"
                reason = f"Initial Short TP Hit ({pos.initial_tp:.2f}) -> Scaled 50% Profit, Stop to Breakeven"

            new_chandelier_stop = pos.lowest_price_seen + (pos.atr_multiplier * atr_14)
            # Ratchet rule: Stop can only move DOWN for shorts
            if new_chandelier_stop < pos.current_trailing_stop:
                pos.current_trailing_stop = round(new_chandelier_stop, 2)

            if high >= pos.current_trailing_stop:
                action = "EXIT_STOP"
                reason = f"Chandelier Short Stop Triggered at {pos.current_trailing_stop:.2f}"

        return {
            "symbol": symbol,
            "action": action,
            "reason": reason,
            "current_stop": pos.current_trailing_stop,
            "highest_seen": pos.highest_price_seen,
            "lowest_seen": pos.lowest_price_seen,
            "partial_tp_taken": pos.partial_tp_taken,
        }

    def close_position(self, symbol: str):
        """Removes a position from tracking once closed."""
        self._positions.pop(symbol, None)


# Singleton instance
trailing_engine = ChandelierTrailingEngine()

"""
ProfitMax v6 — Circuit Breaker
================================
Halts trading if daily or weekly loss limits are breached.
Now with:
  - Real P&L tracking (both gains and losses)
  - JSON persistence across server restarts
  - Warning threshold alerts at 75% of limit
  - Daily/weekly net P&L reporting for dashboard
"""
import json
import os
from datetime import datetime, date
from typing import Tuple
from loguru import logger


STATE_FILE = os.path.join(os.path.dirname(__file__), "..", "data", "circuit_breaker_state.json")


class CircuitBreaker:
    DAILY_LIMIT = 0.020   # 2% of capital
    WEEKLY_LIMIT = 0.045  # 4.5% of capital

    def __init__(self):
        self.daily_loss = 0.0
        self.weekly_loss = 0.0
        self.daily_pnl = 0.0       # Net P&L (gains - losses) for the day
        self.weekly_pnl = 0.0      # Net P&L for the week
        self.daily_trades = 0
        self.daily_wins = 0
        self._today = str(date.today())
        self._week_start = self._get_week_start()
        self._load_state()

    def _get_week_start(self) -> str:
        """Returns Monday of the current week as string."""
        today = date.today()
        monday = today.toordinal() - today.weekday()
        return str(date.fromordinal(monday))

    def _load_state(self):
        """Load persisted state from disk. Auto-resets if date has changed."""
        try:
            if os.path.exists(STATE_FILE):
                with open(STATE_FILE, "r") as f:
                    state = json.load(f)

                saved_date = state.get("date", "")
                saved_week = state.get("week_start", "")

                # Reset daily if it's a new day
                if saved_date == self._today:
                    self.daily_loss = state.get("daily_loss", 0.0)
                    self.daily_pnl = state.get("daily_pnl", 0.0)
                    self.daily_trades = state.get("daily_trades", 0)
                    self.daily_wins = state.get("daily_wins", 0)
                else:
                    logger.info("Circuit breaker: new day detected, daily counters reset")

                # Reset weekly if it's a new week
                if saved_week == self._week_start:
                    self.weekly_loss = state.get("weekly_loss", 0.0)
                    self.weekly_pnl = state.get("weekly_pnl", 0.0)
                else:
                    logger.info("Circuit breaker: new week detected, weekly counters reset")

        except Exception as e:
            logger.warning(f"Circuit breaker state load failed (starting fresh): {e}")

    def _save_state(self):
        """Persist state to disk so server restarts don't reset mid-day."""
        try:
            os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
            state = {
                "date": self._today,
                "week_start": self._week_start,
                "daily_loss": self.daily_loss,
                "weekly_loss": self.weekly_loss,
                "daily_pnl": self.daily_pnl,
                "weekly_pnl": self.weekly_pnl,
                "daily_trades": self.daily_trades,
                "daily_wins": self.daily_wins,
                "updated_at": datetime.now().isoformat(),
            }
            with open(STATE_FILE, "w") as f:
                json.dump(state, f, indent=2)
        except Exception as e:
            logger.warning(f"Circuit breaker state save failed: {e}")

    def record_trade_pnl(self, pnl: float):
        """
        Record the P&L of a CLOSED trade. Call this every time a position exits.
        Args:
            pnl: Net P&L in INR. Positive = profit, negative = loss.
        """
        self.daily_pnl += pnl
        self.weekly_pnl += pnl
        self.daily_trades += 1

        if pnl >= 0:
            self.daily_wins += 1
        else:
            # Only accumulate losses for limit checking
            self.daily_loss += abs(pnl)
            self.weekly_loss += abs(pnl)

        logger.info(
            f"Circuit breaker: trade P&L ₹{pnl:+,.0f} | "
            f"Day net: ₹{self.daily_pnl:+,.0f} | "
            f"Day loss accumulator: ₹{self.daily_loss:,.0f} | "
            f"Trades: {self.daily_trades} (W:{self.daily_wins})"
        )
        self._save_state()

    def add_loss(self, amount: float):
        """Legacy method — records a loss amount. Use record_trade_pnl() instead."""
        if amount > 0:
            self.daily_loss += abs(amount)
            self.weekly_loss += abs(amount)
            self.daily_pnl -= abs(amount)
            self.weekly_pnl -= abs(amount)
            self._save_state()

    def can_trade(self, capital: float) -> Tuple[bool, str]:
        """Check if trading is allowed based on accumulated losses."""
        daily_limit_inr = capital * self.DAILY_LIMIT
        weekly_limit_inr = capital * self.WEEKLY_LIMIT

        if self.daily_loss >= daily_limit_inr:
            return False, (
                f"DAILY CIRCUIT BREAKER TRIGGERED: "
                f"₹{self.daily_loss:,.0f} losses >= ₹{daily_limit_inr:,.0f} limit "
                f"(-{self.DAILY_LIMIT*100:.1f}% of ₹{capital:,.0f}). "
                f"Trading halted until tomorrow."
            )
        if self.weekly_loss >= weekly_limit_inr:
            return False, (
                f"WEEKLY CIRCUIT BREAKER TRIGGERED: "
                f"₹{self.weekly_loss:,.0f} losses >= ₹{weekly_limit_inr:,.0f} limit "
                f"(-{self.WEEKLY_LIMIT*100:.1f}% of ₹{capital:,.0f}). "
                f"Trading halted until next week."
            )
        return True, "OK"

    def check_warning(self, capital: float) -> Tuple[bool, str]:
        """Returns True + message if losses are approaching limits (75% threshold)."""
        daily_limit = capital * self.DAILY_LIMIT
        weekly_limit = capital * self.WEEKLY_LIMIT

        if self.daily_loss >= daily_limit * 0.75:
            return True, (
                f"⚠️ Daily loss at {self.daily_loss/daily_limit*100:.0f}% of limit "
                f"(₹{self.daily_loss:,.0f} / ₹{daily_limit:,.0f})"
            )
        if self.weekly_loss >= weekly_limit * 0.75:
            return True, (
                f"⚠️ Weekly loss at {self.weekly_loss/weekly_limit*100:.0f}% of limit "
                f"(₹{self.weekly_loss:,.0f} / ₹{weekly_limit:,.0f})"
            )
        return False, ""

    def get_status(self, capital: float) -> dict:
        """Returns full status dict for dashboard display."""
        daily_limit = capital * self.DAILY_LIMIT
        weekly_limit = capital * self.WEEKLY_LIMIT
        can, reason = self.can_trade(capital)
        warning, warning_msg = self.check_warning(capital)

        return {
            "can_trade": can,
            "reason": reason,
            "warning": warning,
            "warning_message": warning_msg,
            "daily_loss": round(self.daily_loss, 2),
            "daily_limit": round(daily_limit, 2),
            "daily_loss_pct": round(self.daily_loss / daily_limit * 100, 1) if daily_limit > 0 else 0,
            "weekly_loss": round(self.weekly_loss, 2),
            "weekly_limit": round(weekly_limit, 2),
            "weekly_loss_pct": round(self.weekly_loss / weekly_limit * 100, 1) if weekly_limit > 0 else 0,
            "daily_pnl": round(self.daily_pnl, 2),
            "weekly_pnl": round(self.weekly_pnl, 2),
            "daily_trades": self.daily_trades,
            "daily_wins": self.daily_wins,
            "daily_win_rate": round(self.daily_wins / self.daily_trades * 100, 1) if self.daily_trades > 0 else 0,
        }

    def reset_daily(self):
        """Reset daily counters. Called at end of trading day."""
        logger.info(
            f"Circuit breaker daily reset: "
            f"Net P&L ₹{self.daily_pnl:+,.0f} | "
            f"{self.daily_trades} trades | "
            f"{self.daily_wins} wins"
        )
        self.daily_loss = 0.0
        self.daily_pnl = 0.0
        self.daily_trades = 0
        self.daily_wins = 0
        self._today = str(date.today())
        self._save_state()

    def reset_weekly(self):
        """Reset weekly counters. Called on Monday morning."""
        logger.info(f"Circuit breaker weekly reset: Net P&L ₹{self.weekly_pnl:+,.0f}")
        self.weekly_loss = 0.0
        self.weekly_pnl = 0.0
        self._week_start = self._get_week_start()
        self._save_state()

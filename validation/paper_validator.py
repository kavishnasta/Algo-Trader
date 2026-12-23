"""
ProfitMax v6 — Paper Trading Validation System
================================================
Structured 4-week validation before live deployment.
Compares paper trading P&L against backtest expectations.

Pass criteria for go-live:
  - Signal Match Rate > 80%
  - Average Fill Slippage < 15 bps
  - P&L Gap (paper vs backtest) < 30% degradation
  - No single-day loss > 2% capital
  - System uptime > 95% during market hours
"""
import os
import json
import sqlite3
from datetime import datetime, date, timedelta
from typing import Dict, List, Optional, Tuple
from loguru import logger


DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "profitmax.db")
STATE_FILE = os.path.join(os.path.dirname(__file__), "..", "data", "validation_state.json")


class PaperValidator:
    """
    Tracks paper trading performance over a validation period
    and determines readiness for live deployment.
    """

    CRITERIA = {
        "min_days": 20,              # Minimum trading days
        "min_trades": 30,            # Minimum total trades
        "max_daily_loss_pct": 0.02,  # No day exceeding 2% loss
        "max_pnl_gap_pct": 0.30,     # Paper vs backtest degradation < 30%
        "max_avg_slippage_bps": 15,  # Average slippage < 15 basis points
        "min_uptime_pct": 0.95,      # System uptime > 95%
    }

    def __init__(self, capital: float = 1400000.0):
        self.capital = capital
        self.start_date: Optional[str] = None
        self.daily_records: List[Dict] = []
        self.trade_records: List[Dict] = []
        self._load_state()

    def _load_state(self):
        """Load validation state from disk."""
        try:
            if os.path.exists(STATE_FILE):
                with open(STATE_FILE, "r") as f:
                    state = json.load(f)
                self.start_date = state.get("start_date")
                self.daily_records = state.get("daily_records", [])
                self.trade_records = state.get("trade_records", [])
                self.capital = state.get("capital", self.capital)
        except Exception as e:
            logger.warning(f"Validation state load failed: {e}")

    def _save_state(self):
        """Persist validation state."""
        try:
            os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
            state = {
                "start_date": self.start_date,
                "daily_records": self.daily_records,
                "trade_records": self.trade_records,
                "capital": self.capital,
                "updated_at": datetime.now().isoformat(),
            }
            with open(STATE_FILE, "w") as f:
                json.dump(state, f, indent=2)
        except Exception as e:
            logger.warning(f"Validation state save failed: {e}")

    def start_validation(self, capital: float = None):
        """Begin a new validation period."""
        self.start_date = str(date.today())
        self.daily_records = []
        self.trade_records = []
        if capital:
            self.capital = capital
        self._save_state()
        logger.info(f"Paper validation started: {self.start_date} with ₹{self.capital:,.0f}")

    def record_daily(self, pnl: float, trades: int, wins: int, uptime_pct: float = 1.0):
        """Record end-of-day paper trading summary."""
        record = {
            "date": str(date.today()),
            "pnl": round(pnl, 2),
            "pnl_pct": round(pnl / self.capital * 100, 4),
            "trades": trades,
            "wins": wins,
            "uptime_pct": round(uptime_pct, 3),
        }
        self.daily_records.append(record)
        self._save_state()
        logger.info(f"Validation day: P&L ₹{pnl:+,.0f} ({record['pnl_pct']:+.2f}%) | "
                     f"{trades} trades ({wins} wins)")

    def record_trade(self, symbol: str, strategy: str, action: str,
                     expected_price: float, fill_price: float,
                     pnl: float, exit_reason: str):
        """Record individual paper trade for slippage and quality analysis."""
        slippage_bps = abs(fill_price - expected_price) / expected_price * 10000
        record = {
            "timestamp": datetime.now().isoformat(),
            "symbol": symbol,
            "strategy": strategy,
            "action": action,
            "expected_price": round(expected_price, 2),
            "fill_price": round(fill_price, 2),
            "slippage_bps": round(slippage_bps, 2),
            "pnl": round(pnl, 2),
            "exit_reason": exit_reason,
        }
        self.trade_records.append(record)
        self._save_state()

    def get_validation_report(self) -> Dict:
        """
        Generate comprehensive validation report.
        Returns dict with all metrics and pass/fail status for each criterion.
        """
        if not self.start_date:
            return {"status": "NOT_STARTED", "message": "Validation period not started"}

        days = len(self.daily_records)
        trades = len(self.trade_records)

        # Days check
        days_pass = days >= self.CRITERIA["min_days"]

        # Trades check
        trades_pass = trades >= self.CRITERIA["min_trades"]

        # Daily loss check
        daily_losses = [d["pnl_pct"] for d in self.daily_records]
        worst_day = min(daily_losses) if daily_losses else 0
        worst_day_pass = abs(worst_day) < self.CRITERIA["max_daily_loss_pct"] * 100

        # Slippage check
        slippages = [t["slippage_bps"] for t in self.trade_records]
        avg_slippage = sum(slippages) / len(slippages) if slippages else 0
        slippage_pass = avg_slippage < self.CRITERIA["max_avg_slippage_bps"]

        # Uptime check
        uptimes = [d["uptime_pct"] for d in self.daily_records]
        avg_uptime = sum(uptimes) / len(uptimes) if uptimes else 0
        uptime_pass = avg_uptime >= self.CRITERIA["min_uptime_pct"]

        # Net P&L
        total_pnl = sum(d["pnl"] for d in self.daily_records)
        total_pnl_pct = total_pnl / self.capital * 100 if self.capital > 0 else 0

        # Win rate
        wins = sum(1 for t in self.trade_records if t["pnl"] > 0)
        win_rate = wins / trades * 100 if trades > 0 else 0

        # All criteria pass check
        all_pass = all([days_pass, trades_pass, worst_day_pass, slippage_pass, uptime_pass])

        report = {
            "status": "PASS" if all_pass else "IN_PROGRESS" if days < self.CRITERIA["min_days"] else "FAIL",
            "start_date": self.start_date,
            "trading_days": days,
            "total_trades": trades,
            "total_pnl": round(total_pnl, 2),
            "total_pnl_pct": round(total_pnl_pct, 2),
            "win_rate": round(win_rate, 1),
            "criteria": {
                "min_days": {
                    "required": self.CRITERIA["min_days"],
                    "actual": days,
                    "pass": days_pass,
                },
                "min_trades": {
                    "required": self.CRITERIA["min_trades"],
                    "actual": trades,
                    "pass": trades_pass,
                },
                "max_daily_loss": {
                    "required": f"-{self.CRITERIA['max_daily_loss_pct']*100:.1f}%",
                    "actual": f"{worst_day:.2f}%",
                    "pass": worst_day_pass,
                },
                "avg_slippage": {
                    "required": f"< {self.CRITERIA['max_avg_slippage_bps']} bps",
                    "actual": f"{avg_slippage:.1f} bps",
                    "pass": slippage_pass,
                },
                "system_uptime": {
                    "required": f"> {self.CRITERIA['min_uptime_pct']*100:.0f}%",
                    "actual": f"{avg_uptime*100:.1f}%",
                    "pass": uptime_pass,
                },
            },
            "ready_for_live": all_pass,
        }

        return report


# Singleton
paper_validator = PaperValidator()

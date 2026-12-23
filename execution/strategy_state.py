"""
ProfitMax — Strategy State Manager
Persists strategy ON/OFF status, per-strategy budgets, and max positions.
Stored as JSON for simplicity; dashboard reads/writes via API.
"""
import json
import os
from pathlib import Path
from typing import Dict, Optional
from loguru import logger

STATE_FILE = Path(__file__).parent.parent / "config" / "strategy_state.json"

DEFAULT_BUDGET = 100000  # ₹1L default per strategy
DEFAULT_MAX_POS = 3


class StrategyStateManager:
    """Manages per-strategy configuration: enabled/disabled, budget, max positions."""

    def __init__(self, state_file: Path = STATE_FILE):
        self.state_file = state_file
        self._state: Dict[str, dict] = {}
        self._load()

    def _load(self):
        """Load state from JSON file, or create empty state."""
        if self.state_file.exists():
            try:
                with open(self.state_file, "r") as f:
                    self._state = json.load(f)
                logger.info(f"Loaded strategy state: {len(self._state)} strategies")
            except Exception as e:
                logger.warning(f"Failed to load strategy state: {e}")
                self._state = {}
        else:
            self._state = {}

    def _save(self):
        """Persist state to JSON."""
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        with open(self.state_file, "w") as f:
            json.dump(self._state, f, indent=2)

    def _ensure_entry(self, code: str):
        """Create default entry if strategy code doesn't exist."""
        if code not in self._state:
            self._state[code] = {
                "enabled": False,
                "budget": DEFAULT_BUDGET,
                "max_positions": DEFAULT_MAX_POS,
                "sl_override": None,  # None = use strategy default
                "tp_override": None,
            }

    def get_state(self, code: str) -> dict:
        """Get full state for a strategy."""
        self._ensure_entry(code)
        return self._state[code].copy()

    def get_all(self) -> Dict[str, dict]:
        """Get all strategy states."""
        return {k: v.copy() for k, v in self._state.items() if k != "_system"}

    def is_enabled(self, code: str) -> bool:
        """Check if a strategy is enabled for live trading."""
        self._ensure_entry(code)
        return self._state[code].get("enabled", False)

    def toggle(self, code: str, enabled: Optional[bool] = None) -> bool:
        """Toggle a strategy ON/OFF. Returns new state."""
        self._ensure_entry(code)
        if enabled is None:
            self._state[code]["enabled"] = not self._state[code]["enabled"]
        else:
            self._state[code]["enabled"] = enabled
        self._save()
        new_state = self._state[code]["enabled"]
        logger.info(f"Strategy {code}: {'ENABLED' if new_state else 'DISABLED'}")
        return new_state

    def set_budget(self, code: str, budget: float) -> float:
        """Set per-strategy budget. Returns new budget."""
        self._ensure_entry(code)
        budget = max(0, min(budget, 5000000))  # Cap at ₹50L
        self._state[code]["budget"] = budget
        self._save()
        logger.info(f"Strategy {code}: budget set to ₹{budget:,.0f}")
        return budget

    def set_max_positions(self, code: str, max_pos: int) -> int:
        """Set max concurrent positions per strategy."""
        self._ensure_entry(code)
        max_pos = max(0, min(max_pos, 20))
        self._state[code]["max_positions"] = max_pos
        self._save()
        return max_pos

    def set_sl_tp_override(self, code: str, sl_pct: Optional[float] = None, tp_pct: Optional[float] = None):
        """Override strategy SL/TP from dashboard."""
        self._ensure_entry(code)
        if sl_pct is not None:
            self._state[code]["sl_override"] = max(0.005, min(sl_pct, 0.20))
        if tp_pct is not None:
            self._state[code]["tp_override"] = max(0.005, min(tp_pct, 0.50))
        self._save()

    def bulk_enable_verdict(self, verdict: str, strategies: list):
        """Enable/disable all strategies matching a verdict (KEEP/KILL)."""
        enabled = verdict.upper() == "KEEP"
        count = 0
        for strat in strategies:
            self._ensure_entry(strat.code)
            self._state[strat.code]["enabled"] = enabled
            count += 1
        self._save()
        logger.info(f"Bulk {'enabled' if enabled else 'disabled'} {count} strategies")
        return count

    def initialize_from_report(self, report_path: str):
        """Initialize state from backtest report — enable KEEP, disable KILL."""
        try:
            with open(report_path, "r") as f:
                report = json.load(f)
            for strat in report.get("strategies", []):
                code = strat["code"]
                self._ensure_entry(code)
                self._state[code]["enabled"] = strat["verdict"] == "KEEP"
                # Set budget based on P&L rank
                if strat["verdict"] == "KEEP":
                    pnl = strat.get("metrics", {}).get("total_pnl", 0)
                    # Higher P&L strategies get more budget (₹1L-3L range)
                    self._state[code]["budget"] = min(300000, max(100000, int(100000 + pnl * 0.3)))
            self._save()
            logger.info(f"Initialized strategy state from report: {len(report['strategies'])} strategies")
        except Exception as e:
            logger.error(f"Failed to initialize from report: {e}")

    def get_total_allocated(self) -> float:
        """Get total capital allocated across all enabled strategies."""
        return sum(
            s["budget"] for k, s in self._state.items() if k != "_system" and s.get("enabled", False)
        )

    def get_enabled_count(self) -> int:
        """Count of enabled strategies."""
        return sum(1 for k, s in self._state.items() if k != "_system" and s.get("enabled", False))

    def is_trading_active(self) -> bool:
        """Check if live engine trading loop is running."""
        return self._state.get("_system", {}).get("is_trading", False)

    def set_trading_active(self, active: bool):
        """Set live trading engine running status."""
        if "_system" not in self._state:
            self._state["_system"] = {}
        self._state["_system"]["is_trading"] = active
        self._save()
        logger.info(f"System trading loop active status set to: {active}")


# Singleton instance
strategy_state = StrategyStateManager()

"""
ProfitMax v6 — Graduated Capital Scaling Protocol
===================================================
Automatically manages capital deployment based on live performance.

Scaling stages:
  Stage 1 (Week 1-4):   Paper trading validation
  Stage 2 (Week 5-8):   ₹2L real capital (proven strategies only)
  Stage 3 (Week 9-12):  ₹5L real capital (if Stage 2 profitable)
  Stage 4 (Month 4+):   ₹10L real capital (full strategy suite)
  Stage 5 (Month 6+):   ₹14L+ real capital (add options)

Auto-scaling rules:
  Scale UP:   Rolling 30-day Sharpe > 0.8 AND max drawdown < 5%
  Scale DOWN: Rolling 30-day Sharpe < 0.3 OR drawdown > 8%
  HALT:       Single day loss > 3% OR weekly loss > 5%
"""
import os
import json
from datetime import datetime, date, timedelta
from typing import Dict, Optional, Tuple, List
from loguru import logger


STATE_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "capital_scaler_state.json")


STAGES = [
    {"stage": 1, "name": "Paper Validation",     "capital": 0,       "min_days": 0,   "description": "Paper trading only — no real money"},
    {"stage": 2, "name": "Seed Capital",          "capital": 200000,  "min_days": 20,  "description": "₹2L with top 2-3 KEEP strategies only"},
    {"stage": 3, "name": "Growth Capital",        "capital": 500000,  "min_days": 40,  "description": "₹5L with expanded strategy suite"},
    {"stage": 4, "name": "Full Equity Deployment", "capital": 1000000, "min_days": 60,  "description": "₹10L across all validated strategies"},
    {"stage": 5, "name": "Full Portfolio + Options", "capital": 1400000, "min_days": 120, "description": "₹14L+ including options selling"},
]


class CapitalScaler:
    """Manages graduated capital deployment with automatic scaling rules."""

    def __init__(self):
        self.current_stage: int = 1
        self.deployed_capital: float = 0.0
        self.daily_pnl_history: List[Dict] = []
        self.stage_start_date: Optional[str] = None
        self.total_live_pnl: float = 0.0
        self._load_state()

    def _load_state(self):
        """Load scaler state from disk."""
        try:
            if os.path.exists(STATE_FILE):
                with open(STATE_FILE, "r") as f:
                    state = json.load(f)
                self.current_stage = state.get("current_stage", 1)
                self.deployed_capital = state.get("deployed_capital", 0.0)
                self.daily_pnl_history = state.get("daily_pnl_history", [])
                self.stage_start_date = state.get("stage_start_date")
                self.total_live_pnl = state.get("total_live_pnl", 0.0)
        except Exception as e:
            logger.warning(f"Capital scaler state load failed: {e}")

    def _save_state(self):
        """Persist scaler state."""
        try:
            os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
            state = {
                "current_stage": self.current_stage,
                "deployed_capital": self.deployed_capital,
                "daily_pnl_history": self.daily_pnl_history[-365:],  # Keep 1 year
                "stage_start_date": self.stage_start_date,
                "total_live_pnl": self.total_live_pnl,
                "updated_at": datetime.now().isoformat(),
            }
            with open(STATE_FILE, "w") as f:
                json.dump(state, f, indent=2)
        except Exception as e:
            logger.warning(f"Capital scaler state save failed: {e}")

    def record_daily_pnl(self, pnl: float, trades: int = 0):
        """Record end-of-day P&L for scaling decisions."""
        self.daily_pnl_history.append({
            "date": str(date.today()),
            "pnl": round(pnl, 2),
            "pnl_pct": round(pnl / self.deployed_capital * 100, 4) if self.deployed_capital > 0 else 0,
            "trades": trades,
            "capital": self.deployed_capital,
            "stage": self.current_stage,
        })
        self.total_live_pnl += pnl
        self._save_state()

    def evaluate_scaling(self) -> Tuple[str, str]:
        """
        Evaluate whether to scale up, down, or halt based on recent performance.
        Returns (action, reason) tuple.
        Actions: 'HOLD', 'SCALE_UP', 'SCALE_DOWN', 'HALT'
        """
        if self.current_stage <= 1:
            return "HOLD", "Still in paper trading stage"

        recent_30 = self.daily_pnl_history[-30:]
        if len(recent_30) < 10:
            return "HOLD", f"Insufficient data ({len(recent_30)} days, need 10+)"

        # Calculate rolling metrics
        pnls = [d["pnl"] for d in recent_30]
        pnl_pcts = [d["pnl_pct"] for d in recent_30]

        import numpy as np
        avg_return = np.mean(pnl_pcts)
        std_return = np.std(pnl_pcts) if len(pnl_pcts) > 1 else 1
        sharpe_30d = (avg_return / std_return) * np.sqrt(252) if std_return > 0 else 0

        # Max drawdown in the period
        equity = np.cumsum([self.deployed_capital] + pnls)
        peak = np.maximum.accumulate(equity)
        dd = (equity - peak) / np.where(peak > 0, peak, 1)
        max_dd = abs(float(dd.min())) * 100

        # Single-day loss check
        worst_day_pct = min(pnl_pcts)
        worst_week_pct = sum(pnl_pcts[-5:]) if len(pnl_pcts) >= 5 else sum(pnl_pcts)

        # HALT conditions
        if worst_day_pct < -3.0:
            return "HALT", f"Emergency: Single day loss {worst_day_pct:.1f}% exceeded -3% limit"
        if worst_week_pct < -5.0:
            return "HALT", f"Emergency: Weekly loss {worst_week_pct:.1f}% exceeded -5% limit"

        # SCALE DOWN conditions
        if sharpe_30d < 0.3:
            return "SCALE_DOWN", f"30-day Sharpe {sharpe_30d:.2f} below 0.3 threshold"
        if max_dd > 8:
            return "SCALE_DOWN", f"30-day drawdown {max_dd:.1f}% exceeds 8% threshold"

        # SCALE UP conditions
        current_config = STAGES[min(self.current_stage - 1, len(STAGES) - 1)]
        days_at_stage = len([d for d in self.daily_pnl_history if d.get("stage") == self.current_stage])

        if (sharpe_30d > 0.8 and max_dd < 5
                and days_at_stage >= current_config["min_days"]
                and self.current_stage < len(STAGES)):
            next_stage = STAGES[self.current_stage]
            return "SCALE_UP", (
                f"30-day Sharpe {sharpe_30d:.2f} > 0.8, DD {max_dd:.1f}% < 5%, "
                f"{days_at_stage} days at Stage {self.current_stage}. "
                f"Ready for Stage {next_stage['stage']}: {next_stage['name']} (₹{next_stage['capital']/100000:.0f}L)"
            )

        return "HOLD", (
            f"Sharpe {sharpe_30d:.2f} | DD {max_dd:.1f}% | "
            f"Days at stage: {days_at_stage}/{current_config['min_days']}"
        )

    def apply_scaling(self, action: str) -> Dict:
        """Apply a scaling decision. Returns new configuration."""
        if action == "SCALE_UP" and self.current_stage < len(STAGES):
            self.current_stage += 1
            new_config = STAGES[self.current_stage - 1]
            self.deployed_capital = new_config["capital"]
            self.stage_start_date = str(date.today())
            self._save_state()
            logger.info(f"SCALED UP to Stage {self.current_stage}: {new_config['name']} "
                         f"(₹{self.deployed_capital:,.0f})")
            return {"stage": self.current_stage, "capital": self.deployed_capital, **new_config}

        elif action == "SCALE_DOWN" and self.current_stage > 2:
            self.current_stage -= 1
            new_config = STAGES[self.current_stage - 1]
            self.deployed_capital = new_config["capital"]
            self.stage_start_date = str(date.today())
            self._save_state()
            logger.warning(f"SCALED DOWN to Stage {self.current_stage}: {new_config['name']} "
                            f"(₹{self.deployed_capital:,.0f})")
            return {"stage": self.current_stage, "capital": self.deployed_capital, **new_config}

        elif action == "HALT":
            self.current_stage = 1  # Back to paper
            self.deployed_capital = 0
            self._save_state()
            logger.critical("TRADING HALTED — reverted to paper mode")
            return {"stage": 1, "capital": 0, "name": "HALTED — Paper Only"}

        return {"stage": self.current_stage, "capital": self.deployed_capital}

    def get_status(self) -> Dict:
        """Get current capital scaler status for dashboard."""
        current_config = STAGES[min(self.current_stage - 1, len(STAGES) - 1)]
        action, reason = self.evaluate_scaling()
        days_at_stage = len([d for d in self.daily_pnl_history if d.get("stage") == self.current_stage])

        return {
            "current_stage": self.current_stage,
            "stage_name": current_config["name"],
            "deployed_capital": self.deployed_capital,
            "description": current_config["description"],
            "days_at_stage": days_at_stage,
            "min_days_required": current_config["min_days"],
            "total_live_pnl": round(self.total_live_pnl, 2),
            "scaling_action": action,
            "scaling_reason": reason,
            "all_stages": STAGES,
        }


# Singleton
capital_scaler = CapitalScaler()

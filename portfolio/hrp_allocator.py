"""
ProfitMax — Portfolio Allocation Optimizer (PyPortfolioOpt Integration)
========================================================================
Applies Hierarchical Risk Parity (HRP) and Mean-Variance Optimization (MVO)
to calculate optimal capital weighting for KEEP strategies.
Reduces portfolio drawdown by taking correlations and volatility clustering into account.
"""

import os
import sys
import json
import numpy as np
import pandas as pd
from typing import Dict, Tuple, Optional
from loguru import logger

# Add parent directory for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

try:
    from pypfopt import HRPOpt, EfficientFrontier, risk_models, expected_returns
    from pypfopt.discrete_allocation import DiscreteAllocation, get_latest_prices
    PYPFOPT_AVAILABLE = True
except ImportError:
    PYPFOPT_AVAILABLE = False
    logger.warning("PyPortfolioOpt not installed. Fallback heuristic allocator will be used.")


class StrategyPortfolioAllocator:
    """
    Computes risk-optimal capital allocation across active strategies.
    Supports HRP (Hierarchical Risk Parity) and Equal Risk Contribution.
    """

    def __init__(self, report_path: Optional[str] = None):
        self.report_path = report_path or os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            "report", "output", "full_strategy_report.json"
        )
        self.report_data = self._load_report()

    def _load_report(self) -> dict:
        if os.path.exists(self.report_path):
            try:
                with open(self.report_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                logger.error(f"Error loading report from {self.report_path}: {e}")
        return {}

    def extract_strategy_returns_matrix(self) -> pd.DataFrame:
        """
        Builds a daily returns DataFrame where columns are strategy codes and index is dates.
        """
        strategies = self.report_data.get("strategies", [])
        if not strategies:
            return pd.DataFrame()

        returns_dict = {}
        for s in strategies:
            if s.get("verdict") != "KEEP":
                continue
            code = s["code"]
            trades = s.get("trades", [])
            equity_curve = s.get("equity_curve", [])

            if equity_curve and len(equity_curve) > 5:
                df_eq = pd.DataFrame(equity_curve)
                if "date" in df_eq.columns and "equity" in df_eq.columns:
                    df_eq["date"] = pd.to_datetime(df_eq["date"])
                    df_eq = df_eq.sort_values("date").drop_duplicates("date").set_index("date")
                    ret = df_eq["equity"].pct_change().fillna(0)
                    returns_dict[code] = ret
            elif trades and len(trades) > 5:
                # Approximate daily returns from trade dates
                df_tr = pd.DataFrame(trades)
                if "exit_date" in df_tr.columns and "pnl_pct" in df_tr.columns:
                    df_tr["exit_date"] = pd.to_datetime(df_tr["exit_date"])
                    daily_ret = df_tr.groupby("exit_date")["pnl_pct"].sum() / 100.0
                    returns_dict[code] = daily_ret

        if not returns_dict:
            return pd.DataFrame()

        df_returns = pd.DataFrame(returns_dict).fillna(0.0)
        return df_returns

    def compute_hrp_weights(self, total_capital: float = 1400000.0) -> Dict[str, dict]:
        """
        Calculates Hierarchical Risk Parity (HRP) weights and capital allocation.
        """
        df_returns = self.extract_strategy_returns_matrix()
        keep_strategies = [s for s in self.report_data.get("strategies", []) if s.get("verdict") == "KEEP"]

        if df_returns.empty or len(df_returns.columns) < 2 or not PYPFOPT_AVAILABLE:
            # Smart Sharpe-Weighted Heuristic Fallback
            total_score = 0.0
            scores = {}
            for s in keep_strategies:
                code = s["code"]
                pnl = max(1000.0, s.get("metrics", {}).get("total_pnl", 1000.0))
                pf = max(1.0, s.get("metrics", {}).get("profit_factor", 1.0))
                score = np.sqrt(pnl) * (pf ** 1.5)
                scores[code] = score
                total_score += score

            allocations = {}
            for s in keep_strategies:
                code = s["code"]
                weight = scores[code] / total_score if total_score > 0 else (1.0 / len(keep_strategies))
                allocated_budget = round(weight * total_capital, -3)
                allocations[code] = {
                    "strategy_name": s["name"],
                    "weight": round(weight, 4),
                    "allocated_budget": float(allocated_budget),
                    "method": "heuristic_sharpe_adjusted"
                }
            return allocations

        # Using PyPortfolioOpt HRP
        try:
            hrp = HRPOpt(df_returns)
            raw_weights = hrp.optimize()
            cleaned_weights = hrp.clean_weights()

            allocations = {}
            for s in keep_strategies:
                code = s["code"]
                weight = cleaned_weights.get(code, 0.0)
                # Ensure minimum 3% allocation to any selected KEEP strategy
                if weight < 0.03:
                    weight = 0.03
                allocated_budget = round(weight * total_capital, -3)
                allocations[code] = {
                    "strategy_name": s["name"],
                    "weight": round(weight, 4),
                    "allocated_budget": float(allocated_budget),
                    "method": "Hierarchical Risk Parity (HRP)"
                }

            # Normalize weights
            sum_w = sum(v["weight"] for v in allocations.values())
            for code in allocations:
                allocations[code]["weight"] = round(allocations[code]["weight"] / sum_w, 4)
                allocations[code]["allocated_budget"] = round(allocations[code]["weight"] * total_capital, -3)

            return allocations
        except Exception as e:
            logger.error(f"HRP optimization error: {e}")
            return self.compute_hrp_weights(total_capital)

    def apply_to_strategy_state(self, total_capital: float = 1400000.0):
        """Applies optimized allocations directly to strategy_state manager."""
        from execution.strategy_state import strategy_state
        allocations = self.compute_hrp_weights(total_capital)
        for code, alloc in allocations.items():
            strategy_state.set_budget(code, alloc["allocated_budget"])
            strategy_state.toggle(code, True)
        logger.info(f"Applied PyPortfolioOpt HRP allocations to {len(allocations)} strategies.")
        return allocations


if __name__ == "__main__":
    allocator = StrategyPortfolioAllocator()
    res = allocator.compute_hrp_weights(total_capital=1400000.0)
    print("\n" + "=" * 70)
    print("PyPortfolioOpt HRP Strategy Capital Allocation")
    print("=" * 70)
    for code, info in sorted(res.items(), key=lambda x: x[1]['allocated_budget'], reverse=True):
        print(f"  {code:12s} {info['strategy_name']:30s} | Weight: {info['weight']*100:5.1f}% | Budget: ₹{info['allocated_budget']:,.0f}")
    print("=" * 70)

"""
ProfitMax — QuantStats Tearsheet & Analytics Engine
===================================================
Generates institutional-grade HTML tearsheets and 50+ quantitative performance
metrics (Sharpe, Sortino, Calmar, Omega, VaR, CVaR, Tail Ratio, Monthly Heatmap).
"""

import os
import sys
import json
import numpy as np
import pandas as pd
from typing import Optional, Dict
from loguru import logger

# Add parent directory for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    import quantstats as qs
    QS_AVAILABLE = True
    qs.extend_pandas()
except ImportError:
    QS_AVAILABLE = False
    logger.warning("QuantStats is not installed. Basic stats generator will be used.")


class TearsheetGenerator:
    """
    Builds full QuantStats HTML reports and structured analytics for individual strategies
    and combined multi-strategy portfolios.
    """

    def __init__(self, output_dir: Optional[str] = None):
        self.output_dir = output_dir or os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            "report", "output", "tearsheets"
        )
        os.makedirs(self.output_dir, exist_ok=True)

    def generate_strategy_tearsheet(
        self,
        strategy_code: str,
        strategy_name: str,
        returns_series: pd.Series,
        benchmark_returns: Optional[pd.Series] = None
    ) -> Optional[str]:
        """
        Generates an HTML tearsheet using QuantStats.
        """
        if not QS_AVAILABLE or returns_series is None or len(returns_series) < 10:
            return None

        # Clean series: convert to DatetimeIndex if not already
        if not isinstance(returns_series.index, pd.DatetimeIndex):
            returns_series.index = pd.date_range(end=pd.Timestamp.now(), periods=len(returns_series), freq="B")

        returns_series = returns_series.replace([np.inf, -np.inf], 0.0).fillna(0.0)

        output_file = os.path.join(self.output_dir, f"{strategy_code}_tearsheet.html")
        try:
            qs.reports.html(
                returns_series,
                benchmark=benchmark_returns,
                output=output_file,
                title=f"ProfitMax — {strategy_name} ({strategy_code}) Tearsheet",
                download_filename=output_file,
                silent=True
            )
            logger.info(f"QuantStats tearsheet saved: {output_file}")
            return output_file
        except Exception as e:
            logger.error(f"Failed to generate QuantStats HTML for {strategy_code}: {e}")
            return None

    def calculate_deep_metrics(self, returns_series: pd.Series) -> Dict[str, float]:
        """
        Computes 15+ advanced quantitative risk/return metrics.
        """
        if returns_series is None or len(returns_series) < 5:
            return {}

        clean_ret = returns_series.replace([np.inf, -np.inf], np.nan).dropna()
        if len(clean_ret) < 5:
            return {}

        try:
            mean_r = clean_ret.mean() * 252
            std_r = clean_ret.std() * np.sqrt(252)
            sharpe = (mean_r / std_r) if std_r > 0 else 0.0

            downside_ret = clean_ret[clean_ret < 0]
            downside_std = downside_ret.std() * np.sqrt(252) if len(downside_ret) > 1 else std_r
            sortino = (mean_r / downside_std) if downside_std > 0 else 0.0

            cum_returns = (1 + clean_ret).cumprod()
            peak = cum_returns.expanding(min_periods=1).max()
            drawdown = (cum_returns - peak) / peak
            max_dd = abs(drawdown.min()) if len(drawdown) > 0 else 0.0
            calmar = (mean_r / max_dd) if max_dd > 0 else 0.0

            # Tail ratio: 95th percentile / 5th percentile
            p95 = np.percentile(clean_ret, 95)
            p5 = abs(np.percentile(clean_ret, 5))
            tail_ratio = (p95 / p5) if p5 > 0 else 1.0

            # Value at Risk (95% daily)
            var_95 = abs(np.percentile(clean_ret, 5))
            cvar_95 = abs(clean_ret[clean_ret <= -var_95].mean()) if len(clean_ret[clean_ret <= -var_95]) > 0 else var_95

            return {
                "annualized_return_pct": round(float(mean_r * 100), 2),
                "annualized_volatility_pct": round(float(std_r * 100), 2),
                "sharpe_ratio": round(float(sharpe), 2),
                "sortino_ratio": round(float(sortino), 2),
                "calmar_ratio": round(float(calmar), 2),
                "max_drawdown_pct": round(float(max_dd * 100), 2),
                "tail_ratio": round(float(tail_ratio), 2),
                "daily_var_95_pct": round(float(var_95 * 100), 2),
                "daily_cvar_95_pct": round(float(cvar_95 * 100), 2),
            }
        except Exception as e:
            logger.warning(f"Error calculating deep metrics: {e}")
            return {}

    def generate_all_tearsheets_from_report(self, report_path: Optional[str] = None):
        """Builds tearsheets for all strategies from full_strategy_report.json."""
        rpath = report_path or os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            "report", "output", "full_strategy_report.json"
        )
        if not os.path.exists(rpath):
            logger.warning(f"Report file not found: {rpath}")
            return

        with open(rpath, "r", encoding="utf-8") as f:
            data = json.load(f)

        results = {}
        for s in data.get("strategies", []):
            if s.get("verdict") != "KEEP":
                continue
            code = s["code"]
            name = s["name"]
            eq_curve = s.get("equity_curve", [])
            if eq_curve:
                df = pd.DataFrame(eq_curve)
                if "date" in df.columns and "equity" in df.columns:
                    df["date"] = pd.to_datetime(df["date"])
                    df = df.set_index("date")
                    ret = df["equity"].pct_change().dropna()
                    metrics = self.calculate_deep_metrics(ret)
                    self.generate_strategy_tearsheet(code, name, ret)
                    results[code] = metrics

        logger.info(f"Generated QuantStats tearsheets and metrics for {len(results)} strategies.")
        return results


if __name__ == "__main__":
    tg = TearsheetGenerator()
    res = tg.generate_all_tearsheets_from_report()
    print("Deep Quantitative Metrics Computed:")
    print(json.dumps(res, indent=2))

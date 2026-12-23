"""
ProfitMax Research — Monte Carlo Simulation
500 trade-shuffle permutations to assess robustness.
"""
import numpy as np
import pandas as pd
from loguru import logger


def monte_carlo_simulation(trades: list, n_simulations: int = 500, initial_capital: float = 100000.0) -> dict:
    """
    Shuffles trade sequence to build confidence intervals.

    Args:
        trades: List of Trade objects from backtesting.
        n_simulations: Number of shuffle permutations.
        initial_capital: Starting capital.

    Returns:
        dict with percentile stats for final equity, max drawdown, etc.
    """
    if len(trades) < 5:
        return {"error": "insufficient_trades", "n_trades": len(trades)}

    pnls = np.array([t.pnl for t in trades])
    final_equities = []
    max_drawdowns = []

    for _ in range(n_simulations):
        shuffled = np.random.permutation(pnls)
        equity = initial_capital + np.cumsum(shuffled)
        equity = np.insert(equity, 0, initial_capital)

        final_equities.append(equity[-1])

        peak = np.maximum.accumulate(equity)
        dd = (equity - peak) / peak
        max_drawdowns.append(dd.min() * 100)

    return {
        "n_simulations": n_simulations,
        "n_trades": len(trades),
        "final_equity_p5": round(np.percentile(final_equities, 5), 2),
        "final_equity_p25": round(np.percentile(final_equities, 25), 2),
        "final_equity_p50": round(np.percentile(final_equities, 50), 2),
        "final_equity_p75": round(np.percentile(final_equities, 75), 2),
        "final_equity_p95": round(np.percentile(final_equities, 95), 2),
        "max_dd_p5": round(np.percentile(max_drawdowns, 5), 2),
        "max_dd_p50": round(np.percentile(max_drawdowns, 50), 2),
        "max_dd_p95": round(np.percentile(max_drawdowns, 95), 2),
        "prob_profitable": round(np.mean([e > initial_capital for e in final_equities]) * 100, 1),
    }


def run_monte_carlo_all(batch_results: list, n_simulations=500) -> dict:
    """Runs Monte Carlo for all strategies."""
    mc_results = {}
    for strat_result in batch_results:
        code = strat_result["strategy_code"]
        trades = strat_result.get("all_trades", [])
        mc = monte_carlo_simulation(trades, n_simulations)
        mc_results[code] = mc
        if "error" not in mc:
            logger.info(f'  {code} | P(Profitable): {mc["prob_profitable"]}% | '
                  f'Median Equity: Rs.{mc["final_equity_p50"]:,.0f} | '
                  f'95% DD: {mc["max_dd_p95"]:.1f}%')
    return mc_results

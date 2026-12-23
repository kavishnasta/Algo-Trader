"""
ProfitMax Research — Batch Runner
Runs all 15 strategies against all stocks in one pass.
"""
import pandas as pd
from loguru import logger
from strategies.registry import get_all_strategies
from backtest.engine import run_backtest, BacktestResult


def run_all_strategies(all_data: dict, fee_segment="intraday") -> list:
    """
    Runs every strategy against every stock.

    Args:
        all_data: {symbol: indicator_frame_df}
        fee_segment: 'intraday' or 'delivery'

    Returns:
        List of BacktestResult objects.
    """
    strategies = get_all_strategies()
    all_results = []
    total = len(strategies) * len(all_data)
    count = 0

    for strat in strategies:
        strat_results = []
        for symbol, df in all_data.items():
            count += 1
            try:
                entries, exits = strat.generate_signals(df)

                # Safety: fill NaN with False
                entries = entries.fillna(False).astype(bool)
                exits = exits.fillna(False).astype(bool)

                result = run_backtest(
                    df=df,
                    entries=entries,
                    exits=exits,
                    strategy_name=f"{strat.code}: {strat.name}",
                    symbol=symbol,
                    direction=strat.direction,
                    sl_pct=strat.sl_pct,
                    tp_pct=strat.tp_pct,
                    fee_segment=fee_segment,
                )
                strat_results.append(result)

            except Exception as e:
                logger.warning(f'[FAIL] {strat.code} x {symbol}: {e}')

        # Aggregate metrics for this strategy across all stocks
        if strat_results:
            agg = aggregate_results(strat_results, strat)
            all_results.append(agg)
            logger.info(f'{strat.code} {strat.name:25s} | '
                  f'Trades: {agg["total_trades"]:4d} | '
                  f'Win: {agg["win_rate"]:5.1f}% | '
                  f'Sharpe: {agg["avg_sharpe"]:5.2f} | '
                  f'PF: {agg["avg_profit_factor"]:5.2f} | '
                  f'MaxDD: {agg["avg_max_dd"]:6.2f}%')

    return all_results


def aggregate_results(results: list, strategy) -> dict:
    """Aggregates backtest results across all stocks for one strategy."""
    all_trades = []
    sharpes = []
    pfs = []
    dds = []
    returns = []

    for r in results:
        all_trades.extend(r.trades)
        m = r.metrics
        if m["total_trades"] > 0:
            sharpes.append(m["sharpe"])
            dds.append(m["max_drawdown"])
            returns.append(m["total_return_pct"])

    wins = sum(1 for t in all_trades if t.pnl > 0)
    total = len(all_trades)

    gross_profit = sum(t.pnl for t in all_trades if t.pnl > 0)
    gross_loss = abs(sum(t.pnl for t in all_trades if t.pnl <= 0))
    overall_pf = gross_profit / gross_loss if gross_loss > 0 else (99.9 if gross_profit > 0 else 0)

    return {
        "strategy_code": strategy.code,
        "strategy_name": strategy.name,
        "category": strategy.category,
        "total_trades": total,
        "win_rate": (wins / total * 100) if total > 0 else 0,
        "avg_sharpe": sum(sharpes) / len(sharpes) if sharpes else 0,
        "avg_profit_factor": overall_pf,
        "avg_max_dd": sum(dds) / len(dds) if dds else 0,
        "avg_return_pct": sum(returns) / len(returns) if returns else 0,
        "total_fees": sum(t.fees for t in all_trades),
        "sl_exits": sum(1 for t in all_trades if t.exit_reason == "sl"),
        "tp_exits": sum(1 for t in all_trades if t.exit_reason == "tp"),
        "signal_exits": sum(1 for t in all_trades if t.exit_reason == "signal"),
        "per_stock_results": results,
        "all_trades": all_trades,
    }

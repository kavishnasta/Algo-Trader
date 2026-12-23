"""
ProfitMax v4 -- Isolated Backtest for Supertrend Pullback Strategy.
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
import numpy as np
from loguru import logger
from data.pull_nse_data import download_nifty50_data, load_cached_data
from data.quality_guard import clean_all
from data.indicator_frame import compute_all_indicators
from backtest.engine import run_backtest

from strategies.core.supertrend_pullback import SupertrendPullbackStrategy

def run_isolated_backtest():
    logger.info("=" * 60)
    logger.info("  Supertrend Pullback -- 10-Year Isolated Backtest")
    logger.info("=" * 60)

    # Step 1: Load data
    all_data = load_cached_data()
    if not all_data or len(all_data) < 10:
        all_data = download_nifty50_data(period="10y")

    # Step 2: Clean
    cleaned = clean_all(all_data)

    # Step 3: Compute indicators
    indicator_data = compute_all_indicators(cleaned)

    # Step 4: Run backtest
    strat = SupertrendPullbackStrategy()

    all_trades = []

    for symbol, df in indicator_data.items():
        try:
            entries, exits = strat.generate_signals(df)
            entries = entries.fillna(False).astype(bool)
            exits = exits.fillna(False).astype(bool)

            result = run_backtest(
                df=df,
                entries=entries,
                exits=exits,
                strategy_name="SupertrendPullback",
                symbol=symbol,
                direction="long",
                sl_pct=0.99,
                tp_pct=10.0,
                position_size_pct=0.12,
                fee_segment="delivery",
            )
            if result.trades:
                all_trades.extend(result.trades)
        except Exception as e:
            pass

    if not all_trades:
        logger.error("No trades generated! Strategy needs adjustment.")
        return

    wins = sum(1 for t in all_trades if t.pnl > 0)
    losses = sum(1 for t in all_trades if t.pnl <= 0)
    win_rate = wins / len(all_trades) * 100
    gross_profit = sum(t.pnl for t in all_trades if t.pnl > 0)
    gross_loss = abs(sum(t.pnl for t in all_trades if t.pnl <= 0))
    pf = gross_profit / gross_loss if gross_loss > 0 else 99.9

    logger.info(f"  Total Trades:     {len(all_trades)}")
    logger.info(f"  Win Rate:         {win_rate:.1f}%")
    logger.info(f"  Profit Factor:    {pf:.2f}")

    combined_pnls = sorted([(t.entry_date, t.pnl) for t in all_trades])
    equity = [100000]
    for _, pnl in combined_pnls:
        equity.append(equity[-1] + pnl)
    equity_s = pd.Series(equity)
    peak = equity_s.expanding().max()
    dd = (equity_s - peak) / peak
    max_dd = dd.min() * 100

    daily_returns = equity_s.pct_change().dropna()
    sharpe = (daily_returns.mean() / daily_returns.std()) * np.sqrt(252) if daily_returns.std() > 0 else 0

    logger.info(f"  Max Drawdown:     {max_dd:.2f}%")
    logger.info(f"  Sharpe Ratio:     {sharpe:.2f}")

if __name__ == "__main__":
    run_isolated_backtest()

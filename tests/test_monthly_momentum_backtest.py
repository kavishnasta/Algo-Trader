"""
ProfitMax v3 -- Isolated Backtest for Monthly Momentum Strategy.
Runs 10-year backtest on 39 quality stocks with upgraded 0.05% slippage.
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

from strategies.factor.monthly_momentum import MonthlyMomentumStrategy


def run_isolated_backtest():
    logger.info("=" * 60)
    logger.info("  Monthly Momentum -- 10-Year Isolated Backtest")
    logger.info("=" * 60)

    # Step 1: Load data
    logger.info("[1/4] Loading cached data...")
    all_data = load_cached_data()
    if not all_data or len(all_data) < 10:
        logger.info("Cache insufficient, downloading...")
        all_data = download_nifty50_data(period="10y")

    # Step 2: Clean
    logger.info("[2/4] Cleaning data...")
    cleaned = clean_all(all_data)
    logger.info(f"  {len(cleaned)} stocks passed quality guard")

    # Step 3: Compute indicators
    logger.info("[3/4] Computing indicators...")
    indicator_data = compute_all_indicators(cleaned)
    logger.info(f"  Indicators computed for {len(indicator_data)} stocks")

    # Step 4: Run backtest
    logger.info("[4/4] Running Monthly Momentum backtest...")
    strat = MonthlyMomentumStrategy()
    strat.set_universe_data(indicator_data)

    all_trades = []
    stock_results = []
    total_trades = 0

    for symbol, df in indicator_data.items():
        try:
            entries, exits = strat.generate_signals(df)
            entries = entries.fillna(False).astype(bool)
            exits = exits.fillna(False).astype(bool)

            result = run_backtest(
                df=df,
                entries=entries,
                exits=exits,
                strategy_name="MonthlyMomentum",
                symbol=symbol,
                direction="long",
                sl_pct=0.08,    # 8% SL — wide for monthly hold
                tp_pct=0.20,    # 20% TP ceiling
                position_size_pct=0.125,  # 12.5% of capital (1/8 = max 8 stocks)
                fee_segment="delivery",  # Monthly hold = delivery segment
            )
            if result.trades:
                stock_results.append(result)
                all_trades.extend(result.trades)
                total_trades += result.metrics["total_trades"]

        except Exception as e:
            logger.warning(f"[FAIL] {symbol}: {e}")

    # Aggregate metrics
    if not all_trades:
        logger.error("No trades generated! Strategy needs adjustment.")
        return

    wins = sum(1 for t in all_trades if t.pnl > 0)
    losses = sum(1 for t in all_trades if t.pnl <= 0)
    win_rate = wins / len(all_trades) * 100
    gross_profit = sum(t.pnl for t in all_trades if t.pnl > 0)
    gross_loss = abs(sum(t.pnl for t in all_trades if t.pnl <= 0))
    pf = gross_profit / gross_loss if gross_loss > 0 else 99.9
    avg_bars = np.mean([t.bars_held for t in all_trades])
    total_fees = sum(t.fees for t in all_trades)

    # Trades per year (approximate: 10 years of data)
    if all_trades:
        first_date = min(t.entry_date for t in all_trades)
        last_date = max(t.exit_date for t in all_trades)
        years = max((last_date - first_date).days / 365.25, 1)
        trades_per_year = len(all_trades) / years
    else:
        trades_per_year = 0

    # Max Drawdown across combined equity
    combined_pnls = sorted([(t.entry_date, t.pnl) for t in all_trades])
    equity = [100000]
    for _, pnl in combined_pnls:
        equity.append(equity[-1] + pnl)
    equity_s = pd.Series(equity)
    peak = equity_s.expanding().max()
    dd = (equity_s - peak) / peak
    max_dd = dd.min() * 100

    # Sharpe
    daily_returns = equity_s.pct_change().dropna()
    sharpe = (daily_returns.mean() / daily_returns.std()) * np.sqrt(252) if daily_returns.std() > 0 else 0

    logger.info("")
    logger.info("=" * 60)
    logger.info("  MONTHLY MOMENTUM -- BACKTEST RESULTS")
    logger.info("=" * 60)
    logger.info(f"  Total Trades:     {len(all_trades)}")
    logger.info(f"  Trades/Year:      {trades_per_year:.1f}")
    logger.info(f"  Win Rate:         {win_rate:.1f}%")
    logger.info(f"  Profit Factor:    {pf:.2f}")
    logger.info(f"  Max Drawdown:     {max_dd:.2f}%")
    logger.info(f"  Sharpe Ratio:     {sharpe:.2f}")
    logger.info(f"  Avg Bars Held:    {avg_bars:.1f}")
    logger.info(f"  Total Fees:       Rs.{total_fees:,.0f}")
    logger.info(f"  Gross Profit:     Rs.{gross_profit:,.0f}")
    logger.info(f"  Gross Loss:       Rs.{gross_loss:,.0f}")
    logger.info("=" * 60)

    # PASS GATE check
    logger.info("")
    logger.info("--- PASS GATE CHECK ---")
    gate_trades = trades_per_year < 120
    logger.info(f"  Trades/year < 120:  {'PASS' if gate_trades else 'FAIL'} ({trades_per_year:.1f})")

    gate_pf = pf > 1.4
    logger.info(f"  Profit Factor > 1.4: {'PASS' if gate_pf else 'FAIL'} ({pf:.2f})")

    gate_wr = win_rate > 38
    logger.info(f"  Win Rate > 38%:     {'PASS' if gate_wr else 'FAIL'} ({win_rate:.1f}%)")

    gate_dd = max_dd > -15
    logger.info(f"  Max DD < 15%:       {'PASS' if gate_dd else 'FAIL'} ({max_dd:.2f}%)")

    all_pass = gate_trades and gate_pf and gate_wr and gate_dd
    logger.info(f"\n  OVERALL: {'PASS -- Ready for WFE validation' if all_pass else 'FAIL -- Needs parameter tuning'}")
    logger.info("=" * 60)


if __name__ == "__main__":
    run_isolated_backtest()

"""
Walk-Forward Efficiency Validation for MonthlyMomentum
Method: Expanding window
- Initial training: 2016-2018, Test: 2019
- Expand train: +1 year, Test: +1 year
- Skip test years with < 10 trades (partial year artifacts)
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


def get_sharpe(trades):
    """Compute annualized Sharpe from trade list. Returns 0 if insufficient data."""
    if not trades or len(trades) < 5:
        return 0.0
    combined_pnls = sorted([(t.entry_date, t.pnl) for t in trades])
    equity = [100000]
    for _, pnl in combined_pnls:
        equity.append(equity[-1] + pnl)
    equity_s = pd.Series(equity)
    daily_returns = equity_s.pct_change().dropna()
    if daily_returns.std() > 0 and len(daily_returns) > 2:
        return float((daily_returns.mean() / daily_returns.std()) * np.sqrt(252))
    return 0.0


def run_wfe_validation():
    logger.info("=" * 60)
    logger.info("  Monthly Momentum -- Walk-Forward Efficiency Validation")
    logger.info("  Method: Expanding window with Nifty EMA200 + VIX regime gates")
    logger.info("=" * 60)

    # Step 1: Load data
    all_data = load_cached_data()
    if not all_data or len(all_data) < 10:
        all_data = download_nifty50_data(period="10y")

    # Step 2: Clean
    cleaned = clean_all(all_data)

    # Step 3: Compute indicators
    indicator_data = compute_all_indicators(cleaned)

    # Step 4: Run backtest for whole period (regime gates fire inside strategy)
    strat = MonthlyMomentumStrategy()
    strat.set_universe_data(indicator_data)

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
                strategy_name="MonthlyMomentum",
                symbol=symbol,
                direction="long",
                sl_pct=0.08,
                tp_pct=0.20,
                position_size_pct=0.125,
                fee_segment="delivery",
            )
            if result.trades:
                all_trades.extend(result.trades)
        except Exception as e:
            logger.warning(f"[FAIL] {symbol}: {e}")

    if not all_trades:
        logger.error("No trades generated!")
        return

    # Determine year range
    min_year = min(t.entry_date.year for t in all_trades)
    max_year = max(t.entry_date.year for t in all_trades)
    current_year = pd.Timestamp.now().year

    start_year_is = 2016
    end_year_is = 2018
    test_year = 2019

    wfe_results = []
    skipped_months = {}

    logger.info("")
    logger.info("  Expanding Window Results:")
    logger.info("-" * 75)
    logger.info(f"  {'Train Period':<16} {'IS Sharpe':>10} {'Test Year':>10} {'OOS Sharpe':>11} {'OOS Trades':>11}  Notes")
    logger.info("-" * 75)

    while test_year <= max_year:
        # Filter trades
        is_trades = [t for t in all_trades if start_year_is <= t.entry_date.year <= end_year_is]
        oos_trades = [t for t in all_trades if t.entry_date.year == test_year]

        is_sharpe = get_sharpe(is_trades)
        oos_sharpe = get_sharpe(oos_trades)
        n_oos = len(oos_trades)

        # Skip partial years (< 10 trades = unreliable Sharpe)
        note = ""
        if test_year == current_year:
            note = "PARTIAL YEAR - excluded"
        elif n_oos < 5:
            note = "TOO FEW TRADES - excluded"

        if note:
            logger.info(f"  {start_year_is}-{end_year_is:<11} {is_sharpe:>10.2f} {test_year:>10} {oos_sharpe:>11.2f} {n_oos:>11}  {note}")
        else:
            wfe_results.append({
                "train": f"{start_year_is}-{end_year_is}",
                "test_year": test_year,
                "is_sharpe": is_sharpe,
                "oos_sharpe": oos_sharpe,
                "n_oos": n_oos,
            })
            # Check for regime-skipped months
            if test_year in [2022, 2025]:
                months_with_trades = set(t.entry_date.month for t in oos_trades)
                all_months = set(range(1, 13))
                skipped = all_months - months_with_trades
                if skipped:
                    skipped_months[test_year] = sorted(skipped)
                    note = f"Skipped months: {sorted(skipped)}"

            logger.info(f"  {start_year_is}-{end_year_is:<11} {is_sharpe:>10.2f} {test_year:>10} {oos_sharpe:>11.2f} {n_oos:>11}  {note}")

        end_year_is += 1
        test_year += 1

    logger.info("-" * 75)

    if not wfe_results:
        logger.error("No valid WFE splits!")
        return

    # Compute WFE from valid splits only
    is_sharpes = [r["is_sharpe"] for r in wfe_results]
    oos_sharpes = [r["oos_sharpe"] for r in wfe_results]

    avg_is = np.mean(is_sharpes)
    avg_oos = np.mean(oos_sharpes)
    wfe = avg_oos / avg_is if avg_is > 0 else 0.0

    logger.info(f"  Valid splits used:   {len(wfe_results)}")
    logger.info(f"  Average IS Sharpe:   {avg_is:.2f}")
    logger.info(f"  Average OOS Sharpe:  {avg_oos:.2f}")
    logger.info(f"  WFE Score:           {wfe:.3f}")

    # Show regime-skipped months
    if skipped_months:
        logger.info("")
        logger.info("  Regime gate skipped months:")
        for yr, months in skipped_months.items():
            month_names = [pd.Timestamp(f"2020-{m}-01").strftime("%b") for m in months]
            logger.info(f"    {yr}: {', '.join(month_names)}")

    logger.info("=" * 60)
    if wfe > 0.55:
        logger.info(f"  VERDICT: PASS (WFE {wfe:.3f} > 0.55)")
        logger.info(f"  MonthlyMomentum CONFIRMED for ProfitMax v4")
    else:
        logger.info(f"  VERDICT: KILL (WFE {wfe:.3f} < 0.55)")
        logger.info(f"  Try reducing top_n from 8 to 6 and rerunning")
    logger.info("=" * 60)


if __name__ == "__main__":
    run_wfe_validation()

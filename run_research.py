"""
ProfitMax Research Pipeline — Single Entry Point
=================================================
Run: python run_research.py
Does the entire 7-step pipeline end to end.
Drops a dated /report folder with every tearsheet and the master ranking table.

Options:
    --period 1y         Data period (default: 1y; options: 1y, 2y, 5y)
    --stocks 10         Number of stocks to test (default: all 50)
    --skip-ml           Skip ML signal scoring
    --skip-wf           Skip walk-forward validation
    --quick             Quick mode: 10 stocks, skip ML & WF
"""
import os
import sys
import argparse
import time
from datetime import datetime
import pandas as pd
from loguru import logger

# Ensure project root is on path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config.settings import settings
from data.pull_nse_data import download_nifty50_data, load_cached_data, NIFTY50_SYMBOLS
from data.quality_guard import clean_all
from data.indicator_frame import compute_all_indicators
from strategies.registry import get_all_strategies
from backtest.batch_runner import run_all_strategies
from backtest.walk_forward import validate_all_strategies
from backtest.monte_carlo import run_monte_carlo_all
from ml.regime_detector import add_regime_to_all
from report.tearsheet_gen import generate_all_tearsheets
from report.master_ranking import rank_strategies


def main():
    parser = argparse.ArgumentParser(description="ProfitMax Research Pipeline")
    parser.add_argument("--period", default="1y", help="Data period: 1y, 2y, 5y, 60d (default: 1y)")
    parser.add_argument("--interval", default="1d", help="Data interval: 1d, 15m, 1h (default: 1d)")
    parser.add_argument("--stocks", type=int, default=0, help="Number of stocks (0=all 50)")
    parser.add_argument("--skip-ml", action="store_true", help="Skip ML signal scoring")
    parser.add_argument("--skip-wf", action="store_true", help="Skip walk-forward validation")
    parser.add_argument("--quick", action="store_true", help="Quick mode: 10 stocks, skip ML & WF")
    parser.add_argument("--use-cache", action="store_true", help="Use cached data if available")
    args = parser.parse_args()

    if args.quick:
        args.stocks = 10
        args.skip_ml = True
        args.skip_wf = True

    # Setup Logging
    logger.remove()
    logger.add(sys.stderr, level="INFO")
    logger.add("logs/research_{time}.log", rotation="10 MB", level="DEBUG")

    start_time = time.time()
    run_date = datetime.now().strftime("%Y%m%d_%H%M")
    report_dir = os.path.join("report", "output", f"report_{run_date}")
    os.makedirs(report_dir, exist_ok=True)

    logger.info("=" * 60)
    logger.info("  ProfitMax Research Pipeline")
    logger.info(f"  Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info(f"  Period: {args.period} | Report: {report_dir}")
    logger.info("=" * 60)

    # ─── Step 1: Data ─────────────────────────────────────────
    logger.info(f"\n{'='*60}")
    logger.info("[Step 1/7] DATA - Pulling OHLCV for Nifty50")
    logger.info("=" * 60)

    symbols = NIFTY50_SYMBOLS
    if args.stocks > 0:
        symbols = symbols[:args.stocks]
        logger.info(f"  Using {len(symbols)} stocks (limited)")

    if args.use_cache:
        all_data = load_cached_data()
        if not all_data:
            logger.info("  No cache found - downloading fresh...")
            all_data = download_nifty50_data(symbols=symbols, period=args.period, interval=args.interval)
    else:
        all_data = download_nifty50_data(symbols=symbols, period=args.period, interval=args.interval)

    if not all_data:
        logger.error("  FATAL: No data downloaded. Check internet connection.")
        return

    # ─── Step 2: Clean ────────────────────────────────────────
    logger.info(f"\n{'='*60}")
    logger.info("[Step 2/7] CLEAN - Quality guard (gaps, zero-vol, splits)")
    logger.info("=" * 60)
    all_data = clean_all(all_data)

    # ─── Step 3: Indicators ───────────────────────────────────
    logger.info(f"\n{'='*60}")
    logger.info("[Step 3/7] INDICATORS - Computing 40+ indicators")
    logger.info("=" * 60)
    all_data = compute_all_indicators(all_data)

    # Add regime detection
    all_data = add_regime_to_all(all_data)

    # ─── Step 4: Batch Backtest ───────────────────────────────
    logger.info(f"\n{'='*60}")
    logger.info("[Step 4/7] BACKTEST - Running 15 strategies x all stocks")
    logger.info("=" * 60)
    batch_results = run_all_strategies(all_data, fee_segment="intraday")

    if not batch_results:
        logger.error("  No results generated. Check strategy implementations.")
        return

    # ─── Step 5: Walk-Forward Validation ──────────────────────
    logger.info(f"\n{'='*60}")
    logger.info("[Step 5/7] WALK-FORWARD - OOS validation")
    logger.info("=" * 60)
    wf_results = {}
    if args.skip_wf:
        logger.info("  [SKIP] Skipped (--skip-wf)")
        for strat in get_all_strategies():
            wf_results[strat.code] = {"avg_wfe": 0, "passed": False, "stocks_tested": 0}
    else:
        strategies = get_all_strategies()
        # Use shorter windows for limited data
        total_bars = min(len(df) for df in all_data.values()) if all_data else 0
        train_days = min(252, total_bars // 3)  # Adapt to available data
        test_days = min(63, total_bars // 6)
        if train_days < 60:
            logger.warning(f"  Limited data ({total_bars} bars). Using train={train_days}, test={test_days}")
        wf_results = validate_all_strategies(all_data, strategies,
                                              train_days=train_days, test_days=test_days)

    # ─── Step 5.5: Monte Carlo ────────────────────────────────
    logger.info(f"\n{'='*60}")
    logger.info("[Step 5.5] MONTE CARLO - 500 trade-shuffle permutations")
    logger.info("=" * 60)
    mc_results = run_monte_carlo_all(batch_results, n_simulations=500)

    # ─── Step 6: ML Analysis ─────────────────────────────────
    logger.info(f"\n{'='*60}")
    logger.info("[Step 6/7] ML ANALYSIS - XGBoost signal scoring")
    logger.info("=" * 60)
    if args.skip_ml:
        logger.info("  [SKIP] Skipped (--skip-ml)")
    else:
        try:
            from ml.feature_engineer import FeatureEngineer, build_features_from_trades
            from ml.signal_scorer import SignalScorer

            # Collect all trades with symbol info
            all_trades_with_symbol = []
            for strat_result in batch_results:
                for per_stock_result in strat_result.get("per_stock_results", []):
                    for trade in per_stock_result.trades:
                        trade.symbol = per_stock_result.symbol
                        trade.strategy_name = strat_result["strategy_code"]
                        all_trades_with_symbol.append(trade)
            
            # Export all trades to CSV for dashboard
            if all_trades_with_symbol:
                trades_data = []
                for t in all_trades_with_symbol:
                    trades_data.append({
                        "Symbol": t.symbol,
                        "Strategy": t.strategy_name,
                        "Entry Time": t.entry_date,
                        "Exit Time": t.exit_date,
                        "Direction": "Long" if getattr(t, "direction", "long") == "long" else "Short",
                        "Entry Price": round(t.entry_price, 2),
                        "Exit Price": round(t.exit_price, 2),
                        "PnL": round(t.pnl, 2),
                        "PnL %": round(t.pnl_pct, 4),
                        "Fees": round(t.fees, 2),
                        "Exit Reason": t.exit_reason,
                        "Bars Held": t.bars_held
                    })
                os.makedirs(report_dir, exist_ok=True)
                pd.DataFrame(trades_data).to_csv(os.path.join(report_dir, "all_trades.csv"), index=False)

            if all_trades_with_symbol:
                feature_df = build_features_from_trades(all_trades_with_symbol, all_data)
                if len(feature_df) >= 200:
                    scorer = SignalScorer()
                    ml_metrics = scorer.train(feature_df)
                    logger.info(f"  ML training result: {ml_metrics}")
                else:
                    logger.warning(f"  Only {len(feature_df)} trades - need 200+ for ML training")
            else:
                logger.warning("  No trades available for ML training")
        except Exception as e:
            logger.exception(f"  ML analysis failed: {e}")

    # ─── Step 7: Final Report ─────────────────────────────────
    logger.info(f"\n{'='*60}")
    logger.info("[Step 7/7] REPORT - Generating tearsheets & master ranking")
    logger.info("=" * 60)

    generate_all_tearsheets(batch_results, mc_results, wf_results, report_dir)
    ranking = rank_strategies(batch_results, wf_results, mc_results, report_dir)

    # ─── Summary ──────────────────────────────────────────────
    elapsed = time.time() - start_time
    logger.info(f"\n{'='*60}")
    logger.info(f"  PIPELINE COMPLETE")
    n_strats = len(get_all_strategies())
    logger.info(f"  Time: {elapsed:.1f}s | Stocks: {len(all_data)} | Strategies: {n_strats}")
    logger.info(f"  Reports: {os.path.abspath(report_dir)}")
    logger.info(f"  Files:")
    for f in sorted(os.listdir(report_dir)):
        logger.info(f"    - {f}")
    logger.info("=" * 60)


if __name__ == "__main__":
    main()

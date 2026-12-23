"""
ProfitMax — Full Strategy Backtest Report Generator
====================================================
Downloads 10-15 years of data and backtests ALL strategies independently.
Each strategy gets ₹1,00,000 capital.
Saves complete results as JSON for the dashboard.

Usage: python run_full_backtest.py
"""
import os
import sys
import time
import json
import numpy as np
import pandas as pd
from datetime import datetime
from loguru import logger

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data.pull_nse_data import download_nifty50_data, NIFTY50_SYMBOLS
from data.quality_guard import clean_all
from data.indicator_frame import compute_all_indicators
from strategies.registry import get_all_strategies
from backtest.engine import run_backtest, calculate_metrics
from backtest.monte_carlo import monte_carlo_simulation

# ── Config ──
INITIAL_CAPITAL = 100000.0   # ₹1 lakh per strategy
DATA_PERIOD = "max"          # Maximum available (10-20 years)
FEE_SEGMENT = "intraday"
REPORT_DIR = os.path.join("report", "output")
RESULT_FILE = os.path.join(REPORT_DIR, "full_strategy_report.json")


def main():
    logger.remove()
    logger.add(sys.stderr, level="INFO", format="{time:HH:mm:ss} | {level} | {message}")
    logger.add("logs/full_backtest_{time}.log", rotation="50 MB", level="DEBUG")

    start_time = time.time()
    os.makedirs(REPORT_DIR, exist_ok=True)

    logger.info("=" * 70)
    logger.info("  PROFITMAX — FULL STRATEGY BACKTEST")
    logger.info(f"  Capital per strategy: ₹{INITIAL_CAPITAL:,.0f}")
    logger.info(f"  Data period: {DATA_PERIOD} (10-15 years)")
    logger.info(f"  Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("=" * 70)

    # ═══════════════ STEP 1: Download Data ═══════════════
    logger.info(f"\n[1/5] DOWNLOADING DATA — {len(NIFTY50_SYMBOLS)} stocks, period={DATA_PERIOD}")
    all_data = download_nifty50_data(symbols=NIFTY50_SYMBOLS, period=DATA_PERIOD)
    if not all_data:
        logger.error("FATAL: No data downloaded.")
        return
    logger.info(f"  Downloaded {len(all_data)} stocks")
    for sym, df in list(all_data.items())[:3]:
        logger.info(f"  {sym}: {len(df)} bars ({df.index[0].date()} → {df.index[-1].date()})")

    # ═══════════════ STEP 2: Clean ═══════════════
    logger.info(f"\n[2/5] CLEANING DATA")
    all_data = clean_all(all_data)
    logger.info(f"  {len(all_data)} stocks passed quality guard")

    # ═══════════════ STEP 3: Indicators ═══════════════
    logger.info(f"\n[3/5] COMPUTING 40+ INDICATORS")
    all_data = compute_all_indicators(all_data)

    # Download Nifty50 for benchmark
    logger.info("  Downloading Nifty50 benchmark...")
    import yfinance as yf
    nifty = yf.download("^NSEI", period=DATA_PERIOD, auto_adjust=True, progress=False)
    if isinstance(nifty.columns, pd.MultiIndex):
        nifty.columns = nifty.columns.get_level_values(0)

    nifty_benchmark = {}
    if nifty is not None and len(nifty) > 0:
        nifty_close = nifty['Close']
        if isinstance(nifty_close, pd.DataFrame):
            nifty_close = nifty_close.iloc[:, 0]
        nifty_start = float(nifty_close.iloc[0])
        nifty_end = float(nifty_close.iloc[-1])
        nifty_days = len(nifty_close)
        nifty_years = nifty_days / 252
        nifty_return = (nifty_end / nifty_start - 1) * 100
        nifty_cagr = ((nifty_end / nifty_start) ** (1 / nifty_years) - 1) * 100 if nifty_years > 0 else 0

        nifty_peak = nifty_close.expanding().max()
        nifty_dd = ((nifty_close - nifty_peak) / nifty_peak).min() * 100

        nifty_benchmark = {
            "total_return_pct": round(nifty_return, 2),
            "cagr": round(nifty_cagr, 2),
            "max_drawdown": round(nifty_dd, 2),
            "start_date": str(nifty_close.index[0].date()),
            "end_date": str(nifty_close.index[-1].date()),
            "years": round(nifty_years, 1),
        }
        logger.info(f"  Nifty50: {nifty_benchmark['start_date']} → {nifty_benchmark['end_date']} "
                    f"({nifty_benchmark['years']}y) | Return: {nifty_return:.1f}% | CAGR: {nifty_cagr:.1f}%")

    # ═══════════════ STEP 4: Backtest All Strategies ═══════════════
    logger.info(f"\n[4/5] BACKTESTING ALL STRATEGIES (₹{INITIAL_CAPITAL:,.0f} each)")
    strategies = get_all_strategies()
    logger.info(f"  {len(strategies)} strategies × {len(all_data)} stocks")

    all_strategy_results = []

    # Strategies to skip in daily equity backtesting
    SKIP_STRATEGIES = {"WeeklyIronCondor"}  # Options strategy, not equity
    INTRADAY_ONLY = set()  # Populated from strategy metadata
    for s in strategies:
        if getattr(s, 'timeframe_required', None) == '15m':
            INTRADAY_ONLY.add(s.name)

    for strat_idx, strat in enumerate(strategies):
        strat_start = time.time()

        # Skip strategies that don't belong in daily equity backtesting
        if strat.name in SKIP_STRATEGIES:
            all_strategy_results.append({
                "code": strat.code, "name": strat.name,
                "category": strat.category, "direction": strat.direction,
                "sl_pct": strat.sl_pct, "tp_pct": strat.tp_pct,
                "timeframe": strat.timeframe,
                "optimal_regimes": strat.optimal_regimes,
                "metrics": {"total_trades": 0, "total_pnl": 0, "win_rate": 0},
                "monte_carlo": {}, "trades": [], "equity_curve": [],
                "per_stock": [], "verdict": "SKIP",
                "verdict_reason": f"Skipped: {strat.name} is not an equity strategy",
            })
            logger.info(f"  ⏭️  [{strat_idx+1}/{len(strategies)}] {strat.code:8s} {strat.name:28s} | SKIPPED (not equity)")
            continue

        if strat.name in INTRADAY_ONLY:
            all_strategy_results.append({
                "code": strat.code, "name": strat.name,
                "category": strat.category, "direction": strat.direction,
                "sl_pct": strat.sl_pct, "tp_pct": strat.tp_pct,
                "timeframe": strat.timeframe,
                "optimal_regimes": strat.optimal_regimes,
                "metrics": {"total_trades": 0, "total_pnl": 0, "win_rate": 0},
                "monte_carlo": {}, "trades": [], "equity_curve": [],
                "per_stock": [], "verdict": "SKIP",
                "verdict_reason": f"Skipped: {strat.name} requires intraday (15m) data",
            })
            logger.info(f"  ⏭️  [{strat_idx+1}/{len(strategies)}] {strat.code:8s} {strat.name:28s} | SKIPPED (intraday only)")
            continue

        strat_trades = []
        strat_equity_curves = {}
        per_stock_metrics = []

        # Compute regime mask for short strategies (only allow shorts when Nifty < EMA200)
        regime_mask_short = None
        if strat.direction == "short" and nifty is not None and len(nifty) > 0:
            nifty_close = nifty['Close']
            if isinstance(nifty_close, pd.DataFrame):
                nifty_close = nifty_close.iloc[:, 0]
            nifty_ema200 = nifty_close.ewm(span=200, adjust=False).mean()
            # Bear/ranging regime: Nifty below EMA200
            regime_mask_short = nifty_close < nifty_ema200

        for symbol, df in all_data.items():
            try:
                entries, exits = strat.generate_signals(df)
                entries = entries.fillna(False).astype(bool)
                exits = exits.fillna(False).astype(bool)

                # Regime filter: zero out short entries during bull market
                if strat.direction == "short" and regime_mask_short is not None:
                    # Align regime mask to stock's index
                    aligned_mask = regime_mask_short.reindex(df.index, method='ffill').fillna(False)
                    entries = entries & aligned_mask

                result = run_backtest(
                    df=df, entries=entries, exits=exits,
                    strategy_name=f"{strat.code}: {strat.name}",
                    symbol=symbol,
                    direction=strat.direction,
                    sl_pct=strat.sl_pct,
                    tp_pct=strat.tp_pct,
                    initial_capital=INITIAL_CAPITAL,
                    fee_segment=FEE_SEGMENT,
                )

                # Collect trades
                for t in result.trades:
                    strat_trades.append({
                        "symbol": symbol,
                        "entry_date": str(t.entry_date),
                        "exit_date": str(t.exit_date),
                        "entry_price": round(t.entry_price, 2),
                        "exit_price": round(t.exit_price, 2),
                        "direction": t.direction,
                        "exit_reason": t.exit_reason,
                        "pnl": round(t.pnl, 2),
                        "pnl_pct": round(t.pnl_pct, 2),
                        "fees": round(t.fees, 2),
                        "bars_held": t.bars_held,
                    })

                if result.trades:
                    per_stock_metrics.append({
                        "symbol": symbol,
                        "trades": result.metrics["total_trades"],
                        "win_rate": result.metrics["win_rate"],
                        "total_return_pct": result.metrics["total_return_pct"],
                        "sharpe": result.metrics["sharpe"],
                        "max_drawdown": result.metrics["max_drawdown"],
                    })

                # Save equity curve for best stock
                if result.equity_curve is not None and len(result.trades) > 0:
                    strat_equity_curves[symbol] = result

            except Exception as e:
                logger.debug(f"  {strat.code} × {symbol}: {e}")

        # ── Aggregate metrics ──
        if strat_trades:
            wins = sum(1 for t in strat_trades if t["pnl"] > 0)
            total = len(strat_trades)
            gross_profit = sum(t["pnl"] for t in strat_trades if t["pnl"] > 0)
            gross_loss = abs(sum(t["pnl"] for t in strat_trades if t["pnl"] <= 0))
            all_pnls = [t["pnl"] for t in strat_trades]
            avg_win = np.mean([t["pnl"] for t in strat_trades if t["pnl"] > 0]) if wins > 0 else 0
            avg_loss = abs(np.mean([t["pnl"] for t in strat_trades if t["pnl"] <= 0])) if total - wins > 0 else 0.001
            win_rate = wins / total * 100
            profit_factor = gross_profit / gross_loss if gross_loss > 0 else 99.9
            expectancy = (win_rate / 100 * avg_win) - ((100 - win_rate) / 100 * avg_loss)

            # Average Sharpe across stocks
            sharpes = [s["sharpe"] for s in per_stock_metrics if s["sharpe"] != 0]
            avg_sharpe = np.mean(sharpes) if sharpes else 0

            # Max consecutive losses
            max_consec_losses = 0
            current_losses = 0
            for p in all_pnls:
                if p <= 0:
                    current_losses += 1
                    max_consec_losses = max(max_consec_losses, current_losses)
                else:
                    current_losses = 0

            total_pnl = sum(all_pnls)
            total_fees = sum(t["fees"] for t in strat_trades)
            avg_bars = np.mean([t["bars_held"] for t in strat_trades])

            # Best and worst stock
            stock_pnls = {}
            for t in strat_trades:
                stock_pnls[t["symbol"]] = stock_pnls.get(t["symbol"], 0) + t["pnl"]
            best_stock = max(stock_pnls.items(), key=lambda x: x[1]) if stock_pnls else ("", 0)
            worst_stock = min(stock_pnls.items(), key=lambda x: x[1]) if stock_pnls else ("", 0)

            # Monte Carlo
            from backtest.engine import Trade as BtTrade
            mc_trades = []
            for t in strat_trades:
                bt = BtTrade(
                    entry_date=pd.Timestamp(t["entry_date"]),
                    exit_date=pd.Timestamp(t["exit_date"]),
                    entry_price=t["entry_price"],
                    exit_price=t["exit_price"],
                    direction=t["direction"],
                    exit_reason=t["exit_reason"],
                    pnl=t["pnl"],
                    pnl_pct=t["pnl_pct"],
                    fees=t["fees"],
                    bars_held=t["bars_held"],
                )
                mc_trades.append(bt)

            mc = monte_carlo_simulation(mc_trades, n_simulations=500, initial_capital=INITIAL_CAPITAL)

            # Build equity curve (from best performing stock)
            equity_data = []
            if strat_equity_curves:
                best_eq_symbol = max(strat_equity_curves.keys(),
                    key=lambda s: strat_equity_curves[s].metrics.get("total_return_pct", 0))
                eq = strat_equity_curves[best_eq_symbol].equity_curve
                if eq is not None:
                    # Sample to max 500 points
                    step = max(1, len(eq) // 500)
                    for i in range(0, len(eq), step):
                        equity_data.append({
                            "date": str(eq.index[i]),
                            "equity": round(float(eq.iloc[i]), 2),
                        })

            # ── Verdict logic with reason ──
            verdict = "KILL"
            verdict_reason = ""
            if total < 20:
                verdict_reason = f"Too few trades ({total} < 20)"
            elif total_pnl <= 0:
                verdict_reason = f"Negative P&L (₹{total_pnl:,.0f})"
            elif profit_factor < 1.0:
                verdict_reason = f"PF below 1.0 ({profit_factor:.2f})"
            else:
                verdict = "KEEP"
                verdict_reason = f"Profitable: PF={profit_factor:.2f}, WR={win_rate:.1f}%, P&L=₹{total_pnl:,.0f}"

            strategy_result = {
                "code": strat.code,
                "name": strat.name,
                "category": strat.category,
                "direction": strat.direction,
                "sl_pct": strat.sl_pct,
                "tp_pct": strat.tp_pct,
                "timeframe": strat.timeframe,
                "optimal_regimes": strat.optimal_regimes,
                "metrics": {
                    "total_trades": total,
                    "win_rate": round(win_rate, 1),
                    "total_pnl": round(total_pnl, 2),
                    "avg_pnl": round(np.mean(all_pnls), 2),
                    "avg_win": round(avg_win, 2),
                    "avg_loss": round(avg_loss, 2),
                    "profit_factor": round(profit_factor, 2),
                    "expectancy": round(expectancy, 2),
                    "avg_sharpe": round(avg_sharpe, 2),
                    "max_consecutive_losses": max_consec_losses,
                    "total_fees": round(total_fees, 2),
                    "avg_bars_held": round(avg_bars, 1),
                    "best_stock": {"symbol": best_stock[0], "pnl": round(best_stock[1], 2)},
                    "worst_stock": {"symbol": worst_stock[0], "pnl": round(worst_stock[1], 2)},
                    "sl_exits": sum(1 for t in strat_trades if t["exit_reason"] == "sl"),
                    "tp_exits": sum(1 for t in strat_trades if t["exit_reason"] == "tp"),
                    "signal_exits": sum(1 for t in strat_trades if t["exit_reason"] == "signal"),
                },
                "monte_carlo": mc if "error" not in mc else {},
                "trades": strat_trades,
                "equity_curve": equity_data,
                "per_stock": per_stock_metrics,
                "verdict": verdict,
                "verdict_reason": verdict_reason,
            }
            all_strategy_results.append(strategy_result)

            elapsed = time.time() - strat_start
            icon = "✅" if strategy_result["verdict"] == "KEEP" else "❌"
            logger.info(
                f"  {icon} [{strat_idx+1}/{len(strategies)}] {strat.code:8s} {strat.name:28s} | "
                f"Trades: {total:4d} | Win: {win_rate:5.1f}% | "
                f"PF: {profit_factor:5.2f} | P&L: ₹{total_pnl:>10,.0f} | "
                f"{elapsed:.1f}s"
            )
        else:
            all_strategy_results.append({
                "code": strat.code, "name": strat.name,
                "category": strat.category, "direction": strat.direction,
                "sl_pct": strat.sl_pct, "tp_pct": strat.tp_pct,
                "timeframe": strat.timeframe,
                "optimal_regimes": strat.optimal_regimes,
                "metrics": {"total_trades": 0, "total_pnl": 0, "win_rate": 0},
                "monte_carlo": {}, "trades": [], "equity_curve": [],
                "per_stock": [], "verdict": "KILL",
                "verdict_reason": "No trades generated",
            })
            logger.info(f"  ⚪ [{strat_idx+1}/{len(strategies)}] {strat.code:8s} {strat.name:28s} | No trades")

    # ═══════════════ STEP 5: Save Report ═══════════════
    logger.info(f"\n[5/5] SAVING REPORT")

    # Sort by total P&L
    all_strategy_results.sort(key=lambda x: x["metrics"].get("total_pnl", 0), reverse=True)

    # Summary stats
    kept = [s for s in all_strategy_results if s["verdict"] == "KEEP"]
    killed = [s for s in all_strategy_results if s["verdict"] == "KILL"]
    total_all_pnl = sum(s["metrics"].get("total_pnl", 0) for s in all_strategy_results)

    report = {
        "report_type": "individual_strategy_backtest",
        "generated_at": datetime.now().isoformat(),
        "config": {
            "capital_per_strategy": INITIAL_CAPITAL,
            "data_period": DATA_PERIOD,
            "fee_segment": FEE_SEGMENT,
            "total_strategies": len(all_strategy_results),
            "total_stocks": len(all_data),
            "data_range": {
                "start": str(min(df.index[0] for df in all_data.values()).date()),
                "end": str(max(df.index[-1] for df in all_data.values()).date()),
            },
        },
        "summary": {
            "strategies_kept": len(kept),
            "strategies_killed": len(killed),
            "total_combined_pnl": round(total_all_pnl, 2),
            "best_strategy": kept[0]["name"] if kept else "None",
            "best_strategy_pnl": kept[0]["metrics"]["total_pnl"] if kept else 0,
        },
        "benchmark": nifty_benchmark,
        "strategies": all_strategy_results,
    }

    with open(RESULT_FILE, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, default=str)

    logger.info(f"  Report saved to: {os.path.abspath(RESULT_FILE)}")

    # ── Print Final Summary ──
    elapsed = time.time() - start_time
    logger.info("\n" + "=" * 70)
    logger.info("  FINAL RESULTS")
    logger.info("=" * 70)
    logger.info(f"  Strategies tested:  {len(all_strategy_results)}")
    logger.info(f"  KEPT:               {len(kept)}")
    logger.info(f"  KILLED:             {len(killed)}")
    logger.info(f"  Combined P&L:       ₹{total_all_pnl:,.0f}")
    if nifty_benchmark:
        logger.info(f"  Nifty50 CAGR:       {nifty_benchmark.get('cagr', 0):.1f}%")
    logger.info(f"  Time elapsed:       {elapsed:.0f}s ({elapsed/60:.1f} min)")
    logger.info("")

    logger.info("  TOP 10 STRATEGIES:")
    for i, s in enumerate(all_strategy_results[:10]):
        icon = "✅" if s["verdict"] == "KEEP" else "❌"
        m = s["metrics"]
        logger.info(
            f"  {i+1:2d}. {icon} {s['code']:8s} {s['name']:28s} | "
            f"Trades: {m.get('total_trades', 0):4d} | "
            f"Win: {m.get('win_rate', 0):5.1f}% | "
            f"PF: {m.get('profit_factor', 0):5.2f} | "
            f"P&L: ₹{m.get('total_pnl', 0):>10,.0f}"
        )

    logger.info("\n  BOTTOM 5 STRATEGIES:")
    for s in all_strategy_results[-5:]:
        m = s["metrics"]
        logger.info(
            f"  ❌ {s['code']:8s} {s['name']:28s} | "
            f"Trades: {m.get('total_trades', 0):4d} | "
            f"P&L: ₹{m.get('total_pnl', 0):>10,.0f}"
        )

    logger.info("=" * 70)
    logger.info(f"  Full report: {os.path.abspath(RESULT_FILE)}")
    logger.info("=" * 70)


if __name__ == "__main__":
    main()

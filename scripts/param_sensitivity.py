"""
ProfitMax — Parameter Sensitivity & Robustness Grid Analyzer
============================================================
Evaluates parameter stability (SL/TP variations: -1%, 0, +1% / -2%, 0, +2%)
to prove that a strategy's edge resides on a broad, robust PLATEAU rather than a fragile, overfit spike.
"""

import os
import sys
import json
import numpy as np
import pandas as pd
from typing import Dict, List, Tuple
from loguru import logger

# Add parent directory for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from data.pull_nse_data import download_nifty50_data, NIFTY50_SYMBOLS
from data.quality_guard import clean_all
from data.indicator_frame import compute_all_indicators
from strategies.registry import get_all_strategies
from backtest.engine import run_backtest, calculate_metrics


def run_sensitivity_analysis(target_strategy_codes: Optional[List[str]] = None, symbols_sample: int = 15):
    """
    Tests each strategy on a 3x3 grid of SL and TP offsets.
    Grid:
      SL: [base_sl - 1%, base_sl, base_sl + 1%]
      TP: [base_tp - 1.5%, base_tp, base_tp + 1.5%]
    """
    report_path = os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        "report", "output", "full_strategy_report.json"
    )
    keep_codes = []
    if os.path.exists(report_path):
        with open(report_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            keep_codes = [s["code"] for s in data.get("strategies", []) if s.get("verdict") == "KEEP"]

    if target_strategy_codes:
        keep_codes = [c for c in keep_codes if c in target_strategy_codes]

    print(f"\nEvaluating Parameter Sensitivity for {len(keep_codes)} KEEP strategies on {symbols_sample} stocks...")

    # Load and prepare sample data
    symbols = NIFTY50_SYMBOLS[:symbols_sample]
    all_data = download_nifty50_data(symbols=symbols, period="max", interval="1d")
    all_data = clean_all(all_data)
    all_data = compute_all_indicators(all_data)

    strategies = get_all_strategies()
    strategy_map = {s.code: s for s in strategies if s.code in keep_codes}

    results = {}

    for code, strat in strategy_map.items():
        base_sl = strat.sl_pct
        base_tp = strat.tp_pct

        sl_variations = [max(0.015, base_sl - 0.01), base_sl, base_sl + 0.01]
        tp_variations = [max(0.025, base_tp - 0.015), base_tp, base_tp + 0.015]

        grid_results = []
        profitable_cells = 0
        total_cells = 0

        print(f"\n--- Strategy: {code} ({strat.name}) Base SL={base_sl*100:.1f}%, TP={base_tp*100:.1f}% ---")

        for sl in sl_variations:
            for tp in tp_variations:
                total_cells += 1
                cell_trades = []

                for symbol, df in all_data.items():
                    try:
                        entries, exits = strat.generate_signals(df)
                        entries = entries.fillna(False).astype(bool)
                        exits = exits.fillna(False).astype(bool)

                        res = run_backtest(
                            df=df, entries=entries, exits=exits,
                            strategy_name=strat.name, symbol=symbol,
                            direction=strat.direction,
                            sl_pct=sl, tp_pct=tp,
                            initial_capital=100000.0,
                            fee_segment="intraday"
                        )
                        cell_trades.extend(res.trades)
                    except Exception:
                        pass

                if cell_trades:
                    m = calculate_metrics(cell_trades, 100000.0)
                    pnl = m["total_pnl"]
                    pf = m["profit_factor"]
                    wr = m["win_rate"]
                else:
                    pnl, pf, wr = 0.0, 0.0, 0.0

                is_prof = pnl > 0 and pf >= 1.0
                if is_prof:
                    profitable_cells += 1

                grid_results.append({
                    "sl_pct": round(sl, 3),
                    "tp_pct": round(tp, 3),
                    "pnl": round(pnl, 2),
                    "profit_factor": round(pf, 2),
                    "win_rate": round(wr, 2),
                    "profitable": is_prof
                })
                print(f"  SL: {sl*100:4.1f}% | TP: {tp*100:4.1f}% -> P&L: ₹{pnl:9,.0f} | PF: {pf:4.2f} | WR: {wr:4.1f}% {'[OK]' if is_prof else '[X]'}")

        plateau_ratio = profitable_cells / total_cells if total_cells > 0 else 0.0
        robust = plateau_ratio >= 0.65

        results[code] = {
            "name": strat.name,
            "base_sl": base_sl,
            "base_tp": base_tp,
            "plateau_ratio": round(plateau_ratio, 2),
            "robust_plateau": robust,
            "grid": grid_results
        }
        status_str = "ROBUST PLATEAU" if robust else "FRAGILE / NARROW"
        print(f"  Result: {profitable_cells}/{total_cells} profitable ({plateau_ratio*100:.0f}%) -> {status_str}")

    out_file = os.path.join(os.path.dirname(os.path.dirname(__file__)), "report", "output", "sensitivity_results.json")
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    print(f"\nSaved Sensitivity Report to: {out_file}")
    return results


if __name__ == "__main__":
    run_sensitivity_analysis()

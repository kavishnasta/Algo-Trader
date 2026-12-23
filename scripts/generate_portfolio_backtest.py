"""
Generate initial latest_portfolio_backtest.json for the dashboard.
Runs portfolio backtester using 14 KEEP strategies over 1 year historical window.
"""
import sys
import os
import json
import pandas as pd
import yfinance as yf
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from data.pull_nse_data import download_nifty50_data, NIFTY50_SYMBOLS
from data.quality_guard import clean_all
from data.indicator_frame import compute_all_indicators
from backtest.portfolio_backtester import run_portfolio_backtest

print("=== GENERATING LATEST PORTFOLIO BACKTEST ===")

# 1. Load strategy report to get KEEP strategy codes
with open("report/output/full_strategy_report.json", "r", encoding="utf-8") as f:
    rep = json.load(f)

keep_codes = [s.get("code") for s in rep.get("strategies", []) if s.get("verdict") == "KEEP"]
print(f"Target KEEP strategy codes ({len(keep_codes)}): {keep_codes}")

# 2. Download Nifty 50 data
symbols = NIFTY50_SYMBOLS[:21]
print(f"Downloading 1-year data for {len(symbols)} symbols...")
all_data = download_nifty50_data(symbols=symbols, period="1y")
all_data = clean_all(all_data)
all_data = compute_all_indicators(all_data)

# 3. Benchmark Nifty 50
print("Downloading Nifty 50 benchmark...")
nifty = yf.download("^NSEI", period="1y", auto_adjust=True, progress=False)
if isinstance(nifty.columns, pd.MultiIndex):
    nifty.columns = nifty.columns.get_level_values(0)

# 4. Run Portfolio Backtest
print("Running portfolio backtest...")
result = run_portfolio_backtest(
    all_data=all_data,
    nifty_data=nifty,
    initial_capital=1000000.0,
    max_positions=5,
    risk_per_trade=0.01,
    regime_filter=True,
    ml_gate_threshold=0.55,
    fee_segment="intraday",
    strategy_codes=keep_codes,
)

# 5. Format and save to report/output/latest_portfolio_backtest.json
output = {
    "trades": result.trades,
    "equity_curve": result.equity_curve,
    "metrics": result.metrics,
    "monthly_returns": result.monthly_returns,
    "per_strategy": result.per_strategy,
    "regime_performance": result.regime_performance,
    "benchmark_metrics": result.benchmark_metrics,
    "config": result.config,
    "timestamp": datetime.now().isoformat(),
}

result_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "report", "output")
os.makedirs(result_dir, exist_ok=True)
result_file = os.path.join(result_dir, "latest_portfolio_backtest.json")

with open(result_file, "w") as f:
    json.dump(output, f, indent=2, default=str)

print(f"SUCCESS: Portfolio backtest generated and saved to {result_file}")
print(f"  Total Trades: {result.metrics.get('total_trades', 0)}")
print(f"  Win Rate: {result.metrics.get('win_rate', 0):.1f}%")
print(f"  Total PnL: ₹{result.metrics.get('total_pnl', 0):,.0f}")
print(f"  Max Drawdown: {result.metrics.get('max_drawdown_pct', 0):.1f}%")

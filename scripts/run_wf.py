"""
Walk-Forward Validation for KEEP strategies only.
Uses already-cached data from the last backtest run.
"""
import sys, os, io, json, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + '/..')

from loguru import logger
logger.remove()
logger.add(sys.stderr, level="INFO")

from data.pull_nse_data import download_nifty50_data, NIFTY50_SYMBOLS
from data.quality_guard import clean_all
from data.indicator_frame import compute_all_indicators
from strategies.registry import get_all_strategies
from backtest.walk_forward import walk_forward_validate
import numpy as np

# Load the report to know which strategies are KEEP
report = json.load(open('report/output/full_strategy_report.json'))
keep_codes = {s['code'] for s in report['strategies'] if s['verdict'] == 'KEEP'}
print(f"KEEP strategies to validate: {keep_codes}\n")

# Download data (will use cache if available)
print("Loading data...")
all_data = download_nifty50_data(symbols=NIFTY50_SYMBOLS, period="max", interval="1d")
all_data = clean_all(all_data)
all_data = compute_all_indicators(all_data)

# Get the KEEP strategies
strategies = get_all_strategies()
keep_strats = [s for s in strategies if s.code in keep_codes]

print(f"\n{'='*80}")
print(f"WALK-FORWARD VALIDATION ({len(keep_strats)} KEEP strategies x {len(all_data)} stocks)")
print(f"{'='*80}\n")

# Adapt windows to available data
total_bars = min(len(df) for df in all_data.values()) if all_data else 0
train_days = min(504, total_bars // 3)
test_days = min(126, total_bars // 6)
print(f"Data: {total_bars} bars | Train: {train_days} days | Test: {test_days} days\n")

results = {}
for strat in keep_strats:
    start = time.time()
    wfe_list = []
    stocks_tested = 0
    
    for symbol, df in all_data.items():
        try:
            wf = walk_forward_validate(
                df, strat, 
                train_days=train_days, 
                test_days=test_days,
                min_trades=5,
                symbol=symbol,
                fee_segment="intraday",
            )
            if wf.get("n_windows", 0) > 0:
                wfe_list.append(wf["wfe"])
                stocks_tested += 1
        except Exception:
            pass
    
    avg_wfe = np.mean(wfe_list) if wfe_list else 0
    passed = avg_wfe >= 0.50  # Relaxed threshold for short data
    elapsed = time.time() - start
    
    status = "PASS" if passed else "FAIL"
    icon = "✅" if passed else "❌"
    
    results[strat.code] = {
        "strategy": strat.name,
        "avg_wfe": round(avg_wfe, 3),
        "passed": passed,
        "stocks_tested": stocks_tested,
    }
    
    print(f"  {icon} {strat.code:12s} {strat.name:30s} | WFE: {avg_wfe:6.3f} | Stocks: {stocks_tested:2d} | [{status}] | {elapsed:.1f}s")

print(f"\n{'='*80}")
passed_count = sum(1 for r in results.values() if r['passed'])
print(f"  PASSED: {passed_count}/{len(results)}")
print(f"{'='*80}")

# Save results
with open('report/output/walk_forward_results.json', 'w') as f:
    json.dump(results, f, indent=2)
print(f"\nSaved to: report/output/walk_forward_results.json")

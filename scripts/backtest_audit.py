import json

with open('report/output/full_strategy_report.json', 'r', encoding='utf-8') as f:
    d = json.load(f)

config = d.get('config', {})
print("BACKTEST REPORT AUDIT")
print(f"  Capital: {config.get('capital', '?')}")
print(f"  Period: {config.get('period', '?')}")
print(f"  Fee Model: {config.get('fee_model', '?')}")
print(f"  Slippage: {config.get('slippage_bps', '?')} bps")
print(f"  Data Interval: {config.get('interval', '?')}")
print(f"  Walk Forward Splits: {config.get('wf_splits', '?')}")

strategies = d.get('strategies', [])
keep_strats = [s for s in strategies if s.get('verdict') == 'KEEP']
kill_strats = [s for s in strategies if s.get('verdict') == 'KILL']

total_keep_pnl = sum(s.get('metrics', {}).get('total_pnl', 0) for s in keep_strats)
total_all_pnl = sum(s.get('metrics', {}).get('total_pnl', 0) for s in strategies)

print(f"\n  Total strategies: {len(strategies)}")
print(f"  KEEP: {len(keep_strats)} (PnL: {total_keep_pnl:,.0f})")
print(f"  KILL: {len(kill_strats)}")
print(f"  Total all PnL: {total_all_pnl:,.0f}")

print(f"\nKEEP STRATEGIES BREAKDOWN:")
for s in sorted(keep_strats, key=lambda x: x.get('metrics', {}).get('total_pnl', 0), reverse=True):
    m = s.get('metrics', {})
    total_trades = m.get('total_trades', 0)
    win_rate = m.get('win_rate', 0)
    pnl = m.get('total_pnl', 0)
    pf = m.get('profit_factor', 0)
    fees = m.get('total_fees', 0)
    sharpe = m.get('avg_sharpe', 0)
    pnl_per_trade = pnl / total_trades if total_trades > 0 else 0
    print(f"  {s['name']:<35} PnL={pnl:>10,.0f}  Trades={total_trades:>5}  WR={win_rate:>5.1f}%  PF={pf:>5.2f}  Fees={fees:>8,.0f}  PnL/trade={pnl_per_trade:>7,.0f}  Sharpe={sharpe:.2f}")

# Check if PnL numbers are realistic
print(f"\nREALISM CHECK:")
capital = config.get('capital', 1000000)
years = 5  # approximate
annual_return = (total_keep_pnl / capital) / years * 100
print(f"  Capital: {capital:,.0f}")
print(f"  Total KEEP PnL: {total_keep_pnl:,.0f}")
print(f"  Annual return (approx {years}y): {annual_return:.1f}%")
print(f"  This is {'REALISTIC' if annual_return < 30 else 'SUSPICIOUS - needs review'} for Indian equity strategies")

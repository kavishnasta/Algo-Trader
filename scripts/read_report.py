import json

r = json.load(open('report/output/full_strategy_report.json'))
print("Generated:", r.get('generated_at', '?'))
print("Strategies:", r['config']['total_strategies'])
print("KEPT:", r['summary']['strategies_kept'])
print("KILLED:", r['summary']['strategies_killed'])
print("Total PnL:", r['summary']['total_combined_pnl'])
print()
print(f"{'Code':10s} {'Name':30s} {'Trades':>6s} {'WR%':>6s} {'PF':>6s} {'PnL':>12s} {'SL%':>5s} {'TP%':>5s} {'Verdict'}")
print("-" * 90)
for s in r['strategies']:
    m = s['metrics']
    print(f"{s['code']:10s} {s['name']:30s} {m.get('total_trades',0):6d} {m.get('win_rate',0):5.1f}% {m.get('profit_factor',0):5.2f} {m.get('total_pnl',0):>12,.0f} {s.get('sl_pct',0)*100:4.1f}% {s.get('tp_pct',0)*100:4.1f}% [{s['verdict']}]")

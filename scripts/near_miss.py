import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
import json

r = json.load(open('report/output/full_strategy_report.json'))

# Focus on the "near-miss" strategies (KILL but close to profitable)
print("=== NEAR-MISS STRATEGIES (close to KEEP) ===\n")
for s in r['strategies']:
    m = s['metrics']
    if s['verdict'] == 'KILL' and m.get('total_trades', 0) >= 20:
        pf = m.get('profit_factor', 0)
        pnl = m.get('total_pnl', 0)
        wr = m.get('win_rate', 0)
        trades = m.get('total_trades', 0)
        sl_exits = m.get('sl_exits', 0)
        tp_exits = m.get('tp_exits', 0)
        sig_exits = m.get('signal_exits', 0)
        avg_bars = m.get('avg_bars_held', 0)
        reason = s.get('verdict_reason', '')
        
        # Only show strategies with PF > 0.85 (close to breakeven)
        if pf >= 0.85:
            print(f"{s['code']:12s} {s['name']:30s}")
            print(f"  Trades: {trades:5d} | WR: {wr:5.1f}% | PF: {pf:5.2f} | PnL: {pnl:>12,.0f}")
            print(f"  SL exits: {sl_exits} | TP exits: {tp_exits} | Signal exits: {sig_exits} | Avg bars: {avg_bars:.0f}")
            print(f"  SL%: {s.get('sl_pct',0)*100:.1f}% | TP%: {s.get('tp_pct',0)*100:.1f}%")
            print(f"  Direction: {s.get('direction','?')} | Reason: {reason}")
            print()

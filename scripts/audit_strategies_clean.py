import sys
import os
import json

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from execution.strategy_state import strategy_state
from strategies.registry import get_all_strategies
from risk.trade_journal import TradeJournal

all_strats = get_all_strategies()
states = strategy_state.get_all()
journal = TradeJournal()
open_trades = journal.get_open_trades()

print("=== STRATEGY AUDIT SUMMARY ===")
print(f"Total Registered Strategies: {len(all_strats)}")
enabled_count = sum(1 for v in states.values() if v.get('enabled', True))
print(f"Enabled in Strategy Lab: {enabled_count}/{len(all_strats)}")

with open('report/output/full_strategy_report.json', 'r', encoding='utf-8') as f:
    d = json.load(f)
keep_names = set(s['name'] for s in d.get('strategies', []) if s.get('verdict') == 'KEEP')

print("\n--- ALL 14 ENABLED KEEP STRATEGIES ---")
for name in sorted(keep_names):
    is_enabled = states.get(name, {}).get('enabled', True)
    alloc = states.get(name, {}).get('allocation', 100000)
    print(f"  [KEEP] {name:<35} | Enabled: {is_enabled} | Allocation: INR {alloc:,.0f}")

print("\n--- CURRENT OPEN POSITIONS AUDIT ---")
if open_trades is not None and not open_trades.empty:
    for _, row in open_trades.iterrows():
        strat = row['strategy']
        is_keep = strat in keep_names
        is_enabled = states.get(strat, {}).get('enabled', True)
        print(f"  Symbol: {row['symbol']:<12} | Strategy: {strat:<32} | Part of 14 KEEP? {'YES' if is_keep else 'NO'} | Enabled in Engine? {'YES' if is_enabled else 'NO'}")

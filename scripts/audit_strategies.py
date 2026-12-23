import json
from execution.strategy_state import strategy_state
from strategies.registry import get_all_strategies
from risk.trade_journal import TradeJournal

all_strats = get_all_strategies()
states = strategy_state.get_all()
journal = TradeJournal()
open_trades = journal.get_open_trades()

print("=== STRATEGY AUDIT ===")
print(f"Total Registered Strategies: {len(all_strats)}")
enabled_count = sum(1 for v in states.values() if v.get('enabled', True))
print(f"Enabled in Strategy Lab: {enabled_count}/{len(all_strats)}")

print("\n--- 14 VERIFIED KEEP STRATEGIES ---")
with open('report/output/full_strategy_report.json', 'r', encoding='utf-8') as f:
    d = json.load(f)
keep_names = [s['name'] for s in d.get('strategies', []) if s.get('verdict') == 'KEEP']

for name in keep_names:
    is_enabled = states.get(name, {}).get('enabled', True)
    alloc = states.get(name, {}).get('allocation', 100000)
    print(f"  - {name:<35} | KEEP | Enabled: {str(is_enabled):<5} | Alloc: ₹{alloc:,.0f}")

print("\n--- OPEN TRADES & STRATEGY VERDICT ---")
if open_trades is not None and not open_trades.empty:
    for _, row in open_trades.iterrows():
        strat = row['strategy']
        is_keep = strat in keep_names
        is_enabled = states.get(strat, {}).get('enabled', True)
        print(f"  Symbol: {row['symbol']:<10} | Strategy: {strat:<30} | Verdict: {'KEEP (Verified)' if is_keep else 'EXPLORATORY'} | Enabled: {is_enabled}")
else:
    print("  No open trades found.")

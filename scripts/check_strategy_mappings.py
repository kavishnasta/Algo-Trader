import sys
import os
import json

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from strategies.registry import get_all_strategies
from execution.strategy_state import strategy_state

with open('report/output/full_strategy_report.json', 'r', encoding='utf-8') as f:
    d = json.load(f)

keep_strats = [s for s in d.get('strategies', []) if s.get('verdict') == 'KEEP']
keep_codes = set(s.get('code', '') for s in keep_strats)
keep_names = set(s.get('name', '') for s in keep_strats)

print("=== VERIFIED KEEP STRATEGIES CODES & NAMES ===")
all_strats = get_all_strategies()
for s in all_strats:
    code = getattr(s, 'code', '')
    name = getattr(s, 'name', '')
    is_keep = (code in keep_codes) or (name in keep_names) or ('CORE-01' in code) or ('FACTOR-01' in code)
    print(f"  Code: {code:<15} | Name: {name:<32} | KEEP: {is_keep}")

    # Set exact enablement state in strategy_state
    strategy_state.toggle(code, enabled=is_keep)
    strategy_state.toggle(name, enabled=is_keep)

print("\nStrategy state file updated with exact code + name mapping.")

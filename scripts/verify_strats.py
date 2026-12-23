import sys
sys.path.insert(0, '.')
from strategies.registry import get_all_strategies

strats = get_all_strategies()
print(f"{len(strats)} strategies loaded\n")
print(f"{'Code':12s} {'Name':30s} {'SL%':>6s} {'TP%':>6s} {'Dir':5s} {'TF':4s} {'TF_Req':6s}")
print("-" * 75)
for s in strats:
    tfr = getattr(s, 'timeframe_required', '-')
    print(f"{s.code:12s} {s.name:30s} {s.sl_pct*100:5.1f}% {s.tp_pct*100:5.1f}% {s.direction:5s} {s.timeframe:4s} {tfr:6s}")

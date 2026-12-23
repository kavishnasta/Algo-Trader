"""
When does the OHLC integrity fail? Time-profile the bad bars.
If failure is confined to old history, recent daily data may be a stopgap for a
minute-data study; if it is uniform, only a purpose-built vendor feed will do.
"""
import os, sys, warnings
warnings.filterwarnings("ignore")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import pandas as pd
from intraday_feasibility import load_ohlcv

O, H, L, C, V = load_ohlcv()
bad_open = ~((O >= L * 0.999) & (O <= H * 1.001))          # True where Open outside [L,H]
degen = (H <= L)                                            # High <= Low: impossible bar
hl_missing = H.isna() | L.isna() | (H == 0) | (L == 0)

print("=" * 80)
print("INTEGRITY FAILURE — TIME PROFILE")
print("=" * 80)
print(f"  {'year':6s}{'bars':>8s}{'bad Open%':>11s}{'H<=L %':>9s}{'H/L miss%':>11s}")
years = sorted(set(O.index.year))
for y in years:
    m = O.index.year == y
    n = int(O[m].notna().sum().sum())
    if n == 0:
        continue
    bo = float(bad_open[m].sum().sum()) / n * 100
    dg = float(degen[m].sum().sum()) / max(1, int(H[m].notna().sum().sum())) * 100
    hm = float(hl_missing[m].sum().sum()) / max(1, int(O[m].shape[0] * O.shape[1])) * 100
    flag = "  <-- clean" if bo < 2 else ("  <-- BROKEN" if bo > 15 else "")
    print(f"  {y:<6d}{n:>8d}{bo:>10.1f}%{dg:>8.1f}%{hm:>10.1f}%{flag}")

# Is Close-to-Close (what proven_momentum uses) affected? It never touches H/L/O.
print("\n  Close-to-Close return series (used by the positional system) is independent")
print("  of the High/Low/Open corruption above — it only reads Close.")
print("=" * 80)

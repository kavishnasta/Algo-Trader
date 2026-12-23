"""
Does the overnight>>intraday artifact survive in the CLEAN recent window (2021+)?
If it vanishes -> it was old-data corruption. If it persists even in clean data
+ the unadjusted index -> a persistent Open-price-basis issue (still untradable).
"""
import os, sys, warnings
warnings.filterwarnings("ignore")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import pandas as pd
from intraday_feasibility import load_ohlcv, HIST
TD = 252

O, H, L, C, V = load_ohlcv()
overnight = (O / C.shift(1) - 1.0).clip(-0.5, 0.5)
intraday = (C / O - 1.0).clip(-0.5, 0.5)
elig = (C.shift(1) >= 20) & (V.shift(1).fillna(0) > 0) & O.notna() & C.notna()

def ann_sh(s):
    s = s.dropna()
    if len(s) < 30 or s.std() == 0:
        return 0.0, 0.0
    return s.mean() * TD, (s.mean() * TD) / (s.std() * np.sqrt(TD))

print("=" * 84)
print("OVERNIGHT vs INTRADAY across CLEAN vs FULL windows (equal-weight universe)")
print("=" * 84)
print(f"  {'window':12s}{'ON ann':>9s}{'ON Sh':>8s}{'ID ann':>9s}{'ID Sh':>8s}")
for lbl, start in [("full", "1996"), ("2010+", "2010"), ("2015+", "2015"),
                   ("2021+", "2021"), ("2024+", "2024")]:
    m = O.index.year >= int(start)
    on = overnight[m].where(elig[m]).mean(axis=1)
    idr = intraday[m].where(elig[m]).mean(axis=1)
    ona, ons = ann_sh(on); ida, ids = ann_sh(idr)
    print(f"  {lbl:12s}{ona*100:8.1f}%{ons:8.2f}{ida*100:8.1f}%{ids:8.2f}")

print("\n  INDEX ^NSEI (unadjusted level) — same windows:")
d = pd.read_parquet(os.path.join(HIST, "^NSEI.parquet"))
i_on = (d["Open"] / d["Close"].shift(1) - 1.0).clip(-0.5, 0.5)
i_id = (d["Close"] / d["Open"] - 1.0).clip(-0.5, 0.5)
for lbl, start in [("full", "1996"), ("2015+", "2015"), ("2021+", "2021"), ("2024+", "2024")]:
    m = d.index.year >= int(start)
    ona, ons = ann_sh(i_on[m]); ida, ids = ann_sh(i_id[m])
    print(f"  {lbl:12s}{ona*100:8.1f}%{ons:8.2f}{ida*100:8.1f}%{ids:8.2f}")
print("=" * 84)

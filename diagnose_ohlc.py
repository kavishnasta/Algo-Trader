"""
Data-integrity diagnostic for the intraday decomposition.
Before trusting overnight Sharpe 3.44 / gap-fade 5.03, prove the OHLC is clean.

Key logic:
  - Same-day intraday C/O is IMMUNE to split/div adjustment (same factor cancels).
  - Overnight O_t/C_{t-1} CROSSES an adjustment boundary -> sensitive to bad adj.
  - The index (^NSEI) level is NOT split/div adjusted, so it is a clean control.
"""
import os, sys, warnings
warnings.filterwarnings("ignore")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import pandas as pd
from intraday_feasibility import load_ohlcv, HIST

O, H, L, C, V = load_ohlcv()

print("=" * 90)
print("OHLC INTEGRITY DIAGNOSTIC")
print("=" * 90)

# 1. Is Open inside the same-day [Low, High]? (internal consistency, adj-immune)
inside = (O >= L * 0.999) & (O <= H * 1.001)
frac_bad = 1.0 - float(inside.stack().mean())
print(f"\n1. Open OUTSIDE same-day [Low,High]: {frac_bad*100:.2f}% of bars "
      f"(should be ~0% for clean OHLC)")
closed_inside = (C >= L * 0.999) & (C <= H * 1.001)
print(f"   Close OUTSIDE same-day [Low,High]: {(1-float(closed_inside.stack().mean()))*100:.2f}%")

# 2. Stale/synthetic open: Open == prior Close exactly
stale = (O == C.shift(1))
print(f"\n2. Open == prior Close EXACTLY (synthetic gap=0): {float(stale.stack().mean())*100:.2f}% of bars")

# 3. Overnight clip-bound hits (fat tails from split mis-adjustment)
overnight = (O / C.shift(1) - 1.0)
intraday = (C / O - 1.0)
print(f"\n3. |overnight| >= 49.9% (clip bound, likely split artifact): "
      f"{float((overnight.abs() >= 0.499).stack().mean())*100:.3f}% of bars")
print(f"   |overnight| >= 20%: {float((overnight.abs() >= 0.20).stack().mean())*100:.3f}%   "
      f"|intraday| >= 20%: {float((intraday.abs() >= 0.20).stack().mean())*100:.3f}%")

# 4. Per-stock annualised overnight vs intraday drift — systematic or concentrated?
on_ann = (overnight.clip(-0.5, 0.5).mean() * 252).describe()
id_ann = (intraday.clip(-0.5, 0.5).mean() * 252).describe()
frac_pos_on = float((overnight.clip(-0.5, 0.5).mean() > 0).mean())
frac_neg_id = float((intraday.clip(-0.5, 0.5).mean() < 0).mean())
print(f"\n4. Per-stock annualised OVERNIGHT drift:  median {on_ann['50%']*100:6.1f}%  "
      f"[{on_ann['min']*100:.0f}%, {on_ann['max']*100:.0f}%]   +ve in {frac_pos_on*100:.0f}% of names")
print(f"   Per-stock annualised INTRADAY  drift:  median {id_ann['50%']*100:6.1f}%  "
      f"[{id_ann['min']*100:.0f}%, {id_ann['max']*100:.0f}%]   -ve in {frac_neg_id*100:.0f}% of names")
print("   (systematic across ~all names => structural/adjustment; concentrated => a few bad tickers)")

# 5. INDEX control: ^NSEI level is NOT split/div adjusted -> clean overnight/intraday
print(f"\n5. INDEX CONTROL (index levels are unadjusted -> overnight is trustworthy):")
for ix in ["^NSEI", "^CRSLDX", "^NSEBANK"]:
    f = os.path.join(HIST, ix + ".parquet")
    if not os.path.exists(f):
        continue
    df = pd.read_parquet(f)
    if not {"Open", "Close"}.issubset(df.columns):
        continue
    on = (df["Open"] / df["Close"].shift(1) - 1.0).clip(-0.5, 0.5)
    idr = (df["Close"] / df["Open"] - 1.0).clip(-0.5, 0.5)
    def sh(s):
        return (s.mean() * 252) / (s.std() * np.sqrt(252)) if s.std() > 0 else 0.0
    print(f"   {ix:10s} overnight ann {on.mean()*252*100:7.1f}% (Sh {sh(on):5.2f})   "
          f"intraday ann {idr.mean()*252*100:7.1f}% (Sh {sh(idr):5.2f})   n={on.notna().sum()}")

# 6. Worst offenders: names with the most extreme overnight drift
worst = (overnight.clip(-0.5, 0.5).mean() * 252).sort_values(ascending=False)
print(f"\n6. Top 5 overnight-drift names: " +
      ", ".join(f"{k} {v*100:.0f}%" for k, v in worst.head(5).items()))
print(f"   Bottom 5 overnight-drift names: " +
      ", ".join(f"{k} {v*100:.0f}%" for k, v in worst.tail(5).items()))
print("=" * 90)

"""
Overlay isolation + robustness — is the edge the OVERLAY or the SELECTION?
==========================================================================
The sleeve research showed the vol-target + regime overlay lifts the combo to
Sharpe 1.33 / MaxDD -23%. Skeptic's question: does that overlay do the same
thing to plain buy-and-hold? If yes, selection adds nothing and the honest
system is "index + overlay". Also: is the overlay knife-edge on its params?

Run:  python overlay_test.py
"""
import os, sys, warnings
warnings.filterwarnings("ignore")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import pandas as pd
from proven_momentum import (load_universe, clean_returns, simulate, select_all_equal,
                             stats, TRADING_DAYS, COST_PER_SIDE)

def overlay(r, target=0.13, vt=60, rw=200, cap=1.5, lo=0.35, charge_cost=True):
    """Causal vol-target + own-curve 200d regime de-gear applied to a daily series.
    charge_cost: also debit COST_PER_SIDE on the DAILY change in exposure
    (vol-target rescaling + regime flips are real turnover), so the number is net."""
    rv = r.rolling(vt).std().shift(1) * np.sqrt(TRADING_DAYS)
    scale = (target / rv).clip(upper=cap).fillna(0.0)
    curve = (1.0 + r).cumprod()
    trend = curve.rolling(rw).mean()
    reg = (curve >= trend).astype(float)
    gross = (reg + (1 - reg) * lo).shift(1).fillna(lo)
    expo = scale * gross
    out = r * expo
    if charge_cost:
        out = out - expo.diff().abs().fillna(0.0) * COST_PER_SIDE
    return out

def line(tag, st):
    print(f"  {tag:34s} CAGR {st['cagr']*100:6.2f}%  Sharpe {st['sharpe']:5.2f}  "
          f"MaxDD {st['max_dd']*100:6.1f}%  Sortino {st['sortino']:5.2f}")

def main():
    px = load_universe()
    rets, _ = clean_returns(px)
    ew, _, _, _ = simulate(px, rets, select_all_equal, n_hold=0, vol_weight=False, min_universe=20)
    ew = ew[(ew != 0).cumsum() > 0]                       # trim leading zeros
    nse = pd.read_parquet("data/history/^NSEI.parquet")["Close"].pct_change().dropna()
    nse = nse.reindex(ew.index).dropna()                  # align to universe window

    print("=" * 92)
    print("OVERLAY ISOLATION — does vol-target + regime help plain buy-and-hold too?")
    print("=" * 92)
    line("EW buy&hold (raw)", stats(ew))
    line("EW buy&hold + OVERLAY (net)", stats(overlay(ew)))
    line("EW buy&hold + OVERLAY (gross, no rescale cost)", stats(overlay(ew, charge_cost=False)))
    line("Nifty buy&hold (raw, 2007+)", stats(nse))
    line("Nifty buy&hold + OVERLAY (net)", stats(overlay(nse)))
    print("\n  Compare to sleeve-combo + overlay from sleeve_research.py: Sharpe 1.33, MaxDD -23.0%")
    print("  If EW+overlay is close to that, the SELECTION layer adds little and the")
    print("  honest system is: broad basket / index + volatility-target + trend regime.")

    # ── Robustness: is the overlay knife-edge on target / vt / regime window? ──
    print("\n" + "=" * 92)
    print("OVERLAY ROBUSTNESS on EW — full grid, best cell NOT cherry-picked")
    print("=" * 92)
    print(f"  {'target':>7s}{'vt':>5s}{'rw':>5s}{'CAGR':>9s}{'Sharpe':>9s}{'MaxDD':>9s}")
    shs, dds = [], []
    for target in (0.10, 0.13, 0.16):
        for vt in (40, 60, 120):
            for rw in (150, 200, 250):
                st = stats(overlay(ew, target=target, vt=vt, rw=rw))
                shs.append(st["sharpe"]); dds.append(st["max_dd"])
                print(f"  {target:7.2f}{vt:5d}{rw:5d}{st['cagr']*100:8.2f}%"
                      f"{st['sharpe']:9.2f}{st['max_dd']*100:8.1f}%")
    shs = np.array(shs); dds = np.array(dds)
    print(f"\n  Across all {len(shs)} configs: Sharpe min {shs.min():.2f} / median "
          f"{np.median(shs):.2f} / max {shs.max():.2f}")
    print(f"                          MaxDD worst {dds.min()*100:.1f}% / median "
          f"{np.median(dds)*100:.1f}% / best {dds.max()*100:.1f}%")
    print(f"  Raw EW for reference: Sharpe {stats(ew)['sharpe']:.2f}, MaxDD {stats(ew)['max_dd']*100:.1f}%")
    print("  A tight band => the overlay is a robust risk transform, not a fitted parameter.")

if __name__ == "__main__":
    main()

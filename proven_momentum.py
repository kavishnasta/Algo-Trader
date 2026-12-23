"""
ProfitMax — Proven Edge #1: Cross-Sectional Momentum (India)
============================================================
This is NOT another backtest of a made-up pattern. This is the single most
replicated anomaly in the academic literature, implemented on 30 years of real
Indian equity data, with real Indian costs, and no fitted parameters.

Evidence base
-------------
  Jegadeesh & Titman (1993) JF        — original 12-1 cross-sectional momentum
  Asness/Moskowitz/Pedersen (2013) JF — 4 asset classes, 8 markets
  Geczy & Samonov (2016)              — 215 years of data
  George & Hwang (2004) JF            — 52-week-high proximity
  Moreira & Muir (2017) JF            — volatility scaling raises Sharpe
  India: momentum (WML) is the strongest documented local factor.

Design rules that make this honest
----------------------------------
  1. NO PARAMETER FITTING. Lookbacks (12-1, 252d high, 200d trend) are taken
     from the published papers, not chosen by searching this dataset.
  2. NO LOOK-AHEAD. Ranking uses data up to and including the rebalance date;
     positions are held from the NEXT bar. Eligibility requires history to
     already exist at that date.
  3. SURVIVORSHIP CORRECTED. The universe includes 35 former index constituents
     (delisted / removed names). A symbol is only tradable on dates where it
     actually has price data.
  4. REAL COSTS. Delivery-segment STT dominates: ~16 bps per side including
     slippage. Charged on measured turnover, not assumed.
  5. BENCHMARKED. Reported against equal-weight buy-and-hold of the SAME
     universe, which isolates selection skill from market beta.
  6. ROBUSTNESS, NOT OPTIMISATION. We report a grid of N and lookback to show
     the result is not knife-edge — we do not pick the best cell and quote it.

Run:  python proven_momentum.py
"""
import os, sys, io, json, warnings
warnings.filterwarnings("ignore")
if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np
import pandas as pd

HIST = os.path.join("data", "history")
OUT = os.path.join("report", "output", "proven_momentum.json")

# ── Costs (delivery segment, per side, incl. slippage) ──
# STT 0.1% both sides dominates. Brokerage ~0, exchange ~0.003%, stamp 0.003%
# (buy only), GST on the small components, slippage ~5bps for Nifty-scale names.
COST_PER_SIDE = 0.0016          # 16 bps
TRADING_DAYS = 252

# ── Published parameters. Do not tune these. ──
MOM_LOOKBACK = 252              # 12 months
MOM_SKIP = 21                   # skip most recent month (short-term reversal)
HI52_WINDOW = 252
VOL_WINDOW = 60
TREND_WINDOW = 200              # regime filter on the equal-weight index
MIN_HISTORY = 252               # a name must have 1y of data to be rankable
N_HOLD = 10                     # top-decile of an ~85 name universe
MIN_PRICE = 20.0


def load_universe() -> pd.DataFrame:
    """Wide Close matrix: rows=dates, cols=symbols. NaN = not listed/no data."""
    files = [f for f in os.listdir(HIST) if f.endswith(".parquet")]
    series = {}
    for f in files:
        sym = f[:-8]
        if sym.startswith("^"):
            continue                       # indices handled separately
        try:
            df = pd.read_parquet(os.path.join(HIST, f))
            if df is None or df.empty or "Close" not in df.columns:
                continue
            s = df["Close"].astype(float)
            s = s[~s.index.duplicated(keep="last")].sort_index()
            series[sym] = s
        except Exception:
            continue
    px = pd.DataFrame(series).sort_index()
    px.index = pd.to_datetime(px.index)
    return px


def month_end_dates(idx: pd.DatetimeIndex) -> list:
    """Last available trading day of each month."""
    s = pd.Series(np.arange(len(idx)), index=idx)
    return list(s.groupby([idx.year, idx.month]).last().values)


# Daily moves beyond this are data errors, not prices (a real 60% single-day
# move in a listed Indian large/mid cap does not happen — circuit limits are 20%).
# We clip and COUNT them so the guard is visible, never silent.
RET_CLIP = 0.50


def clean_returns(px: pd.DataFrame) -> tuple:
    raw = px.pct_change()
    n_bad = int(((raw.abs() > RET_CLIP) & raw.notna()).sum().sum())
    return raw.clip(-RET_CLIP, RET_CLIP), n_bad


def eligible_at(px: pd.DataFrame, t: int) -> pd.Series:
    """
    Tradable names as of bar t, using ONLY data at or before t.
    Fixed 252-bar history window — deliberately independent of the momentum
    lookback, so changing the lookback cannot silently empty the universe.
    """
    hist = px.iloc[max(0, t - 252): t + 1]
    return (hist.notna().sum() >= MIN_HISTORY) & (px.iloc[t] >= MIN_PRICE) & px.iloc[t].notna()


def simulate(px: pd.DataFrame, rets: pd.DataFrame, select_fn, n_hold: int,
             vol_weight: bool, regime_curve=None, regime_trend=None,
             min_universe: int = 20) -> tuple:
    """
    Run one monthly-rebalanced long-only strategy defined by `select_fn`.
    Momentum and the equal-weight benchmark both go through THIS function, so
    they get identical rebalance cadence, identical eligibility and identical
    costs. That is what makes the comparison fair.
    Returns (net_ret, turnover_series, picks_log).
    """
    idx = px.index
    weights = pd.DataFrame(0.0, index=idx, columns=px.columns)
    rb = [i for i in month_end_dates(idx) if i >= 252 + MOM_SKIP + 5]
    picks_log = []

    for k, t in enumerate(rb):
        elig = eligible_at(px, t)
        # min_universe is explicit, NOT derived from n_hold: the benchmark holds
        # every eligible name, so an n_hold-derived floor would gate it out.
        if elig.sum() < min_universe:
            continue
        sel = select_fn(px, rets, t, elig, n_hold)
        if sel is None or len(sel) == 0:
            continue

        if vol_weight:
            vol = rets.iloc[t - VOL_WINDOW: t + 1][sel].std()
            iv = (1.0 / vol.replace(0, np.nan)).fillna(0.0)
            w = iv / iv.sum() if iv.sum() > 0 else pd.Series(1.0 / len(sel), index=sel)
        else:
            w = pd.Series(1.0 / len(sel), index=sel)

        gross = 1.0
        if regime_curve is not None and not np.isnan(regime_trend.iloc[t]):
            gross = 1.0 if regime_curve.iloc[t] >= regime_trend.iloc[t] else 0.35
        w = w * gross

        end = rb[k + 1] if k + 1 < len(rb) else len(idx) - 1
        block = weights.iloc[t + 1: end + 1]
        for s_ in sel:
            block.iloc[:, weights.columns.get_loc(s_)] = w[s_]
        picks_log.append({"date": str(idx[t])[:10], "gross": round(gross, 2),
                          "n": len(sel), "picks": list(sel)[:10]})

    port_ret = (weights.shift(1) * rets).sum(axis=1).fillna(0.0)
    turnover = weights.diff().abs().sum(axis=1).fillna(0.0)
    return port_ret - turnover * COST_PER_SIDE, turnover, picks_log, port_ret


def select_momentum(px, rets, t, elig, n_hold):
    """12-1 momentum + 52-week-high proximity, z-scored and summed."""
    lb = px.attrs.get("mom_lookback", MOM_LOOKBACK)
    mom = (px.iloc[t - MOM_SKIP] / px.iloc[t - lb]) - 1.0
    prox = px.iloc[t] / px.iloc[t - HI52_WINDOW: t + 1].max()
    cand = pd.DataFrame({"mom": mom, "prox": prox})[elig].dropna()
    if len(cand) < n_hold:
        return None
    z = lambda s: (s - s.mean()) / (s.std() + 1e-12)
    cand["score"] = z(cand["mom"]) + z(cand["prox"])
    return cand.nlargest(n_hold, "score").index


def select_all_equal(px, rets, t, elig, n_hold):
    """Benchmark: hold EVERY eligible name. Same cadence, same costs."""
    return elig[elig].index


def stats(r: pd.Series) -> dict:
    c = (1.0 + r).cumprod()
    yrs = (r.index[-1] - r.index[0]).days / 365.25
    cagr = c.iloc[-1] ** (1 / yrs) - 1 if c.iloc[-1] > 0 else -1.0
    sd = r.std() * np.sqrt(TRADING_DAYS)
    downside = r[r < 0].std() * np.sqrt(TRADING_DAYS)
    return {"cagr": cagr, "sharpe": (r.mean() * TRADING_DAYS) / sd if sd > 0 else 0.0,
            "max_dd": (c / c.cummax() - 1.0).min(), "vol": sd,
            "sortino": (r.mean() * TRADING_DAYS) / downside if downside > 0 else 0.0,
            "years": yrs, "total_return": c.iloc[-1] - 1.0}


def run_backtest(px: pd.DataFrame, n_hold: int = N_HOLD,
                 mom_lookback: int = MOM_LOOKBACK, use_regime: bool = True,
                 vol_weight: bool = True) -> dict:
    """
    Momentum vs an identically-constructed equal-weight benchmark.
    Both are monthly rebalanced, share eligibility rules, and pay the same costs.
    """
    px = px.copy()
    px.attrs["mom_lookback"] = mom_lookback
    rets, n_clipped = clean_returns(px)

    # ── Benchmark first: it is also the regime input, so it must exist up front ──
    bench_net, bench_to, _, bench_gross = simulate(
        px, rets, select_all_equal, n_hold=0, vol_weight=False, min_universe=20)
    bench_curve = (1.0 + bench_net).cumprod()
    bench_trend = bench_curve.rolling(TREND_WINDOW).mean()

    net, turnover, picks, gross_ret = simulate(
        px, rets, select_momentum, n_hold=n_hold, vol_weight=vol_weight,
        regime_curve=bench_curve if use_regime else None,
        regime_trend=bench_trend if use_regime else None,
        min_universe=max(20, n_hold * 2))

    # Only score the window where the strategy was actually invested — the first
    # years have too few listed names to rank, and counting them as 0% return
    # would flatter the drawdown and understate the vol.
    active = net[(net != 0).cumsum() > 0]
    if len(active) < 500:
        active = net
    lo = active.index[0]
    st, st_gross = stats(active), stats(gross_ret.loc[lo:])
    bench = stats(bench_net.loc[lo:])

    st["cost_drag_annual"] = st_gross["cagr"] - st["cagr"]
    st["turnover_annual"] = turnover.loc[lo:].sum() / st["years"]
    st["excess_cagr_vs_ew"] = st["cagr"] - bench["cagr"]
    st["start"] = str(lo)[:10]

    return {"net": st, "gross": st_gross, "bench": bench, "picks": picks,
            "net_ret": active, "bench_ret": bench_net.loc[lo:],
            "n_clipped": n_clipped, "bench_turnover": bench_to.loc[lo:].sum() / st["years"]}



def fmt(st: dict) -> str:
    return (f"CAGR {st['cagr']*100:7.2f}%   Sharpe {st['sharpe']:5.2f}   "
            f"MaxDD {st['max_dd']*100:7.1f}%   Vol {st['vol']*100:5.1f}%   "
            f"Sortino {st['sortino']:5.2f}")


def subperiod(r: pd.Series, lo: str, hi: str) -> dict:
    m = (r.index >= lo) & (r.index < hi)
    rr = r[m]
    if len(rr) < 200 or rr.abs().sum() == 0:
        return None
    return stats(rr)


if __name__ == "__main__":
    print("=" * 92)
    print("PROVEN EDGE #1 — CROSS-SECTIONAL MOMENTUM, INDIAN EQUITY, 1996-2026")
    print("=" * 92)

    px = load_universe()
    print(f"\n  Universe loaded : {px.shape[1]} symbols, {px.shape[0]} trading days")
    print(f"  Date range      : {str(px.index[0])[:10]} -> {str(px.index[-1])[:10]}")
    print(f"  Names live today: {int(px.iloc[-1].notna().sum())}  "
          f"(rest are delisted/removed — survivorship corrected)")
    print(f"  Cost assumption : {COST_PER_SIDE*1e4:.0f} bps per side (delivery + slippage)")
    print(f"  Parameters      : {MOM_LOOKBACK}d momentum skip {MOM_SKIP}d, "
          f"{HI52_WINDOW}d high, top {N_HOLD}, monthly — all from published papers")

    r = run_backtest(px)

    print("\n" + "=" * 92)
    print("HEADLINE — net of all costs")
    print("=" * 92)
    print(f"  Scored window    : {r['net']['start']} -> {str(r['net_ret'].index[-1])[:10]}"
          f"  ({r['net']['years']:.1f}y — earlier years had too few listed names to rank)")
    print(f"  Data-error clips : {r['n_clipped']} daily returns clipped at "
          f"+/-{RET_CLIP*100:.0f}% (guard is visible, not silent)")
    print()
    print(f"  MOMENTUM (net)   {fmt(r['net'])}")
    print(f"  MOMENTUM (gross) {fmt(r['gross'])}")
    print(f"  BENCHMARK EW     {fmt(r['bench'])}")
    print(f"                   (equal-weight ALL eligible names, same monthly "
          f"cadence, same costs, {r['bench_turnover']*100:.0f}% turnover/yr)")
    print(f"\n  Excess CAGR vs equal-weight buy-and-hold : "
          f"{r['net']['excess_cagr_vs_ew']*100:+.2f} pp/yr")
    print(f"  Annual cost drag                         : "
          f"{r['net']['cost_drag_annual']*100:.2f} pp/yr")
    print(f"  Annual turnover                          : "
          f"{r['net']['turnover_annual']*100:.0f}% of capital")
    print(f"  Total return over {r['net']['years']:.1f}y              : "
          f"{r['net']['total_return']*100:,.0f}%  "
          f"(benchmark {r['bench']['total_return']*100:,.0f}%)")

    # ── Decade stability: the real test. No fitting, so every decade is OOS. ──
    print("\n" + "=" * 92)
    print("DECADE STABILITY — no parameters were fitted, so every period is out-of-sample")
    print("=" * 92)
    print(f"  {'period':16s}{'MOM CAGR':>11s}{'MOM Sharpe':>12s}{'MOM MaxDD':>11s}"
          f"{'BENCH CAGR':>12s}{'excess':>9s}")
    decades = [("1996-01-01", "2000-01-01"), ("2000-01-01", "2005-01-01"),
               ("2005-01-01", "2010-01-01"), ("2010-01-01", "2015-01-01"),
               ("2015-01-01", "2020-01-01"), ("2020-01-01", "2026-09-01")]
    decade_rows = []
    for lo, hi in decades:
        a = subperiod(r["net_ret"], lo, hi)
        b = subperiod(r["bench_ret"], lo, hi)
        if not a or not b:
            continue
        exc = (a["cagr"] - b["cagr"]) * 100
        print(f"  {lo[:4]}-{hi[:4]:11s}{a['cagr']*100:10.2f}%{a['sharpe']:12.2f}"
              f"{a['max_dd']*100:10.1f}%{b['cagr']*100:11.2f}%{exc:+8.1f}")
        decade_rows.append({"period": f"{lo[:4]}-{hi[:4]}", "mom_cagr": a["cagr"],
                            "mom_sharpe": a["sharpe"], "mom_maxdd": a["max_dd"],
                            "bench_cagr": b["cagr"], "excess_pp": exc / 100})
    won = sum(1 for d in decade_rows if d["excess_pp"] > 0)
    print(f"\n  Periods where momentum beat buy-and-hold: {won}/{len(decade_rows)}")

    # ── Robustness grid. Reported in full; we do NOT quote the best cell. ──
    print("\n" + "=" * 92)
    print("ROBUSTNESS — is the result knife-edge? (full grid shown, best cell NOT cherry-picked)")
    print("=" * 92)
    print(f"  {'config':34s}{'CAGR':>9s}{'Sharpe':>9s}{'MaxDD':>9s}")
    grid, grid_rows = [], []
    for n in (5, 10, 15, 20):
        grid.append((f"top {n:2d}, 252d mom, regime ON", dict(n_hold=n)))
    for lb in (126, 189, 252):
        grid.append((f"top 10, {lb}d mom, regime ON", dict(mom_lookback=lb)))
    grid.append(("top 10, 252d mom, regime OFF", dict(use_regime=False)))
    grid.append(("top 10, 252d mom, equal-weight", dict(vol_weight=False)))
    for label, kw in grid:
        try:
            g = run_backtest(px, **kw)["net"]
            print(f"  {label:34s}{g['cagr']*100:8.2f}%{g['sharpe']:9.2f}{g['max_dd']*100:8.1f}%")
            grid_rows.append({"config": label, "cagr": g["cagr"],
                              "sharpe": g["sharpe"], "max_dd": g["max_dd"]})
        except Exception as e:
            print(f"  {label:34s}  failed: {type(e).__name__}: {e}")

    if grid_rows:
        sh = [g["sharpe"] for g in grid_rows]
        print(f"\n  Sharpe across all {len(sh)} configs: min {min(sh):.2f}  "
              f"median {sorted(sh)[len(sh)//2]:.2f}  max {max(sh):.2f}")
        print("  A robust edge shows a tight band here. A fitted one shows one good cell.")

    # ── Verdict against a pre-committed bar ──
    print("\n" + "=" * 92)
    print("VERDICT — bar set BEFORE seeing results: Sharpe>0.6, beats benchmark, DD<35%")
    print("=" * 92)
    st = r["net"]
    checks = [
        ("OOS Sharpe > 0.60", st["sharpe"] > 0.60, f"{st['sharpe']:.2f}"),
        ("Beats EW buy-and-hold", st["excess_cagr_vs_ew"] > 0,
         f"{st['excess_cagr_vs_ew']*100:+.2f} pp/yr"),
        ("Max drawdown < 35%", abs(st["max_dd"]) < 0.35, f"{st['max_dd']*100:.1f}%"),
        ("Beat benchmark in >=4/6 periods", won >= 4, f"{won}/{len(decade_rows)}"),
        ("Cost drag < 4 pp/yr", st["cost_drag_annual"] < 0.04,
         f"{st['cost_drag_annual']*100:.2f} pp"),
    ]
    for label, ok, val in checks:
        print(f"  [{'PASS' if ok else 'FAIL'}]  {label:34s} {val}")
    verdict = "DEPLOYABLE" if all(c[1] for c in checks) else "NOT DEPLOYABLE"
    print(f"\n  ==> {verdict}")

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    payload = {
        "generated": pd.Timestamp.now().isoformat(),
        "data": {"symbols": int(px.shape[1]), "days": int(px.shape[0]),
                 "start": str(px.index[0])[:10], "end": str(px.index[-1])[:10],
                 "live_today": int(px.iloc[-1].notna().sum())},
        "params": {"mom_lookback": MOM_LOOKBACK, "mom_skip": MOM_SKIP,
                   "hi52": HI52_WINDOW, "n_hold": N_HOLD,
                   "cost_bps_per_side": COST_PER_SIDE * 1e4, "fitted": False},
        "net": {k: v for k, v in st.items()},
        "gross": r["gross"], "benchmark": r["bench"],
        "decades": decade_rows, "robustness": grid_rows,
        "checks": [{"check": c[0], "pass": bool(c[1]), "value": c[2]} for c in checks],
        "verdict": verdict,
        "latest_picks": r["picks"][-3:] if r["picks"] else [],
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, default=str)
        f.flush()
        os.fsync(f.fileno())
    print(f"\nWrote {OUT}")

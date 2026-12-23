"""
Multi-Sleeve Edge Research — the empirical basis for the build plan.
======================================================================
Question this answers: given ONLY OHLCV on ~81 Indian names (no fundamentals),
which price-only factor sleeves have genuine standalone edge, how correlated are
they, and does combining them (risk-parity + vol-target + regime) manufacture a
portfolio Sharpe that a single sleeve cannot reach?

Sleeves (all parameters taken from the literature, NOT tuned on this data):
  MOM    cross-sectional 12-1 momentum + 52-week-high proximity   (Jegadeesh-Titman, George-Hwang)
  LOWVOL low trailing-volatility decile                            (Baker-Bradley-Wurgler)
  REV    short-term (1-month) reversal — long the losers           (Jegadeesh 1990, Lehmann)
  TREND  cross-sectional 12-month absolute momentum                (Moskowitz-Ooi-Pedersen TSMOM)

For each factor we build BOTH:
  - long-only top-decile (implementable in a cash account), and
  - dollar-neutral long/short (top minus bottom decile) to expose the pure,
    beta-stripped factor return (harder to trade in India: only F&O names are
    shortable and SLB carries borrow cost — flagged, approximated).

Combination is causal (no look-ahead): trailing-vol risk-parity weights, then a
portfolio-level vol target, then a single 200-day regime de-gear. One honest
number at the end: does the combo beat the best single sleeve and the benchmark?

Run:  python sleeve_research.py
"""
import os, sys, json, warnings
warnings.filterwarnings("ignore")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
# NOTE: importing proven_momentum re-wraps sys.stdout as UTF-8 — do not wrap here too.

import numpy as np
import pandas as pd

from proven_momentum import (
    load_universe, clean_returns, month_end_dates, eligible_at, stats, subperiod,
    simulate, select_all_equal,
    MOM_SKIP, MOM_LOOKBACK, HI52_WINDOW, VOL_WINDOW, TREND_WINDOW,
    COST_PER_SIDE, TRADING_DAYS,
)

OUT = os.path.join("report", "output", "sleeve_research.json")

# ── Factor params — published, not fitted ──
N_HOLD          = 10        # top ~decile of ~85 names
LOWVOL_WINDOW   = 120       # ~6m realised vol for the low-vol rank
REV_WINDOW      = 21        # 1-month reversal
# ── Combination params — standard risk-management defaults, not fitted ──
RP_WINDOW       = 126       # trailing window for risk-parity vol estimate
VOL_TARGET      = 0.13      # 13% annualised portfolio target
VT_WINDOW       = 60        # trailing window for the vol-target estimate
LEV_CAP         = 1.5       # max gross leverage from vol targeting
REGIME_LO       = 0.35      # gross when market below its 200d trend
SHORT_BORROW    = 0.01      # 1%/yr SLB borrow on short notional (India approx)


# ─────────────────────────── factor scorers ───────────────────────────
# Each returns a Series over px.columns: higher score = more attractive to BUY.
def sc_mom(px, rets, t, elig):
    mom  = (px.iloc[t - MOM_SKIP] / px.iloc[t - MOM_LOOKBACK]) - 1.0
    prox = px.iloc[t] / px.iloc[t - HI52_WINDOW: t + 1].max()
    d = pd.DataFrame({"m": mom, "p": prox})[elig].dropna()
    z = lambda s: (s - s.mean()) / (s.std() + 1e-12)
    return (z(d["m"]) + z(d["p"])).reindex(px.columns)

def sc_lowvol(px, rets, t, elig):
    vol = rets.iloc[t - LOWVOL_WINDOW: t + 1].std()
    return (-vol)[elig].reindex(px.columns)          # low vol -> high score

def sc_rev(px, rets, t, elig):
    r = (px.iloc[t] / px.iloc[t - REV_WINDOW]) - 1.0
    return (-r)[elig].dropna().reindex(px.columns)   # biggest loser -> high score

def sc_trend(px, rets, t, elig):
    r = (px.iloc[t] / px.iloc[t - MOM_LOOKBACK]) - 1.0
    return r[elig].dropna().reindex(px.columns)       # 12m absolute momentum

SCORERS = {"MOM": sc_mom, "LOWVOL": sc_lowvol, "REV": sc_rev, "TREND": sc_trend}


# ─────────────────────────── book builder ───────────────────────────
def run_book(px, rets, scorer, n_hold, long_only):
    """Monthly-rebalanced book. long_only -> top-decile cash book;
    else -> dollar-neutral top-minus-bottom decile. Net of costs."""
    idx = px.index
    W = pd.DataFrame(0.0, index=idx, columns=px.columns)
    rb = [i for i in month_end_dates(idx) if i >= 252 + MOM_SKIP + 5]

    def ivw(names, t):
        vol = rets.iloc[t - VOL_WINDOW: t + 1][names].std()
        iv = (1.0 / vol.replace(0, np.nan)).fillna(0.0)
        return iv / iv.sum() if iv.sum() > 0 else pd.Series(1.0 / len(names), index=names)

    for k, t in enumerate(rb):
        elig = eligible_at(px, t)
        if elig.sum() < max(20, n_hold * 2):
            continue
        sc = scorer(px, rets, t, elig).dropna()
        if len(sc) < n_hold * 2:
            continue
        longs = sc.nlargest(n_hold).index
        wl = ivw(longs, t)
        end = rb[k + 1] if k + 1 < len(rb) else len(idx) - 1
        block = W.iloc[t + 1: end + 1]
        for s_ in longs:
            block.iloc[:, W.columns.get_loc(s_)] = wl[s_]
        if not long_only:
            shorts = sc.nsmallest(n_hold).index
            ws = ivw(shorts, t)
            for s_ in shorts:
                block.iloc[:, W.columns.get_loc(s_)] = -ws[s_]

    gross = (W.shift(1) * rets).sum(axis=1).fillna(0.0)
    turn = W.diff().abs().sum(axis=1).fillna(0.0)
    cost = turn * COST_PER_SIDE
    if not long_only:
        short_notional = W.clip(upper=0).abs().sum(axis=1)
        cost = cost + short_notional * (SHORT_BORROW / TRADING_DAYS)
    return gross - cost, turn


def common_window(series_dict):
    """Trim each series to the first date any sleeve became active, so all are
    scored on the same window (fair correlation + combination)."""
    starts = []
    for s in series_dict.values():
        nz = s[(s != 0).cumsum() > 0]
        if len(nz):
            starts.append(nz.index[0])
    lo = max(starts)
    return {k: v.loc[lo:] for k, v in series_dict.items()}, lo


def corr_and_diversification(daily_df):
    """Monthly-return correlation + the implied sqrt(N) Sharpe benefit."""
    monthly = daily_df.resample("ME").apply(lambda x: (1.0 + x).prod() - 1.0)
    corr = monthly.corr()
    n = corr.shape[0]
    off = (corr.values.sum() - n) / (n * (n - 1))          # mean off-diagonal
    # Sharpe multiple for N equal sleeves with mean pairwise corr rho:
    mult = np.sqrt(n / (1 + (n - 1) * off)) if (1 + (n - 1) * off) > 0 else float("nan")
    return corr, off, mult


def main():
    px = load_universe()
    rets, n_clip = clean_returns(px)
    print("=" * 96)
    print("MULTI-SLEEVE EDGE RESEARCH — Indian equity, OHLCV-only, no fitted params")
    print("=" * 96)
    print(f"  Universe {px.shape[1]} names, {px.shape[0]} days, "
          f"{str(px.index[0])[:10]} -> {str(px.index[-1])[:10]}, {n_clip} clipped")

    # ── Benchmarks: equal-weight universe (also the regime input) + Nifty ──
    bench_net, _, _, _ = simulate(px, rets, select_all_equal, n_hold=0,
                                  vol_weight=False, min_universe=20)
    bench_curve = (1.0 + bench_net).cumprod()
    bench_trend = bench_curve.rolling(TREND_WINDOW).mean()

    # ── Standalone sleeves ──
    lo_only, ls = {}, {}
    turn_log = {}
    for name, fn in SCORERS.items():
        r_lo, t_lo = run_book(px, rets, fn, N_HOLD, long_only=True)
        lo_only[name] = r_lo
        turn_log[name] = t_lo
        if name != "TREND":                     # LS only where a short leg is meaningful
            r_ls, _ = run_book(px, rets, fn, N_HOLD, long_only=False)
            ls[name] = r_ls

    lo_only, lo0 = common_window(lo_only)
    bench = bench_net.loc[lo0:]

    print("\n" + "-" * 96)
    print("STANDALONE SLEEVES — long-only top-decile, net of costs, scored from "
          + str(lo0)[:10])
    print("-" * 96)
    print(f"  {'sleeve':10s}{'CAGR':>9s}{'Sharpe':>9s}{'MaxDD':>9s}{'Sortino':>9s}"
          f"{'corr_EW':>9s}{'turn/yr':>9s}")
    sleeve_stats = {}
    for name, r in lo_only.items():
        st = stats(r)
        c = r.corr(bench)
        ty = turn_log[name].loc[lo0:].sum() / st["years"]
        sleeve_stats[name] = {**st, "corr_ew": c, "turnover": ty}
        print(f"  {name:10s}{st['cagr']*100:8.2f}%{st['sharpe']:9.2f}"
              f"{st['max_dd']*100:8.1f}%{st['sortino']:9.2f}{c:9.2f}{ty*100:8.0f}%")
    bst = stats(bench)
    print(f"  {'EW bench':10s}{bst['cagr']*100:8.2f}%{bst['sharpe']:9.2f}"
          f"{bst['max_dd']*100:8.1f}%{bst['sortino']:9.2f}{1.0:9.2f}{'-':>9s}")

    # ── Correlation + diversification math (long-only) ──
    df = pd.DataFrame(lo_only)
    corr, mean_off, mult = corr_and_diversification(df)
    print("\n  Monthly-return correlation (long-only sleeves):")
    print(corr.round(2).to_string().replace("\n", "\n  "))
    best_single = max(sleeve_stats.values(), key=lambda s: s["sharpe"])["sharpe"]
    print(f"\n  Mean pairwise corr: {mean_off:.2f}  ->  ideal sqrt(N) Sharpe multiple "
          f"{mult:.2f}x  (best single sleeve Sharpe {best_single:.2f})")

    # ── Long/short (beta-stripped) sleeves + their correlation ──
    ls, _ = common_window(ls)
    print("\n" + "-" * 96)
    print("DOLLAR-NEUTRAL LONG/SHORT SLEEVES — pure factor, beta stripped "
          "(harder to trade: F&O-only shorts + SLB cost)")
    print("-" * 96)
    print(f"  {'sleeve':10s}{'CAGR':>9s}{'Sharpe':>9s}{'MaxDD':>9s}{'corr_EW':>9s}")
    ls_stats = {}
    for name, r in ls.items():
        st = stats(r); c = r.corr(bench.loc[r.index[0]:])
        ls_stats[name] = {**st, "corr_ew": c}
        print(f"  {name:10s}{st['cagr']*100:8.2f}%{st['sharpe']:9.2f}"
              f"{st['max_dd']*100:8.1f}%{c:9.2f}")
    ls_df = pd.DataFrame(ls)
    ls_corr, ls_off, ls_mult = corr_and_diversification(ls_df)
    print("\n  Monthly-return correlation (long/short sleeves):")
    print(ls_corr.round(2).to_string().replace("\n", "\n  "))
    print(f"\n  Mean pairwise corr: {ls_off:.2f}  ->  ideal sqrt(N) Sharpe multiple {ls_mult:.2f}x")

    # ── Combination of the long-only sleeves: risk-parity -> vol target -> regime ──
    vol = df.rolling(RP_WINDOW).std().shift(1)
    iv = 1.0 / vol.replace(0, np.nan)
    w = iv.div(iv.sum(axis=1), axis=0).fillna(0.0)
    rp = (w * df).sum(axis=1)
    eqw = df.mean(axis=1)

    rv = rp.rolling(VT_WINDOW).std().shift(1) * np.sqrt(TRADING_DAYS)
    scale = (VOL_TARGET / rv).clip(upper=LEV_CAP).fillna(0.0)
    reg = (bench_curve >= bench_trend).astype(float)
    gross = (reg + (1 - reg) * REGIME_LO).shift(1).reindex(rp.index).fillna(REGIME_LO)
    # Charge COST_PER_SIDE on the daily change in overlay exposure — vol-target
    # rescaling and regime flips are real turnover, not free.
    vt = rp * scale - scale.diff().abs().fillna(0.0) * COST_PER_SIDE
    expo = scale * gross
    final = (rp * expo - expo.diff().abs().fillna(0.0) * COST_PER_SIDE).loc[lo0:]
    rp, eqw, vt = rp.loc[lo0:], eqw.loc[lo0:], vt.loc[lo0:]

    print("\n" + "=" * 96)
    print("COMBINED PORTFOLIOS — the sqrt(N) thesis, tested")
    print("=" * 96)
    combos = {"equal-weight sleeves": eqw, "risk-parity": rp,
              "risk-parity + vol-target": vt,
              "risk-parity + vol-target + regime (HEADLINE)": final}
    combo_stats = {}
    for name, r in combos.items():
        st = stats(r)
        combo_stats[name] = st
        print(f"  {name:46s} CAGR {st['cagr']*100:6.2f}%  Sharpe {st['sharpe']:5.2f}  "
              f"MaxDD {st['max_dd']*100:6.1f}%  Sortino {st['sortino']:5.2f}")
    print(f"  {'EW buy&hold benchmark':46s} CAGR {bst['cagr']*100:6.2f}%  "
          f"Sharpe {bst['sharpe']:5.2f}  MaxDD {bst['max_dd']*100:6.1f}%  "
          f"Sortino {bst['sortino']:5.2f}")

    hl = combo_stats["risk-parity + vol-target + regime (HEADLINE)"]
    print(f"\n  Headline combo Sharpe {hl['sharpe']:.2f} vs best single sleeve "
          f"{best_single:.2f}  ->  {'IMPROVED' if hl['sharpe']>best_single else 'NO GAIN'}")
    print(f"  Headline MaxDD {hl['max_dd']*100:.1f}%  (target < 30%: "
          f"{'PASS' if abs(hl['max_dd'])<0.30 else 'FAIL'})")
    print(f"  Headline excess CAGR vs EW: {(hl['cagr']-bst['cagr'])*100:+.2f} pp/yr")

    # ── Decade stability of the headline combo (no fitting -> every period OOS) ──
    print("\n" + "-" * 96)
    print("DECADE STABILITY — headline combo vs EW (no params fitted => all OOS)")
    print("-" * 96)
    decades = [("2005-01-01", "2010-01-01"), ("2010-01-01", "2015-01-01"),
               ("2015-01-01", "2020-01-01"), ("2020-01-01", "2026-09-01")]
    decade_rows, won = [], 0
    print(f"  {'period':14s}{'combo CAGR':>12s}{'combo Sh':>10s}{'combo DD':>10s}"
          f"{'EW CAGR':>10s}{'excess':>9s}")
    for a, b in decades:
        ca = subperiod(final, a, b); cb = subperiod(bench, a, b)
        if not ca or not cb:
            continue
        exc = (ca["cagr"] - cb["cagr"]) * 100
        won += exc > 0
        decade_rows.append({"period": f"{a[:4]}-{b[:4]}", "combo_cagr": ca["cagr"],
                            "combo_sharpe": ca["sharpe"], "combo_maxdd": ca["max_dd"],
                            "ew_cagr": cb["cagr"], "excess_pp": exc / 100})
        print(f"  {a[:4]}-{b[:4]:9s}{ca['cagr']*100:11.2f}%{ca['sharpe']:10.2f}"
              f"{ca['max_dd']*100:9.1f}%{cb['cagr']*100:9.2f}%{exc:+8.1f}")
    print(f"\n  Combo beat EW in {won}/{len(decade_rows)} five-year periods")

    payload = {
        "generated": pd.Timestamp.now().isoformat(),
        "universe": {"symbols": int(px.shape[1]), "days": int(px.shape[0]),
                     "start": str(px.index[0])[:10], "end": str(px.index[-1])[:10],
                     "scored_from": str(lo0)[:10]},
        "sleeves_long_only": {k: {kk: (float(vv) if isinstance(vv, (int, float, np.floating)) else vv)
                                  for kk, vv in v.items()} for k, v in sleeve_stats.items()},
        "sleeves_long_short": {k: {kk: float(vv) for kk, vv in v.items()} for k, v in ls_stats.items()},
        "benchmark_ew": {k: float(v) for k, v in bst.items()},
        "corr_long_only": corr.round(3).to_dict(),
        "corr_long_short": ls_corr.round(3).to_dict(),
        "mean_pairwise_corr_lo": float(mean_off),
        "sqrtN_multiple_lo": float(mult),
        "best_single_sharpe": float(best_single),
        "combos": {k: {kk: float(vv) for kk, vv in v.items()} for k, v in combo_stats.items()},
        "decades": decade_rows,
        "combo_beat_ew_periods": f"{won}/{len(decade_rows)}",
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, default=str)
        f.flush(); os.fsync(f.fileno())
    print(f"\nWrote {OUT}")


if __name__ == "__main__":
    main()

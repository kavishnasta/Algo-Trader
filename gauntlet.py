"""
Phase 4 Gauntlet — does the 4-sleeve blend survive OOS validation?
==================================================================
The FINAL_BUILD_PLAN §1.2 headline (Sharpe 1.25 / MaxDD -23.5%) is ONE in-sample
run. This script subjects that specific blend to the pre-committed Phase 4 tests
before any number is treated as real:

  A. TEMPORAL STABILITY (OOS-by-construction). The blend is unfitted (params are
     from papers), so there is no per-step model to re-optimise — the honest OOS
     test is whether the single full-sample number holds decade by decade and in
     anchored forward windows. Reported: per-year stats, anchored-forward splits,
     3y rolling Sharpe band, fraction of years beating the EW benchmark.

  B. sigma-ESTIMATOR STRESS. The reviewer's concern: vol estimation on 81 daily-bar
     names is noisy, and the window choices (VOL_WINDOW, LOWVOL_WINDOW, RP_WINDOW,
     VT_WINDOW) could silently reintroduce overfitting. We perturb each window and
     report the Sharpe/MaxDD band. A tight band => the formula, not a lucky window,
     is doing the work.

  C. MULTIPLE-TESTING DEFLATION. We tried ~N configs to land on the headline.
     - Deflated Sharpe Ratio (Bailey & Lopez de Prado 2014): is the best config's
       Sharpe still significant AFTER accounting for N trials, sample length, skew
       and kurtosis?
     - PBO via CSCV (Bailey-Borwein-Lopez de Prado-Zhu 2017): across combinatorial
       IS/OOS splits, how often does the IS-best config underperform the OOS median?
       That fraction is the probability the selection was overfit.

Pre-committed gate (from FINAL_BUILD_PLAN §3, never lowered):
  OOS Sharpe in [0.9, 1.2] (and < 1.5 sanity) | MaxDD < 30% (hard) |
  beat EW on Sharpe AND drawdown | DSR > 0.95 | PBO < 0.50 |
  sigma-stress Sharpe range < 0.30.

Benchmark caveat: EW-universe is a survivorship-inflated proxy for the index; the
real gate later is Nifty TRI. All absolute CAGRs remain survivorship-inflated.

Run:  python gauntlet.py
"""
import os, sys, json, math, warnings
from itertools import combinations
warnings.filterwarnings("ignore")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
# NOTE: importing proven_momentum re-wraps sys.stdout as UTF-8 — do not wrap here too.

import numpy as np
import pandas as pd

import sleeve_research as SR
from sleeve_research import run_book, SCORERS, common_window
from proven_momentum import (
    load_universe, clean_returns, simulate, select_all_equal, stats, subperiod,
    TRADING_DAYS, COST_PER_SIDE, TREND_WINDOW,
)

OUT = os.path.join("report", "output", "gauntlet.json")

# Headline blend params (the config the plan quotes)
HL = dict(rp_window=126, vt_window=60, vol_target=0.13, lev_cap=1.5, regime_lo=0.35)


# ── normal cdf / inverse-cdf without scipy (Acklam), so this is self-contained ──
def norm_cdf(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))

def norm_ppf(p):
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
         1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
         6.680131188771972e+01, -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
         -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00,
         3.754408661907416e+00]
    plow, phigh = 0.02425, 1 - 0.02425
    if p < plow:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / \
               ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1)
    elif p <= phigh:
        q = p - 0.5; r = q*q
        return (((((a[0]*r+a[1])*r+a[2])*r+a[3])*r+a[4])*r+a[5])*q / \
               (((((b[0]*r+b[1])*r+b[2])*r+b[3])*r+b[4])*r+1)
    else:
        q = math.sqrt(-2 * math.log(1 - p))
        return -(((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / \
                ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1)


# ─────────────────────── sleeve + blend construction ───────────────────────
def build_sleeves(px, rets):
    """Long-only daily returns for each sleeve at the CURRENT SR.* window params."""
    out = {}
    for name, fn in SCORERS.items():
        r, _ = run_book(px, rets, fn, SR.N_HOLD, long_only=True)
        out[name] = r
    out, lo0 = common_window(out)
    return pd.DataFrame(out), lo0

def combine(sleeve_df, bench_curve, bench_trend, rp_window, vt_window,
            vol_target, lev_cap, regime_lo, apply_vt=True, apply_regime=True):
    """Identical math to sleeve_research's HEADLINE combo: risk-parity ->
    vol-target -> regime, all causal, cost charged on exposure change."""
    vol = sleeve_df.rolling(rp_window).std().shift(1)
    iv = 1.0 / vol.replace(0, np.nan)
    w = iv.div(iv.sum(axis=1), axis=0).fillna(0.0)
    rp = (w * sleeve_df).sum(axis=1)
    if apply_vt:
        rv = rp.rolling(vt_window).std().shift(1) * np.sqrt(TRADING_DAYS)
        scale = (vol_target / rv).clip(upper=lev_cap).fillna(0.0)
    else:
        scale = pd.Series(1.0, index=rp.index)
    if apply_regime:
        reg = (bench_curve >= bench_trend).astype(float)
        gross = (reg + (1 - reg) * regime_lo).shift(1).reindex(rp.index).fillna(regime_lo)
    else:
        gross = pd.Series(1.0, index=rp.index)
    expo = scale * gross
    return rp * expo - expo.diff().abs().fillna(0.0) * COST_PER_SIDE


# ─────────────────────────── DSR & PBO ───────────────────────────
def deflated_sharpe(winner_rets, trial_sharpes_daily):
    """Bailey & Lopez de Prado (2014). All Sharpes are per-period (daily) so the
    variance term is unit-consistent. Returns prob the best SR is truly > 0."""
    r = winner_rets.dropna().values
    T = len(r); mu = r.mean(); sd = r.std(ddof=1)
    sr = mu / sd                                   # daily, non-annualised
    z = (r - mu) / sd
    skew = float((z**3).mean())
    kurt = float((z**4).mean())                    # non-excess (normal = 3)
    var_sr = float(np.var(trial_sharpes_daily, ddof=1))
    N = len(trial_sharpes_daily)
    g = 0.5772156649                               # Euler-Mascheroni
    sr0 = math.sqrt(var_sr) * ((1 - g) * norm_ppf(1 - 1.0/N) +
                               g * norm_ppf(1 - 1.0/(N * math.e)))
    denom = math.sqrt(max(1e-12, 1 - skew*sr + ((kurt - 1)/4.0)*sr*sr))
    dsr = norm_cdf(((sr - sr0) * math.sqrt(T - 1)) / denom)
    return {"sr_daily": sr, "sr_annual": sr*math.sqrt(TRADING_DAYS), "T": int(T),
            "skew": skew, "kurtosis": kurt, "N_trials": int(N),
            "expected_max_sr0_daily": sr0,
            "expected_max_sr0_annual": sr0*math.sqrt(TRADING_DAYS), "dsr": float(dsr)}

def pbo_cscv(M, S=16):
    """Combinatorially-Symmetric Cross-Validation PBO. M: T x N daily returns,
    no NaN. Sharpe ranks are invariant to annualisation, so daily is fine."""
    T, N = M.shape
    blk = T // S
    arr = M.values[:blk*S]
    blocks = arr.reshape(S, blk, N)
    S1 = blocks.sum(axis=1)                         # (S, N) sum of returns per block
    S2 = (blocks**2).sum(axis=1)                    # (S, N) sum of squares per block
    idx = list(range(S)); half = S // 2
    lambdas = []
    for combo in combinations(idx, half):
        is_set = list(combo); oos_set = [i for i in idx if i not in combo]
        n_is = half*blk; n_oos = (S-half)*blk
        is_mu = S1[is_set].sum(0)/n_is
        is_var = S2[is_set].sum(0)/n_is - is_mu**2
        is_sr = is_mu/np.sqrt(np.where(is_var > 0, is_var, np.nan))
        oos_mu = S1[oos_set].sum(0)/n_oos
        oos_var = S2[oos_set].sum(0)/n_oos - oos_mu**2
        oos_sr = oos_mu/np.sqrt(np.where(oos_var > 0, oos_var, np.nan))
        if np.all(np.isnan(is_sr)):
            continue
        nstar = int(np.nanargmax(is_sr))
        ranks = np.argsort(np.argsort(np.nan_to_num(oos_sr, nan=-1e18)))
        omega = (ranks[nstar] + 1) / (N + 1)
        omega = min(max(omega, 1e-6), 1 - 1e-6)
        lambdas.append(math.log(omega/(1-omega)))
    lambdas = np.array(lambdas)
    return {"pbo": float((lambdas <= 0).mean()), "n_combos": int(len(lambdas)),
            "median_logit": float(np.median(lambdas)), "S": S, "N_candidates": int(N),
            "T_used": int(blk*S)}


def sfmt(st):
    return (f"CAGR {st['cagr']*100:6.2f}%  Sharpe {st['sharpe']:5.2f}  "
            f"MaxDD {st['max_dd']*100:6.1f}%  Sortino {st['sortino']:5.2f}")


def main():
    px = load_universe()
    rets, _ = clean_returns(px)
    bench_net, _, _, _ = simulate(px, rets, select_all_equal, n_hold=0,
                                  vol_weight=False, min_universe=20)
    bench_curve = (1.0 + bench_net).cumprod()
    bench_trend = bench_curve.rolling(TREND_WINDOW).mean()

    print("=" * 96)
    print("PHASE 4 GAUNTLET — validating the 4-sleeve blend BEFORE trusting 1.25 / -23.5%")
    print("=" * 96)
    print(f"  Universe {px.shape[1]} names, {px.shape[0]} days, "
          f"{str(px.index[0])[:10]} -> {str(px.index[-1])[:10]}")

    sleeve_df, lo0 = build_sleeves(px, rets)
    sleeve_df = sleeve_df.loc[lo0:]
    bench = bench_net.loc[lo0:]
    headline = combine(sleeve_df, bench_curve, bench_trend, **HL).loc[lo0:]

    hstat = stats(headline); bstat = stats(bench)
    print(f"\n  Scored from {str(lo0)[:10]}  ({hstat['years']:.1f}y)")
    print(f"  HEADLINE blend : {sfmt(hstat)}")
    print(f"  EW benchmark   : {sfmt(bstat)}")

    # ── A. TEMPORAL STABILITY ──
    print("\n" + "-"*96)
    print("A. TEMPORAL STABILITY — unfitted, so every sub-period is out-of-sample")
    print("-"*96)
    years = sorted(set(headline.index.year))
    yr_rows, yr_pos = [], 0
    print(f"  {'year':6s}{'blend CAGR':>12s}{'blend Sh':>10s}{'blend DD':>10s}"
          f"{'EW CAGR':>10s}{'excess':>9s}")
    for y in years:
        hy = headline[headline.index.year == y]; by = bench[bench.index.year == y]
        if len(hy) < 60:
            continue
        hs = stats(hy); bs = stats(by)
        exc = (hs["cagr"] - bs["cagr"]) * 100; yr_pos += exc > 0
        yr_rows.append({"year": int(y), "cagr": hs["cagr"], "sharpe": hs["sharpe"],
                        "max_dd": hs["max_dd"], "excess_pp": exc/100})
        print(f"  {y:<6d}{hs['cagr']*100:11.2f}%{hs['sharpe']:10.2f}"
              f"{hs['max_dd']*100:9.1f}%{bs['cagr']*100:9.2f}%{exc:+8.1f}")
    print(f"\n  Beat EW in {yr_pos}/{len(yr_rows)} calendar years")

    # anchored forward splits: build "as if" you'd committed by year Y, test AFTER
    print("\n  Anchored-forward splits (all AFTER the cut is pure forward test):")
    fwd_rows = []
    for cut in ("2012-01-01", "2016-01-01", "2020-01-01", "2023-01-01"):
        hf = subperiod(headline, cut, "2027-01-01"); bf = subperiod(bench, cut, "2027-01-01")
        if not hf or not bf:
            continue
        fwd_rows.append({"from": cut[:4], "blend_sharpe": hf["sharpe"],
                         "blend_cagr": hf["cagr"], "blend_maxdd": hf["max_dd"],
                         "ew_sharpe": bf["sharpe"], "ew_cagr": bf["cagr"]})
        print(f"    {cut[:4]}+ : blend Sh {hf['sharpe']:.2f} / CAGR {hf['cagr']*100:5.1f}% "
              f"/ DD {hf['max_dd']*100:5.1f}%   vs EW Sh {bf['sharpe']:.2f} / "
              f"CAGR {bf['cagr']*100:5.1f}%")

    roll = headline.rolling(756).apply(lambda x: (x.mean()*TRADING_DAYS)/(x.std()*np.sqrt(TRADING_DAYS))
                                       if x.std() > 0 else 0.0).dropna()
    print(f"\n  3y rolling Sharpe: min {roll.min():.2f} / median {roll.median():.2f} / "
          f"max {roll.max():.2f}  (fraction > 0.5: {(roll > 0.5).mean()*100:.0f}%)")

    # ── B. SIGMA-ESTIMATOR STRESS ──
    print("\n" + "-"*96)
    print("B. sigma-ESTIMATOR STRESS — perturb the vol windows, is the blend knife-edge?")
    print("-"*96)
    base_vw, base_lvw = SR.VOL_WINDOW, SR.LOWVOL_WINDOW
    sig_rows = []
    print(f"  {'perturbation':28s}{'Sharpe':>9s}{'CAGR':>9s}{'MaxDD':>9s}")
    # (i) rebuild-sleeve perturbations (VOL_WINDOW drives inverse-vol weighting; LOWVOL_WINDOW the sleeve def)
    for label, vw, lvw in [("base (VW60,LVW120)", 60, 120), ("VOL_WINDOW=40", 40, 120),
                           ("VOL_WINDOW=90", 90, 120), ("LOWVOL_WINDOW=90", 60, 90),
                           ("LOWVOL_WINDOW=180", 60, 180)]:
        SR.VOL_WINDOW, SR.LOWVOL_WINDOW = vw, lvw
        sdf, l0 = build_sleeves(px, rets)
        r = combine(sdf.loc[l0:], bench_curve, bench_trend, **HL).loc[l0:]
        st = stats(r); sig_rows.append({"cfg": label, "sharpe": st["sharpe"],
                                        "cagr": st["cagr"], "max_dd": st["max_dd"]})
        print(f"  {label:28s}{st['sharpe']:9.2f}{st['cagr']*100:8.2f}%{st['max_dd']*100:8.1f}%")
    SR.VOL_WINDOW, SR.LOWVOL_WINDOW = base_vw, base_lvw
    # (ii) overlay-window perturbations on the base sleeves (cheap, no rebuild)
    for rpw in (63, 126, 252):
        for vtw in (40, 60, 120):
            r = combine(sleeve_df, bench_curve, bench_trend,
                        rp_window=rpw, vt_window=vtw, vol_target=HL["vol_target"],
                        lev_cap=HL["lev_cap"], regime_lo=HL["regime_lo"]).loc[lo0:]
            st = stats(r); lbl = f"RP={rpw},VT={vtw}"
            sig_rows.append({"cfg": lbl, "sharpe": st["sharpe"], "cagr": st["cagr"],
                             "max_dd": st["max_dd"]})
            print(f"  {lbl:28s}{st['sharpe']:9.2f}{st['cagr']*100:8.2f}%{st['max_dd']*100:8.1f}%")
    sig_sh = np.array([s["sharpe"] for s in sig_rows])
    sig_dd = np.array([s["max_dd"] for s in sig_rows])
    print(f"\n  Across {len(sig_sh)} sigma/overlay perturbations: Sharpe range "
          f"[{sig_sh.min():.2f}, {sig_sh.max():.2f}] (spread {sig_sh.max()-sig_sh.min():.2f})")
    print(f"                                         MaxDD range "
          f"[{sig_dd.min()*100:.1f}%, {sig_dd.max()*100:.1f}%]")

    # ── C. MULTIPLE-TESTING DEFLATION ──
    print("\n" + "-"*96)
    print("C. MULTIPLE-TESTING — Deflated Sharpe + PBO across the configs actually tried")
    print("-"*96)
    # Honest candidate set = the search that produced the headline:
    #   4 single sleeves + blend over a 27-cell overlay grid + rp-only + eqw blend
    cand = {}
    for c in sleeve_df.columns:
        cand[f"sleeve:{c}"] = sleeve_df[c]
    for tgt in (0.10, 0.13, 0.16):
        for vtw in (40, 60, 120):
            for rlo in (0.0, 0.35, 0.50):
                r = combine(sleeve_df, bench_curve, bench_trend, rp_window=126,
                            vt_window=vtw, vol_target=tgt, lev_cap=1.5, regime_lo=rlo)
                cand[f"blend:t{tgt}/vt{vtw}/lo{rlo}"] = r
    cand["blend:rp_only"] = combine(sleeve_df, bench_curve, bench_trend, **HL,
                                    apply_vt=False, apply_regime=False)
    cand["blend:eqw"] = sleeve_df.mean(axis=1)

    M = pd.DataFrame(cand).loc[lo0:]
    M = M.iloc[260:].dropna()                       # drop warmup, align
    daily_sr = {k: (M[k].mean()/M[k].std() if M[k].std() > 0 else 0.0) for k in M.columns}
    win = max(daily_sr, key=daily_sr.get)
    print(f"  Candidates tried (N): {M.shape[1]}   aligned window: {M.shape[0]} days "
          f"({str(M.index[0])[:10]} -> {str(M.index[-1])[:10]})")
    print(f"  Best full-sample config: '{win}'  (annual Sharpe "
          f"{daily_sr[win]*math.sqrt(TRADING_DAYS):.2f})")
    print(f"  Headline config annual Sharpe among candidates: "
          f"{daily_sr.get('blend:t0.13/vt60/lo0.35', float('nan'))*math.sqrt(TRADING_DAYS):.2f}")

    dsr = deflated_sharpe(M[win], list(daily_sr.values()))
    print(f"\n  Deflated Sharpe Ratio:")
    print(f"    observed best annual Sharpe   : {dsr['sr_annual']:.2f}")
    print(f"    expected-max under null (N={dsr['N_trials']:>2d}): "
          f"{dsr['expected_max_sr0_annual']:.2f} annual  <- the noise hurdle")
    print(f"    return skew {dsr['skew']:+.2f}, kurtosis {dsr['kurtosis']:.1f}, "
          f"T={dsr['T']}")
    print(f"    DSR = P(true Sharpe > 0 after deflation) = {dsr['dsr']:.3f}")

    pbo = pbo_cscv(M, S=16)
    print(f"\n  PBO via CSCV (S={pbo['S']}, {pbo['n_combos']} splits, "
          f"N={pbo['N_candidates']}):")
    print(f"    Probability of Backtest Overfitting = {pbo['pbo']:.3f}  "
          f"(median logit {pbo['median_logit']:+.2f})")

    # ── VERDICT vs the pre-committed gate ──
    print("\n" + "=" * 96)
    print("VERDICT — pre-committed gate (FINAL_BUILD_PLAN §3), never lowered")
    print("=" * 96)
    checks = [
        ("Headline Sharpe in [0.9, 1.2]", 0.9 <= hstat["sharpe"] <= 1.2,
         f"{hstat['sharpe']:.2f}"),
        ("Sharpe < 1.5 (over-good = bug)", hstat["sharpe"] < 1.5, f"{hstat['sharpe']:.2f}"),
        ("MaxDD < 30% (hard)", abs(hstat["max_dd"]) < 0.30, f"{hstat['max_dd']*100:.1f}%"),
        ("Beat EW on Sharpe", hstat["sharpe"] > bstat["sharpe"],
         f"{hstat['sharpe']:.2f} vs {bstat['sharpe']:.2f}"),
        ("Beat EW on drawdown", abs(hstat["max_dd"]) < abs(bstat["max_dd"]),
         f"{hstat['max_dd']*100:.1f}% vs {bstat['max_dd']*100:.1f}%"),
        ("Beat EW in >=60% of years", yr_pos/len(yr_rows) >= 0.60,
         f"{yr_pos}/{len(yr_rows)}"),
        ("DSR > 0.95", dsr["dsr"] > 0.95, f"{dsr['dsr']:.3f}"),
        ("PBO < 0.50", pbo["pbo"] < 0.50, f"{pbo['pbo']:.3f}"),
        ("sigma-stress Sharpe spread < 0.30", (sig_sh.max()-sig_sh.min()) < 0.30,
         f"{sig_sh.max()-sig_sh.min():.2f}"),
    ]
    for label, ok, val in checks:
        print(f"  [{'PASS' if ok else 'FAIL'}]  {label:36s} {val}")
    n_pass = sum(c[1] for c in checks)
    verdict = ("CLEARS GATE" if all(c[1] for c in checks)
               else "PARTIAL — see fails" if n_pass >= len(checks)-2 else "FAILS GATE")
    print(f"\n  ==> {verdict}  ({n_pass}/{len(checks)} checks pass)")
    print("  NOTE: EW is a survivorship-inflated index proxy; real gate later is Nifty TRI.")

    payload = {
        "generated": pd.Timestamp.now().isoformat(),
        "scored_from": str(lo0)[:10], "years": hstat["years"],
        "headline": {k: float(v) for k, v in hstat.items()},
        "benchmark_ew": {k: float(v) for k, v in bstat.items()},
        "temporal": {"per_year": yr_rows, "beat_ew_years": f"{yr_pos}/{len(yr_rows)}",
                     "anchored_forward": fwd_rows,
                     "roll3y_sharpe": {"min": float(roll.min()), "median": float(roll.median()),
                                       "max": float(roll.max())}},
        "sigma_stress": {"configs": sig_rows,
                         "sharpe_min": float(sig_sh.min()), "sharpe_max": float(sig_sh.max()),
                         "sharpe_spread": float(sig_sh.max()-sig_sh.min()),
                         "maxdd_min": float(sig_dd.min()), "maxdd_max": float(sig_dd.max())},
        "deflated_sharpe": dsr, "pbo": pbo,
        "winner_config": win,
        "checks": [{"check": c[0], "pass": bool(c[1]), "value": c[2]} for c in checks],
        "verdict": verdict, "n_pass": int(n_pass), "n_checks": len(checks),
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, default=str)
        f.flush(); os.fsync(f.fileno())
    print(f"\nWrote {OUT}")


if __name__ == "__main__":
    main()

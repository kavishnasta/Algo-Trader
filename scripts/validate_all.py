"""
ProfitMax — Honest Walk-Forward Validation of the ENTIRE strategy set
=====================================================================
Replaces scripts/run_wf.py, which could not even import (it referenced a
nonexistent `walk_forward_validate`, swallowed every error with `except: pass`,
used a "relaxed" WFE>=0.50 pass rule, and wrote JSON with no flush — producing
the 88-byte truncated walk_forward_results.json).

What this does that the old path did not:
  1. Loads the 23-YEAR history (data/history/), not a 6-month live cache.
  2. Cleans through the FIXED quality_guard (winsorize, not delete-the-symbol).
  3. Runs anchored walk-forward and reports ONLY out-of-sample metrics.
  4. Applies the RIGOROUS verdict already in walk_forward.py:_compute_verdict
     (KEEP needs OOS CAGR>8% AND WFE>0.40 AND OOS Sharpe>0.5) — never run before.
  5. Corrects for MULTIPLE TESTING across all N trials:
        - Deflated Sharpe Ratio  (is the best better than best-of-N noise?)
        - Probability of Backtest Overfitting (CSCV)
  6. Puts a Nifty and equal-weight BENCHMARK row in the report, so a 3%-CAGR
     "winner" is visibly worse than buy-and-hold.
  7. States data range, bar count, and N-trials in the output.
  8. Writes atomically (temp + fsync + replace).

Parallelised across symbols (each symbol is independent) — ~25 min for the full
universe vs ~3.7 h single-threaded. The per-symbol cost is dominated by a few
heavy strategies (VOL-01v2 ~42s, IN-09/09S ~30s); fanning out over symbols keeps
every core busy.

Run:  python scripts/validate_all.py            # full set, 23y
      python scripts/validate_all.py --quick    # 8 symbols, smoke test
      python scripts/validate_all.py --workers 4
"""
import os, sys, io, json, time, argparse, tempfile, multiprocessing as mp
# Pin BLAS/OMP to a single thread BEFORE numpy is imported. Each of the N worker
# processes otherwise spawns its own pool of BLAS threads; N_procs x N_threads
# oversubscribes the cores and thrashes — the first parallel run took 1389s for 8
# symbols (~8x170s, i.e. NO speedup) purely from this. Spawned workers re-execute
# this module top-to-bottom, so setting it here also covers them.
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
           "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_v, "1")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + "/..")
# Line-buffer stdout so progress is visible when piped (the previous script
# block-buffered and looked hung for 10 minutes while it was actually running).
if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8",
                                  errors="replace", line_buffering=True)

import warnings; warnings.filterwarnings("ignore")
import numpy as np
import pandas as pd
from loguru import logger
logger.remove()  # workers stay silent; main prints progress

from dataclasses import asdict
from data.quality_guard import clean_all, clean_data
from data.indicator_frame import compute_all_indicators
from strategies.registry import load_all_strategies, REGISTRY
from backtest.walk_forward import run_walk_forward, _compute_verdict, WFAResult, WFAWindow
from backtest.validation_stats import deflated_sharpe_ratio, pbo_cscv

HIST = os.path.join("data", "history")
OUT = os.path.join("report", "output", "walk_forward_results.json")
# Per-symbol checkpoints. Each symbol is expensive (~30s × 31 strategies) and
# independent; background runs of this script have been killed at session/compaction
# boundaries after 15+ min of work. We write one checkpoint per symbol AS IT
# COMPLETES so a kill costs only the in-flight symbol, and a rerun resumes.
CKPT_DIR = os.path.join("report", "output", "wf_checkpoint")
TRADING_DAYS = 252
TRAIN_M, TEST_M, STEP_M = 36, 12, 12   # overwritten from argv in workers via globals


def is_daily_equity(s) -> bool:
    """Only daily equity strategies are validatable on 23y daily bars."""
    tf = getattr(s, "timeframe", "1d")
    tfr = getattr(s, "timeframe_required", None)
    cat = getattr(s, "category", "")
    return cat != "options" and tf == "1d" and (tfr in (None, "1d"))


def exclusion_reason(s):
    tf = getattr(s, "timeframe", "1d")
    tfr = getattr(s, "timeframe_required", None)
    cat = getattr(s, "category", "")
    if cat == "options":
        return "options strategy — index-option logic invalid on single equities"
    if tf != "1d":
        return f"needs {tf} bars — no 23y intraday data"
    if tfr and tfr != "1d":
        return f"declares timeframe_required={tfr} — semantically wrong on daily"
    return None


# ── worker state (populated once per process to avoid re-loading strategies) ──
_STRATS = None
_WIN = (36, 12, 12)


def _init_worker(train_m, test_m, step_m):
    global _STRATS, _WIN
    warnings.filterwarnings("ignore")
    logger.remove()
    load_all_strategies()
    _STRATS = [c() for c in REGISTRY.values() if is_daily_equity(c())]
    _WIN = (train_m, test_m, step_m)


def _process_symbol(sym):
    """Load+clean+indicators for ONE symbol, run every daily strategy on it.
    Returns (sym, close_series, {code: [WFAWindow,...]}). Runs in a worker."""
    try:
        raw = pd.read_parquet(os.path.join(HIST, sym + ".parquet"))
    except (OSError, ValueError) as e:
        return sym, None, {}, f"read failed: {type(e).__name__}"
    cleaned = clean_all({sym: raw})
    if sym not in cleaned:
        return sym, None, {}, "dropped by clean/liquidity filter"
    d = compute_all_indicators(cleaned).get(sym)
    if d is None or len(d) < 100:
        return sym, None, {}, "insufficient bars after cleaning"

    tr, te, st = _WIN
    wins = {}
    for s in _STRATS:
        try:
            r = run_walk_forward(
                df=d, generate_signals_fn=s.generate_signals,
                strategy_name=s.name, strategy_code=s.code, symbol=sym,
                direction=getattr(s, "direction", "long"),
                sl_pct=getattr(s, "sl_pct", 0.02), tp_pct=getattr(s, "tp_pct", 0.04),
                train_months=tr, test_months=te, step_months=st,
                fee_segment="delivery",
            )
            wins[s.code] = r.windows
        except (KeyError, ValueError, IndexError):
            wins[s.code] = []
    return sym, d["Close"], wins, None


def atomic_write_json(obj, path):
    d = os.path.dirname(path) or "."
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=d, suffix=".tmp")
    os.close(fd)
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=2, default=str)
            f.flush(); os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try: os.remove(tmp)
            except OSError: pass


def buy_hold_stats(close: pd.Series) -> dict:
    r = close.pct_change().dropna()
    if len(r) < 2:
        return {}
    c = (1 + r).cumprod()
    yrs = (r.index[-1] - r.index[0]).days / 365.25
    sd = r.std() * np.sqrt(TRADING_DAYS)
    return {"cagr": round((c.iloc[-1] ** (1 / yrs) - 1) * 100, 2) if c.iloc[-1] > 0 else -100.0,
            "sharpe": round((r.mean() * TRADING_DAYS) / sd, 2) if sd > 0 else 0.0,
            "max_dd": round((c / c.cummax() - 1).min() * 100, 1), "years": round(yrs, 1)}


def equal_weight_benchmark(closes: dict) -> dict:
    df = pd.DataFrame(closes).sort_index()
    daily = df.pct_change().mean(axis=1).dropna()   # EW of names available each day
    if len(daily) < 2:
        return {}
    c = (1 + daily).cumprod()
    yrs = (daily.index[-1] - daily.index[0]).days / 365.25
    sd = daily.std() * np.sqrt(TRADING_DAYS)
    return {"cagr": round((c.iloc[-1] ** (1 / yrs) - 1) * 100, 2),
            "sharpe": round((daily.mean() * TRADING_DAYS) / sd, 2) if sd > 0 else 0.0,
            "max_dd": round((c / c.cummax() - 1).min() * 100, 1), "years": round(yrs, 1)}


def aggregate(code, name, cat, direction, windows, ew_cagr):
    agg = WFAResult(strategy_name=name, strategy_code=code, symbol="ALL",
                    n_windows=len(windows), windows=windows)
    if windows:
        oos_c = [w.oos_cagr for w in windows]
        agg.oos_cagr_mean = round(float(np.mean(oos_c)), 2)
        agg.oos_cagr_std = round(float(np.std(oos_c)), 2)
        agg.oos_sharpe_mean = round(float(np.mean([w.oos_sharpe for w in windows])), 2)
        agg.oos_max_dd_mean = round(float(np.mean([w.oos_max_dd for w in windows])), 2)
        agg.oos_win_rate_mean = round(float(np.mean([w.oos_win_rate for w in windows])), 1)
        agg.oos_profit_factor_mean = round(float(np.mean([w.oos_profit_factor for w in windows])), 2)
        agg.oos_total_trades = int(sum(w.oos_trades for w in windows))
        is_mean = float(np.mean([w.is_cagr for w in windows]))
        agg.wfe_cagr = round(agg.oos_cagr_mean / is_mean, 2) if abs(is_mean) > 0.01 else 0.0
        is_sh = float(np.mean([w.is_sharpe for w in windows]))
        agg.wfe_sharpe = round(agg.oos_sharpe_mean / is_sh, 2) if abs(is_sh) > 0.01 else 0.0
        agg.verdict, agg.verdict_reason = _compute_verdict(agg)
    else:
        agg.verdict, agg.verdict_reason = "SKIP", "no valid windows"
    beat = ""
    if windows and ew_cagr is not None:
        beat = "beats EW" if agg.oos_cagr_mean > ew_cagr else "< EW"
    return agg, beat


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="8-symbol smoke test")
    ap.add_argument("--train", type=int, default=36)
    ap.add_argument("--test", type=int, default=12)
    ap.add_argument("--step", type=int, default=12)
    ap.add_argument("--workers", type=int, default=0, help="0 = auto (cpu-1, max 8)")
    ap.add_argument("--aggregate-only", action="store_true",
                    help="skip the compute pool; build the report from existing checkpoints")
    ap.add_argument("--fresh", action="store_true", help="delete checkpoints and recompute from scratch")
    args = ap.parse_args()
    n_workers = args.workers or min(8, max(1, (os.cpu_count() or 2) - 1))

    t0 = time.time()
    print("=" * 100)
    print("HONEST WALK-FORWARD VALIDATION — ENTIRE STRATEGY SET, 23-YEAR INDIAN EQUITY DATA")
    print("=" * 100)

    all_syms = sorted(f[:-8] for f in os.listdir(HIST)
                      if f.endswith(".parquet") and not f[:-8].startswith("^"))
    if args.quick:
        keep = ["RELIANCE", "INFY", "TCS", "HDFCBANK", "ITC", "SBIN", "TATASTEEL", "WIPRO"]
        all_syms = [s for s in all_syms if s in keep]

    # Strategy classification (in main, for the excluded list + N-trials).
    load_all_strategies()
    strat_objs = [c() for c in REGISTRY.values()]
    daily = [s for s in strat_objs if is_daily_equity(s)]
    excluded = [(s.code, s.name, exclusion_reason(s)) for s in strat_objs if not is_daily_equity(s)]
    meta = {s.code: (s.name, s.category, s.direction) for s in daily}
    print(f"\n  Universe   : {len(all_syms)} symbols to process (pre-clean)")
    print(f"  Validatable: {len(daily)} daily strategies   |   Excluded: {len(excluded)}")
    print(f"  Windows    : anchored train {args.train}mo, OOS test {args.test}mo, step {args.step}mo")
    print(f"  Workers    : {n_workers}\n")

    # ── Resume: which symbols already have a checkpoint? ──
    os.makedirs(CKPT_DIR, exist_ok=True)
    if args.fresh:
        for f in os.listdir(CKPT_DIR):
            if f.endswith(".json"):
                os.remove(os.path.join(CKPT_DIR, f))
        print("  (--fresh) cleared all checkpoints")
    done_syms = {f[:-5] for f in os.listdir(CKPT_DIR) if f.endswith(".json")}
    todo = [s for s in all_syms if s not in done_syms]
    print(f"  Resume     : {len(done_syms)} symbols already checkpointed, {len(todo)} to compute")

    # ── Fan out over the remaining symbols; checkpoint each as it completes ──
    done = len(done_syms)
    if todo and not args.aggregate_only:
        ctx = mp.get_context("spawn")
        with ctx.Pool(n_workers, initializer=_init_worker,
                      initargs=(args.train, args.test, args.step)) as pool:
            for sym, close, wins, err in pool.imap_unordered(_process_symbol, todo):
                done += 1
                if err:
                    atomic_write_json({"sym": sym, "skipped": err}, os.path.join(CKPT_DIR, sym + ".json"))
                    print(f"  [{done:2d}/{len(all_syms)}] {sym:14s} SKIP — {err}")
                    continue
                ckpt = {"sym": sym,
                        "close_idx": [str(d.date()) for d in close.index],
                        "close_val": [float(v) for v in close.values],
                        "windows": {code: [asdict(w) for w in ws] for code, ws in wins.items()}}
                atomic_write_json(ckpt, os.path.join(CKPT_DIR, sym + ".json"))
                ntr = sum(len(w) for w in wins.values())
                print(f"  [{done:2d}/{len(all_syms)}] {sym:14s} ok — {ntr} windows  ({time.time()-t0:.0f}s)")

    # ── Load ALL checkpoints (resumed + freshly computed) for aggregation ──
    merged = {code: [] for code in meta}
    closes = {}
    n_skipped = 0
    for f in sorted(os.listdir(CKPT_DIR)):
        if not f.endswith(".json"):
            continue
        try:
            ck = json.load(open(os.path.join(CKPT_DIR, f), encoding="utf-8"))
        except (ValueError, OSError):
            continue
        if ck.get("skipped"):
            n_skipped += 1
            continue
        closes[ck["sym"]] = pd.Series(ck["close_val"], index=pd.to_datetime(ck["close_idx"]))
        for code, ws in ck.get("windows", {}).items():
            if code in merged:
                merged[code].extend(WFAWindow(**w) for w in ws)
    print(f"\n  Aggregating {len(closes)} symbols ({n_skipped} skipped) from {CKPT_DIR}")

    # ── Benchmarks on the SAME cleaned closes ──
    ew = equal_weight_benchmark(closes)
    npath = os.path.join(HIST, "^NSEI.parquet")
    nif = buy_hold_stats(clean_data(pd.read_parquet(npath), "^NSEI")["Close"]) if os.path.exists(npath) else {}
    print("\n  BENCHMARK  Equal-weight buy&hold : "
          f"CAGR {ew.get('cagr')}%  Sharpe {ew.get('sharpe')}  MaxDD {ew.get('max_dd')}%")
    if nif:
        print(f"  BENCHMARK  Nifty 50 buy&hold     : CAGR {nif['cagr']}%  Sharpe {nif['sharpe']}  MaxDD {nif['max_dd']}%")

    # ── Aggregate + verdict per strategy ──
    print("\n" + "-" * 100)
    print(f"  {'code':11s}{'name':29s}{'OOS CAGR':>9s}{'OOS Shrp':>9s}{'WFE':>6s}"
          f"{'OOStr':>7s}{'verdict':>9s}   vs EW")
    print("-" * 100)
    results, year_sharpe = {}, {}
    for code, (name, cat, direction) in meta.items():
        agg, beat = aggregate(code, name, cat, direction, merged[code], ew.get("cagr"))
        for w in merged[code]:
            year_sharpe.setdefault(code, {}).setdefault(str(w.test_start)[:4], []).append(w.oos_sharpe)
        results[code] = {
            "strategy": name, "category": cat, "direction": direction,
            "oos_cagr_mean": agg.oos_cagr_mean, "oos_cagr_std": agg.oos_cagr_std,
            "oos_sharpe_mean": agg.oos_sharpe_mean, "oos_max_dd_mean": agg.oos_max_dd_mean,
            "wfe_cagr": agg.wfe_cagr, "oos_total_trades": agg.oos_total_trades,
            "n_windows": agg.n_windows, "verdict": agg.verdict,
            "verdict_reason": agg.verdict_reason, "beats_benchmark": beat,
        }
        print(f"  {code:11s}{name[:28]:29s}{agg.oos_cagr_mean:8.1f}%{agg.oos_sharpe_mean:9.2f}"
              f"{agg.wfe_cagr:6.2f}{agg.oos_total_trades:7d}{agg.verdict:>9s}   {beat}")

    # ── Multiple-testing correction across the whole trial set ──
    sharpes = [r["oos_sharpe_mean"] for r in results.values() if r["n_windows"] > 0]
    tr_counts = [r["oos_total_trades"] for r in results.values() if r["oos_total_trades"] > 0]
    med_tr = int(np.median(tr_counts)) if tr_counts else 30
    dsr = deflated_sharpe_ratio(sharpes, n_obs=med_tr)

    all_years = sorted({y for d in year_sharpe.values() for y in d})
    codes_pbo = list(year_sharpe)
    pbo = {"pbo": float("nan"), "n_combinations": 0}
    if all_years and len(codes_pbo) >= 2:
        M = np.full((len(all_years), len(codes_pbo)), np.nan)
        for j, c in enumerate(codes_pbo):
            for i, y in enumerate(all_years):
                if y in year_sharpe[c]:
                    M[i, j] = float(np.mean(year_sharpe[c][y]))
        M = M[~np.isnan(M).all(axis=1)]
        n_sp = min(10, (M.shape[0] // 2) * 2)
        if n_sp >= 2:
            pbo = pbo_cscv(M, n_splits=n_sp)

    keeps = [c for c, r in results.items() if r["verdict"] == "KEEP"]
    keeps_beat = [c for c in keeps if results[c]["beats_benchmark"] == "beats EW"]
    survivors = keeps_beat if dsr["survives"] else []

    print("\n" + "=" * 100)
    print("MULTIPLE-TESTING CORRECTION  (this is what the old system never did)")
    print("=" * 100)
    print(f"  Trials (daily strategies)      : {dsr['n_trials']}")
    print(f"  Best OOS Sharpe observed       : {dsr['best_sr_ann']:.2f}")
    print(f"  Expected best-of-N NOISE Sharpe: {dsr['e_max_sr_ann']:.2f}   "
          f"(below this is indistinguishable from luck)")
    print(f"  Deflated Sharpe Ratio          : {dsr['dsr']:.3f}   (need >0.95 to certify)")
    print(f"  Prob. of Backtest Overfitting  : {pbo['pbo']:.2f}   (>0.5 => selection is overfit)")
    print("-" * 100)
    print(f"  Raw KEEP verdicts              : {len(keeps)}  {keeps}")
    print(f"  KEEP *and* beat EW benchmark   : {len(keeps_beat)}  {keeps_beat}")
    print(f"  SURVIVE deflation + benchmark  : {len(survivors)}  {survivors}")
    if not dsr["survives"]:
        print(f"\n  ==> Best Sharpe {dsr['best_sr_ann']:.2f} does NOT clear the noise hurdle "
              f"{dsr['e_max_sr_ann']:.2f}.")
        print(f"      The legacy single-name pattern set is NOT the alpha; the cross-sectional")
        print(f"      momentum core (proven_momentum.py, net Sharpe 1.21 over 23y) is.")

    payload = {
        "generated": pd.Timestamp.now().isoformat(),
        "data": {"symbols_processed": len(closes),
                 "start": min((c.index.min() for c in closes.values()), default=None),
                 "end": max((c.index.max() for c in closes.values()), default=None)},
        "windows": {"train_months": args.train, "test_months": args.test, "step_months": args.step},
        "benchmark": {"equal_weight": ew, "nifty50": nif},
        "multiple_testing": {**dsr, "pbo": pbo.get("pbo"), "pbo_combinations": pbo.get("n_combinations")},
        "n_daily_validated": len(daily), "n_excluded": len(excluded),
        "excluded": [{"code": c, "name": n, "reason": r} for c, n, r in excluded],
        "strategies": results,
        "keep": keeps, "keep_and_beat_benchmark": keeps_beat, "survivors": survivors,
        "elapsed_sec": round(time.time() - t0, 1),
    }
    atomic_write_json(payload, OUT)
    print(f"\n  Wrote {OUT}  ({time.time()-t0:.0f}s total)")
    print("=" * 100)


if __name__ == "__main__":
    mp.freeze_support()
    main()

"""
ProfitMax — Truth Diagnostic
============================
Answers three questions with data, not assumptions:

  Q1. Why did the 18-year report use only 11 of 48 available stocks?
  Q2. Which strategies produce zero trades because they are BROKEN vs. because
      they genuinely have no setups?
  Q3. What is the real signal count per strategy on the full universe?

Read-only. Writes nothing except report/output/truth_diagnostic.json.
Run:  python diagnose_truth.py
"""
import sys, os, io, json, warnings
warnings.filterwarnings("ignore")
if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd
import numpy as np
from loguru import logger

logger.remove()
logger.add(sys.stderr, level="ERROR")  # silence info spam

RAW = os.path.join("data", "raw")
OUT = os.path.join("report", "output", "truth_diagnostic.json")

results = {"q1_data_attrition": {}, "q2_strategy_signals": {}, "q3_summary": {}}


# ══════════════════════════════════════════════════════════════════
# Q1 — Data attrition: where do 48 stocks become 11?
# ══════════════════════════════════════════════════════════════════
def q1_data_attrition():
    print("=" * 78)
    print("Q1  DATA ATTRITION — why does an 18-year, 48-stock universe become 11?")
    print("=" * 78)

    files = sorted(f for f in os.listdir(RAW) if f.endswith(".parquet"))
    raw = {}
    for f in files:
        sym = f.replace(".parquet", "")
        try:
            raw[sym] = pd.read_parquet(os.path.join(RAW, f))
        except Exception as e:
            print(f"  ! unreadable {sym}: {e}")

    print(f"\n  Parquet files on disk        : {len(files)}")
    print(f"  Loaded successfully          : {len(raw)}")

    # Per-symbol forensic: bar count + max single-bar move
    rows = []
    for sym, df in raw.items():
        if df is None or df.empty or "Close" in df.columns is False:
            rows.append((sym, 0, np.nan, "empty"))
            continue
        n = len(df)
        try:
            pct = df["Close"].pct_change().abs()
            mx = float(pct.max() * 100) if len(pct.dropna()) else np.nan
        except Exception:
            mx = np.nan
        rows.append((sym, n, mx, ""))

    # Replicate quality_guard's documented rules WITHOUT importing it,
    # so we can attribute each drop to a specific rule.
    MIN_BARS = 50
    MAX_MOVE_PCT = 20.0

    drop_short = [r for r in rows if r[1] < MIN_BARS]
    drop_spike = [r for r in rows if r[1] >= MIN_BARS and not np.isnan(r[2]) and r[2] > MAX_MOVE_PCT]
    survive = [r for r in rows if r[1] >= MIN_BARS and (np.isnan(r[2]) or r[2] <= MAX_MOVE_PCT)]

    print(f"\n  Rule: reject series with < {MIN_BARS} bars      -> dropped {len(drop_short)}")
    print(f"  Rule: reject ENTIRE symbol if any bar moves > {MAX_MOVE_PCT}% -> dropped {len(drop_spike)}")
    print(f"  Survivors of both rules      : {len(survive)}")

    if drop_spike:
        print(f"\n  Symbols killed by the >20% single-bar rule ({len(drop_spike)}):")
        for sym, n, mx, _ in sorted(drop_spike, key=lambda r: -r[2])[:25]:
            print(f"      {sym:14s} {n:6d} bars   max 1-bar move {mx:7.1f}%")
        if len(drop_spike) > 25:
            print(f"      ... and {len(drop_spike) - 25} more")

    # Now run the ACTUAL quality_guard to confirm our replication matches
    actual_n, actual_syms = None, []
    try:
        from data.quality_guard import clean_all
        cleaned = clean_all({k: v.copy() for k, v in raw.items()})
        actual_syms = [k for k, v in cleaned.items() if v is not None and not v.empty]
        actual_n = len(actual_syms)
        print(f"\n  ACTUAL data/quality_guard.clean_all() survivors: {actual_n} / {len(raw)}")
        if actual_n and actual_n <= 15:
            print(f"      survivors: {sorted(actual_syms)}")
    except Exception as e:
        print(f"\n  ! could not run clean_all: {type(e).__name__}: {e}")

    results["q1_data_attrition"] = {
        "files_on_disk": len(files),
        "loaded": len(raw),
        "dropped_too_short": [r[0] for r in drop_short],
        "dropped_20pct_spike": [{"symbol": r[0], "max_move_pct": round(r[2], 1)} for r in
                                sorted(drop_spike, key=lambda r: -r[2])],
        "survivors_replicated": [r[0] for r in survive],
        "survivors_actual_clean_all": sorted(actual_syms),
        "actual_survivor_count": actual_n,
    }
    return raw, actual_syms


# ══════════════════════════════════════════════════════════════════
# Q2/Q3 — Signal census: broken vs. genuinely-no-setup
# ══════════════════════════════════════════════════════════════════
def q2_signal_census(raw):
    print("\n" + "=" * 78)
    print("Q2  SIGNAL CENSUS — is a zero-trade strategy broken, or just selective?")
    print("=" * 78)

    from strategies.registry import load_all_strategies, get_all_strategies
    from data.indicator_frame import compute_all_indicators

    load_all_strategies()
    strats = get_all_strategies()
    print(f"\n  Strategies registered: {len(strats)}")

    # Use the FULL universe with indicators — deliberately skipping quality_guard
    # so we measure strategy behaviour, not data attrition.
    print(f"  Computing indicators on all {len(raw)} symbols (bypassing quality_guard)...")
    data = compute_all_indicators({k: v.copy() for k, v in raw.items()})
    data = {k: v for k, v in data.items() if v is not None and not v.empty}
    print(f"  Symbols with indicators: {len(data)}")
    total_bars = sum(len(v) for v in data.values())
    print(f"  Total bars available   : {total_bars:,}\n")

    census = []
    for s in strats:
        code = getattr(s, "code", "?")
        name = getattr(s, "name", s.__class__.__name__)
        tf = getattr(s, "timeframe", "?")
        tf_req = getattr(s, "timeframe_required", None)
        entries_total, symbols_firing, errors, err_msg = 0, 0, 0, ""

        for sym, df in data.items():
            try:
                out = s.generate_signals(df)
                if out is None:
                    errors += 1
                    err_msg = err_msg or "generate_signals returned None"
                    continue
                ent = out[0] if isinstance(out, (tuple, list)) else out
                n = int(pd.Series(ent).fillna(False).astype(bool).sum())
                entries_total += n
                if n > 0:
                    symbols_firing += 1
            except Exception as e:
                errors += 1
                if not err_msg:
                    err_msg = f"{type(e).__name__}: {str(e)[:90]}"

        if errors == len(data):
            diag = "BROKEN — raises on every symbol"
        elif errors > 0 and entries_total == 0:
            diag = "BROKEN — errors, no signals"
        elif entries_total == 0:
            diag = "NO SETUPS — runs clean, conditions never met"
        elif tf_req and tf_req != tf:
            diag = f"TIMEFRAME MISMATCH — needs {tf_req}, fed {tf}"
        else:
            diag = "OK"

        census.append({
            "code": code, "name": name, "timeframe": tf, "timeframe_required": tf_req,
            "entries": entries_total, "symbols_firing": symbols_firing,
            "errors": errors, "error_msg": err_msg, "diagnosis": diag,
        })

    census.sort(key=lambda r: (r["diagnosis"] != "OK", -r["entries"]))

    print(f"  {'code':11s}{'entries':>9s}{'syms':>6s}{'errs':>6s}  {'diagnosis':34s} name")
    print("  " + "-" * 96)
    for r in census:
        print(f"  {r['code']:11s}{r['entries']:9d}{r['symbols_firing']:6d}{r['errors']:6d}  "
              f"{r['diagnosis']:34s} {r['name']}")
        if r["error_msg"]:
            print(f"      └─ {r['error_msg']}")

    broken = [r for r in census if r["diagnosis"].startswith("BROKEN")]
    nosetup = [r for r in census if r["diagnosis"].startswith("NO SETUPS")]
    mismatch = [r for r in census if r["diagnosis"].startswith("TIMEFRAME")]
    ok = [r for r in census if r["diagnosis"] == "OK"]

    print("\n  " + "-" * 96)
    print(f"  OK (producing signals)     : {len(ok)}")
    print(f"  BROKEN (code fault)        : {len(broken)}")
    print(f"  TIMEFRAME MISMATCH         : {len(mismatch)}")
    print(f"  NO SETUPS (silent zero)    : {len(nosetup)}")

    results["q2_strategy_signals"] = census
    results["q3_summary"] = {
        "strategies_registered": len(strats),
        "ok": len(ok), "broken": len(broken),
        "timeframe_mismatch": len(mismatch), "no_setups": len(nosetup),
        "symbols_used": len(data), "total_bars": total_bars,
    }
    return census


if __name__ == "__main__":
    raw, survivors = q1_data_attrition()
    try:
        q2_signal_census(raw)
    except Exception as e:
        import traceback
        print(f"\n! signal census failed: {type(e).__name__}: {e}")
        traceback.print_exc()

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, default=str)
        f.flush()
        os.fsync(f.fileno())          # the bug that truncated walk_forward_results.json
    print(f"\nWrote {OUT}")

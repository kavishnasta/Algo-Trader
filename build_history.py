"""
ProfitMax — Long-History Data Builder
=====================================
Replaces the fragile cache in data/pull_nse_data.py.

Fixes the specific failure that destroyed the 18-year dataset:
  a short re-download silently OVERWROTE a long cache, making every
  downstream report permanently unreproducible.

Guarantees:
  1. NEVER shrinks a cache. A download covering less history than what is
     already on disk is rejected, not written.
  2. Every symbol carries a sidecar manifest: actual date range, bar count,
     download timestamp, source. Reports can assert against it.
  3. Atomic writes (temp file + fsync + replace) so a kill mid-write cannot
     leave a truncated file — the bug that produced an 88-byte
     walk_forward_results.json.
  4. Writes to data/history/ — leaves the existing data/raw/ untouched.

Usage:
    python build_history.py                  # Nifty 50, max history
    python build_history.py --universe 200   # Nifty 200 (wider, for breadth)
    python build_history.py --verify         # audit existing cache only
"""
import os, sys, io, json, time, argparse, tempfile
from datetime import datetime, timezone

if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd

HIST_DIR = os.path.join("data", "history")
MANIFEST = os.path.join(HIST_DIR, "_manifest.json")

# ── Nifty 50 (current constituents). Survivorship-aware note below. ──
NIFTY50 = [
    "ADANIENT", "ADANIPORTS", "APOLLOHOSP", "ASIANPAINT", "AXISBANK", "BAJAJ-AUTO",
    "BAJAJFINSV", "BAJFINANCE", "BEL", "BHARTIARTL", "CIPLA", "COALINDIA", "DRREDDY",
    "EICHERMOT", "ETERNAL", "GRASIM", "HCLTECH", "HDFCBANK", "HDFCLIFE", "HEROMOTOCO",
    "HINDALCO", "HINDUNILVR", "ICICIBANK", "INDUSINDBK", "INFY", "ITC", "JIOFIN",
    "JSWSTEEL", "KOTAKBANK", "LT", "M&M", "MARUTI", "NESTLEIND", "NTPC", "ONGC",
    "POWERGRID", "RELIANCE", "SBILIFE", "SBIN", "SHRIRAMFIN", "SUNPHARMA", "TATACONSUM",
    "TATAMOTORS", "TATASTEEL", "TCS", "TECHM", "TITAN", "TRENT", "ULTRACEMCO", "WIPRO",
]

# Names that HAVE BEEN in the Nifty 50 and were removed or merged. Including
# them is a partial survivorship correction: without these, any backtest is
# measuring "stocks that were good enough to still be in the index today".
FORMER_CONSTITUENTS = [
    "HDFC", "LTI", "MINDTREE", "SHREECEM", "UPL", "IOC", "GAIL", "BPCL", "VEDL",
    "ZEEL", "DIVISLAB", "BRITANNIA", "DABUR", "BOSCHLTD", "ACC", "AMBUJACEM",
    "TATAPOWER", "IDEA", "PNB", "BANKBARODA", "CANBK", "NMDC", "SAIL", "MOTHERSON",
    "LUPIN", "AUROPHARMA", "CADILAHC", "GLENMARK", "PIDILITIND", "MCDOWELL-N",
    "SIEMENS", "HAVELLS", "DLF", "UNITECH", "SUZLON", "RCOM", "RPOWER", "JPASSOCIAT",
]

BENCHMARKS = ["^NSEI", "^NSEBANK", "^INDIAVIX", "^CRSLDX"]


def _atomic_write_parquet(df: pd.DataFrame, path: str):
    """Write parquet atomically — a kill mid-write cannot corrupt the target."""
    d = os.path.dirname(path)
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=d, suffix=".tmp")
    os.close(fd)
    try:
        df.to_parquet(tmp)
        # fsync needs a writable handle; Windows raises EBADF on a read handle.
        # os.replace() below is atomic regardless, so fsync is best-effort.
        try:
            with open(tmp, "r+b") as f:
                os.fsync(f.fileno())
        except OSError:
            pass
        os.replace(tmp, path)          # atomic on POSIX and NTFS
    finally:
        if os.path.exists(tmp):
            try: os.remove(tmp)
            except OSError: pass


def _atomic_write_json(obj, path: str):
    d = os.path.dirname(path)
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=d, suffix=".tmp")
    os.close(fd)
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=2, default=str)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try: os.remove(tmp)
            except OSError: pass


def load_manifest() -> dict:
    if os.path.exists(MANIFEST):
        try:
            with open(MANIFEST, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"symbols": {}, "created": datetime.now(timezone.utc).isoformat()}


def existing_coverage(symbol: str):
    """Return (bars, start, end) already cached, or None."""
    p = os.path.join(HIST_DIR, f"{symbol}.parquet")
    if not os.path.exists(p):
        return None
    try:
        df = pd.read_parquet(p)
        if df is None or df.empty:
            return None
        return len(df), df.index.min(), df.index.max()
    except Exception:
        return None


def download_symbol(symbol: str, is_index: bool = False, retries: int = 3):
    """Download max available daily history. Returns DataFrame or None."""
    import yfinance as yf
    ticker = symbol if is_index else f"{symbol}.NS"
    for attempt in range(retries):
        try:
            df = yf.download(ticker, period="max", interval="1d",
                             auto_adjust=True, progress=False, threads=False)
            if df is None or df.empty:
                time.sleep(0.6 * (attempt + 1))
                continue
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = [c[0] for c in df.columns]
            df = df[~df.index.duplicated(keep="last")].sort_index()
            df = df.dropna(subset=["Close"])
            if df.index.tz is None:
                df.index = df.index.tz_localize("Asia/Kolkata")
            else:
                df.index = df.index.tz_convert("Asia/Kolkata")
            return df
        except Exception as e:
            if attempt == retries - 1:
                print(f"      ! {symbol}: {type(e).__name__}: {str(e)[:70]}")
            time.sleep(0.8 * (attempt + 1))
    return None


def build(symbols, label: str, is_index: bool = False):
    manifest = load_manifest()
    os.makedirs(HIST_DIR, exist_ok=True)

    stats = {"written": 0, "kept_longer": 0, "failed": 0, "skipped_short": 0}
    print(f"\n{'='*78}\n{label}  ({len(symbols)} symbols)\n{'='*78}")

    for i, sym in enumerate(symbols, 1):
        prior = existing_coverage(sym)
        df = download_symbol(sym, is_index=is_index)

        if df is None or len(df) < 200:
            n = 0 if df is None else len(df)
            print(f"  [{i:3d}/{len(symbols)}] {sym:14s} FAILED or too short ({n} bars)")
            stats["failed"] += 1
            continue

        # ── THE GUARANTEE: never shrink a cache ──
        if prior is not None:
            prior_bars, prior_start, prior_end = prior
            if len(df) < prior_bars:
                print(f"  [{i:3d}/{len(symbols)}] {sym:14s} REJECTED shorter download "
                      f"({len(df)} < cached {prior_bars}) — cache preserved")
                stats["kept_longer"] += 1
                continue

        path = os.path.join(HIST_DIR, f"{sym}.parquet")
        _atomic_write_parquet(df, path)
        yrs = (df.index.max() - df.index.min()).days / 365.25
        manifest["symbols"][sym] = {
            "bars": len(df),
            "start": str(df.index.min())[:10],
            "end": str(df.index.max())[:10],
            "years": round(yrs, 1),
            "downloaded": datetime.now(timezone.utc).isoformat(),
            "source": "yfinance",
            "is_index": is_index,
        }
        stats["written"] += 1
        print(f"  [{i:3d}/{len(symbols)}] {sym:14s} {len(df):6d} bars  "
              f"{str(df.index.min())[:10]} -> {str(df.index.max())[:10]}  ({yrs:.1f}y)")

        if i % 10 == 0:
            _atomic_write_json(manifest, MANIFEST)
        time.sleep(0.25)

    _atomic_write_json(manifest, MANIFEST)
    print(f"\n  written={stats['written']}  cache-preserved={stats['kept_longer']}  failed={stats['failed']}")
    return stats


def verify():
    """Audit the cache and report honest coverage."""
    manifest = load_manifest()
    syms = manifest.get("symbols", {})
    if not syms:
        print("No manifest found. Run without --verify to build.")
        return
    rows = sorted(syms.items(), key=lambda kv: kv[1]["bars"])
    print(f"\n{'='*78}\nCACHE AUDIT — data/history/\n{'='*78}")
    print(f"{'symbol':14s}{'bars':>7s}{'years':>7s}  start        end")
    for s, m in rows:
        print(f"{s:14s}{m['bars']:7d}{m['years']:7.1f}  {m['start']}   {m['end']}")
    yrs = [m["years"] for m in syms.values()]
    bars = [m["bars"] for m in syms.values()]
    print(f"\n  symbols={len(syms)}")
    print(f"  years : min={min(yrs):.1f}  median={sorted(yrs)[len(yrs)//2]:.1f}  max={max(yrs):.1f}")
    print(f"  bars  : min={min(bars)}     median={sorted(bars)[len(bars)//2]}     max={max(bars)}")
    usable = [s for s, m in syms.items() if m["years"] >= 15]
    print(f"  symbols with >=15y history: {len(usable)}")
    print(f"\n  A strategy validated on <15y has seen too few regimes to trust.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true", help="audit cache, download nothing")
    ap.add_argument("--include-former", action="store_true", default=True,
                    help="include former index constituents (survivorship correction)")
    args = ap.parse_args()

    if args.verify:
        verify()
        sys.exit(0)

    t0 = time.time()
    build(BENCHMARKS, "BENCHMARKS & VIX", is_index=True)
    build(NIFTY50, "NIFTY 50 — current constituents")
    if args.include_former:
        build(FORMER_CONSTITUENTS, "FORMER CONSTITUENTS — survivorship correction")
    print(f"\nTotal elapsed: {time.time()-t0:.0f}s")
    verify()

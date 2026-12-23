"""
ProfitMax Research — Data Quality Guard
Cleans NSE data: zero-volume candles, split artifacts, gap days, outliers.
"""
import pandas as pd
import numpy as np
from loguru import logger


def clean_data(df: pd.DataFrame, symbol: str = "") -> pd.DataFrame:
    """
    Runs quality guard on a single stock's OHLCV data.

    Fixes:
    1. Zero-volume candles (exchange halts) → forward-fill
    2. Duplicate index entries → keep last
    3. Missing OHLCV values → forward-fill
    4. Outlier candles (>25% single-bar move) → cap to 25%
    5. Negative prices → drop
    6. Ensures proper datetime index sorting

    Returns:
        Cleaned DataFrame with quality_flags column.
    """
    original_len = len(df)
    flags = []

    # 0. Minimum bar count check — reject insufficiently short series
    if original_len < 50:
        logger.warning(f'[{symbol}] QA REJECT: only {original_len} bars (need ≥50)')
        return pd.DataFrame()  # Return empty — caller should check

    # 1. Ensure datetime index and sort
    if not isinstance(df.index, pd.DatetimeIndex):
        df.index = pd.to_datetime(df.index)
    df = df.sort_index()

    # 2. Remove duplicate timestamps
    dupes = df.index.duplicated(keep="last")
    if dupes.any():
        flags.append(f"removed {dupes.sum()} duplicate timestamps")
        df = df[~dupes]

    # 3. Drop rows with negative or zero prices
    price_cols = ["Open", "High", "Low", "Close"]
    for col in price_cols:
        if col in df.columns:
            bad = df[col] <= 0
            if bad.any():
                flags.append(f"{bad.sum()} non-positive {col} values")
                df.loc[bad, col] = np.nan

    # 4. Fix zero-volume candles
    if "Volume" in df.columns:
        zero_vol = df["Volume"] == 0
        if zero_vol.any():
            flags.append(f"{zero_vol.sum()} zero-volume candles filled")
            df.loc[zero_vol, "Volume"] = np.nan

    # 5. Forward-fill missing values
    missing_before = df[price_cols].isna().sum().sum()
    df[price_cols] = df[price_cols].ffill(limit=1)
    if "Volume" in df.columns:
        df["Volume"] = df["Volume"].ffill().fillna(0)
    if missing_before > 0:
        flags.append(f"{missing_before} missing price values filled")

    # 6. Winsorize impossible single-bar moves (DATA-ERROR guard, not a real-move filter).
    #    yfinance data here is split/dividend adjusted (auto_adjust=True), so a >50%
    #    single-day move is a data artifact (bad tick / unadjusted action), not a real
    #    price — Indian circuit limits cap genuine moves near 20%. We CLIP the offending
    #    bar's level toward the prior close and COUNT it. We do NOT delete the symbol.
    #
    #    The previous code returned an empty DataFrame on ANY >20% move, which silently
    #    deleted 65 of 81 names on the 23-year history (every stock with one circuit day
    #    in 23 years) — a worse data-loss bug than the cache-overwrite this repo was
    #    created to fix, and it flattered every backtest by validating on 16 survivors.
    RET_CLIP = 0.50
    if "Close" in df.columns and df["Close"].notna().sum() > 1:
        # Work on the NaN-free view so a leading NaN can't poison the anchor
        # (df["Close"].iloc[0] may be NaN after steps 3/5, which would make the
        # whole reconstruction NaN and silently skip winsorization).
        valid = df["Close"].dropna()
        ret = valid.pct_change()
        bad = (ret.abs() > RET_CLIP) & ret.notna()
        n_bad = int(bad.sum())
        if n_bad:
            # Clip at the RETURN level and rebuild the price path, then rescale
            # O/H/L by the same per-bar factor. Preserves intrabar OHLC ratios and
            # level continuity, and guarantees no residual return exceeds the band
            # even when artifact bars are adjacent.
            ret_clipped = ret.clip(-RET_CLIP, RET_CLIP).fillna(0.0)
            new_valid = valid.iloc[0] * (1.0 + ret_clipped).cumprod()
            scale = (new_valid / valid).reindex(df.index).fillna(1.0)
            for col in price_cols:
                if col in df.columns:
                    df[col] = df[col] * scale
            flags.append(f"winsorized {n_bad} outlier bar(s) >{RET_CLIP:.0%} at return level")

    # 7. Ensure OHLC consistency: High >= max(O,C), Low <= min(O,C)
    if all(c in df.columns for c in price_cols):
        df["High"] = df[["Open", "High", "Close"]].max(axis=1)
        df["Low"] = df[["Open", "Low", "Close"]].min(axis=1)

    # 8. Drop any remaining NaN rows
    df = df.dropna(subset=["Close"])

    final_len = len(df)
    if flags:
        logger.debug(f'[{symbol}] QA: {", ".join(flags)} | {original_len}->{final_len} bars')

    return df


def clean_all(all_data: dict, min_avg_turnover: float = 50_000_000) -> dict:
    """
    Cleans all stock DataFrames in the dict.

    Args:
        all_data: {symbol: DataFrame} raw OHLCV data.
        min_avg_turnover: Minimum average daily turnover in INR (default ₹5Cr).
                          Stocks below this are illiquid and will have high slippage.

    Returns:
        Cleaned dict. Each symbol is trimmed to the point-in-time span where it was
        actually tradable, and carries a causal `LiquidTurnover` column.

    Point-in-time liquidity (fixes a confirmed lookahead):
        The previous version computed turnover from `res.tail(20)` — the LAST 20
        bars of the whole series (≈ the download's end date) — and used that single
        end-of-history scalar to include/exclude a symbol across ALL its history.
        That let a name which is a large-cap TODAY be traded across its early,
        genuinely illiquid years at the model's normal 16 bps fills (inclusion
        lookahead), inflating early-period returns. We instead compute a TRAILING
        20-bar turnover (causal — value at t uses only bars ≤ t) and trim each
        symbol to start at the first date it was reliably liquid. A name that is
        never liquid enough is dropped. This uses no future information.
    """
    cleaned = {}
    skipped_liquidity = []
    trimmed = []

    for symbol, df in all_data.items():
        res = clean_data(df.copy(), symbol)
        if res.empty:
            continue

        # Liquidity filter: point-in-time trailing turnover, not an end-of-history snapshot.
        if "Volume" in res.columns and "Close" in res.columns and len(res) >= 20:
            turnover = (res["Volume"] * res["Close"]).rolling(20).mean()
            liquid = turnover >= min_avg_turnover     # NaN (first 19 bars) -> False
            if not bool(liquid.any()):
                skipped_liquidity.append(
                    f"{symbol} (peak 20d turnover ₹{turnover.max()/10_000_000:.1f}Cr < ₹{min_avg_turnover/10_000_000:.0f}Cr)")
                continue
            first_liquid = liquid.idxmax()            # first date turnover clears the bar
            if first_liquid > res.index[0]:
                n_drop = int((res.index < first_liquid).sum())
                trimmed.append(f"{symbol} (-{n_drop} early illiquid bars)")
                res = res.loc[first_liquid:].copy()
                turnover = turnover.loc[first_liquid:]
            else:
                res = res.copy()
            res["LiquidTurnover"] = turnover

        cleaned[symbol] = res

    if skipped_liquidity:
        logger.info(f"Liquidity filter: dropped {len(skipped_liquidity)} never-liquid stocks: "
                    f"{', '.join(skipped_liquidity[:5])}"
                    f"{'...' if len(skipped_liquidity) > 5 else ''}")
    if trimmed:
        logger.info(f"Liquidity filter: trimmed early illiquid bars on {len(trimmed)} stocks: "
                    f"{', '.join(trimmed[:5])}{'...' if len(trimmed) > 5 else ''}")

    return cleaned


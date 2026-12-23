"""
ProfitMax Research — NSE Data Downloader
Downloads daily OHLCV for Nifty50 stocks via yfinance.
Note: yfinance limits 15m data to 60 days. Daily data supports 5+ years.
"""
import os
import time
import pandas as pd
import yfinance as yf
from loguru import logger

# Full Nifty50 constituent list (NSE symbols)
NIFTY50_SYMBOLS = [
    "RELIANCE", "TCS", "HDFCBANK", "ICICIBANK", "INFY",
    "HINDUNILVR", "ITC", "SBIN", "BHARTIARTL", "KOTAKBANK",
    "LT", "AXISBANK", "ASIANPAINT", "HCLTECH", "MARUTI",
    "SUNPHARMA", "TITAN", "BAJFINANCE", "WIPRO", "ULTRACEMCO",
    "NESTLEIND", "ONGC", "NTPC", "POWERGRID", "TATAMOTORS",
    "JSWSTEEL", "TATASTEEL", "ADANIENT", "ADANIPORTS", "TECHM",
    "BAJAJFINSV", "HDFCLIFE", "SBILIFE", "INDUSINDBK", "DIVISLAB",
    "DRREDDY", "CIPLA", "BRITANNIA", "APOLLOHOSP", "EICHERMOT",
    "COALINDIA", "BPCL", "GRASIM", "TATACONSUM", "HEROMOTOCO",
    "BAJAJ-AUTO", "HINDALCO", "LTI", "SHRIRAMFIN", "ETERNAL"
]


def _write_if_not_shorter(df, out_path: str, symbol: str) -> bool:
    """
    Atomically write `df` to `out_path` unless the file already there covers MORE
    history. Returns True if written, False if the existing cache was preserved.

    This is a hard guarantee, not a heuristic. The live engine scans with
    period='6mo'; without this guard every scan silently truncated the research
    dataset and destroyed the reproducibility of every backtest built on it.
    """
    import tempfile
    try:
        if os.path.exists(out_path):
            prior = pd.read_parquet(out_path)
            if prior is not None and not prior.empty and len(prior) > len(df):
                logger.debug(
                    f'[{symbol}] cache preserved: on-disk {len(prior)} bars '
                    f'> download {len(df)} bars'
                )
                return False
    except Exception as e:
        logger.warning(f'[{symbol}] could not read existing cache ({e}) — overwriting')

    d = os.path.dirname(out_path) or "."
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=d, suffix=".tmp")
    os.close(fd)
    try:
        df.to_parquet(tmp)
        os.replace(tmp, out_path)          # atomic; a kill cannot truncate the target
        return True
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def download_nifty50_data(
    symbols=None,
    period="5y",
    interval="1d",
    output_dir="data/raw",
    max_retries=3
):
    """
    Downloads OHLCV data for Nifty50 stocks.

    Args:
        symbols: List of NSE symbols. Defaults to NIFTY50_SYMBOLS.
        period: yfinance period string ('1y', '2y', '5y', 'max').
        interval: yfinance interval ('1d', '1h', '15m').
                  Note: 15m limited to ~60 days by Yahoo.
        output_dir: Directory to save parquet files.
        max_retries: Retry count for failed downloads.

    Returns:
        dict: {symbol: DataFrame} for successfully downloaded stocks.
    """
    if symbols is None:
        symbols = NIFTY50_SYMBOLS

    os.makedirs(output_dir, exist_ok=True)
    all_data = {}
    failed = []

    logger.info(f'Downloading {len(symbols)} stocks | Period: {period} | Interval: {interval}')
    logger.info(f'Output: {os.path.abspath(output_dir)}')

    for i, symbol in enumerate(symbols):
        ticker = f"{symbol}.NS"
        logger.debug(f'[{i+1}/{len(symbols)}] {ticker}...')

        for attempt in range(max_retries):
            try:
                df = yf.download(
                    ticker,
                    period=period,
                    interval=interval,
                    progress=False,
                    auto_adjust=True
                )
                if df is None or df.empty:
                    raise ValueError("Empty DataFrame returned")

                # Flatten multi-level columns if present
                if isinstance(df.columns, pd.MultiIndex):
                    df.columns = df.columns.get_level_values(0)

                if df.index.tz is None:
                    df.index = df.index.tz_localize('Asia/Kolkata')
                else:
                    df.index = df.index.tz_convert('Asia/Kolkata')

                df.index.name = "Date"
                df["Symbol"] = symbol

                # Save to parquet — NEVER shrink an existing cache.
                # A short live scan (period='6mo') previously overwrote a 30-year
                # cache here, making every downstream report unreproducible.
                out_path = os.path.join(output_dir, f"{symbol}.parquet")
                if not _write_if_not_shorter(df, out_path, symbol):
                    # Cache on disk covers more history — load and use that instead.
                    try:
                        df = pd.read_parquet(out_path)
                    except Exception:
                        pass
                all_data[symbol] = df
                logger.debug(f'[{ticker}] OK — {len(df)} bars')
                break

            except Exception as e:
                if attempt < max_retries - 1:
                    time.sleep(1)
                else:
                    logger.warning(f'[{ticker}] FAIL: {e}')
                    failed.append(symbol)

        # Rate limiting — avoid Yahoo throttling
        time.sleep(0.3)

    logger.info(f'Summary: {len(all_data)} downloaded, {len(failed)} failed')
    if failed:
        logger.warning(f'Failed: {failed}')

    return all_data


def load_cached_data(data_dir="data/raw"):
    """Loads previously downloaded parquet files."""
    all_data = {}
    if not os.path.exists(data_dir):
        return all_data
    for f in os.listdir(data_dir):
        if f.endswith(".parquet"):
            symbol = f.replace(".parquet", "")
            all_data[symbol] = pd.read_parquet(os.path.join(data_dir, f))
    logger.info(f'Loaded {len(all_data)} stocks from cache')
    return all_data


if __name__ == "__main__":
    download_nifty50_data(period="1y", interval="1d")

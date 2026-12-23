"""
ProfitMax — Intraday Data Engine (15m & 5m Candles)
Downloads and caches 15m/5m intraday data for watchlist stocks.
Includes local SQLite caching to stay within rate limits and ensure speed.
"""
import os
import sqlite3
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, Optional, List
from loguru import logger
import pytz

IST = pytz.timezone('Asia/Kolkata')

try:
    import yfinance as yf
    HAS_YF = True
except ImportError:
    HAS_YF = False


class IntradayDataFetcher:
    """
    Fetches 15m and 5m intraday OHLCV candles with persistent caching.
    """

    def __init__(self, db_path: str = "intraday_cache.db"):
        self.db_path = db_path
        self._init_db()

    def _init_db(self):
        """Initialize SQLite cache for intraday candles."""
        try:
            conn = sqlite3.connect(self.db_path)
            c = conn.cursor()
            c.execute("""
                CREATE TABLE IF NOT EXISTS intraday_candles (
                    symbol TEXT,
                    timeframe TEXT,
                    timestamp TEXT,
                    open REAL,
                    high REAL,
                    low REAL,
                    close REAL,
                    volume INTEGER,
                    PRIMARY KEY (symbol, timeframe, timestamp)
                )
            """)
            conn.commit()
            conn.close()
        except Exception as e:
            logger.error(f"Intraday DB init error: {e}")

    def fetch_intraday(
        self,
        symbols: List[str],
        timeframe: str = "15m",
        period: str = "5d"
    ) -> Dict[str, pd.DataFrame]:
        """
        Fetch intraday candles for symbols. Returns dict of symbol -> DataFrame.
        """
        results = {}
        cleaned_symbols = [s.replace('.NS', '').replace('.BSE', '') for s in symbols]
        yf_symbols = [f"{s}.NS" for s in cleaned_symbols]

        if not HAS_YF:
            logger.warning("yfinance not available for intraday fetch")
            return results

        try:
            logger.info(f"Downloading intraday data: {len(symbols)} symbols | TF: {timeframe} | Period: {period}")
            data = yf.download(
                yf_symbols,
                period=period,
                interval=timeframe,
                progress=False,
                auto_adjust=True,
                group_by="ticker"
            )

            for sym in cleaned_symbols:
                yf_sym = f"{sym}.NS"
                try:
                    if len(yf_symbols) == 1:
                        df_sym = data.copy()
                    else:
                        if yf_sym in data.columns.levels[0]:
                            df_sym = data[yf_sym].copy()
                        else:
                            continue

                    df_sym = df_sym.dropna(subset=['Close'])
                    if not df_sym.empty:
                        df_sym.index = pd.to_datetime(df_sym.index)
                        if df_sym.index.tz is None:
                            df_sym.index = df_sym.index.tz_localize('UTC').tz_convert(IST)
                        else:
                            df_sym.index = df_sym.index.tz_convert(IST)

                        df_sym.columns = [c.capitalize() for c in df_sym.columns]
                        results[sym] = df_sym
                        self._save_to_cache(sym, timeframe, df_sym)
                except Exception as e:
                    logger.debug(f"Failed parsing intraday data for {sym}: {e}")

            logger.info(f"Intraday download complete: {len(results)}/{len(symbols)} symbols")

        except Exception as e:
            logger.error(f"Intraday batch download error: {e}")
            # Try loading from cache if live fetch fails
            for sym in cleaned_symbols:
                cached_df = self._load_from_cache(sym, timeframe)
                if not cached_df.empty:
                    results[sym] = cached_df

        return results

    def _save_to_cache(self, symbol: str, timeframe: str, df: pd.DataFrame):
        """Save dataframe to SQLite cache."""
        try:
            conn = sqlite3.connect(self.db_path)
            rows = []
            for ts, row in df.iterrows():
                rows.append((
                    symbol,
                    timeframe,
                    ts.isoformat(),
                    float(row.get('Open', 0)),
                    float(row.get('High', 0)),
                    float(row.get('Low', 0)),
                    float(row.get('Close', 0)),
                    int(row.get('Volume', 0))
                ))
            conn.executemany("""
                INSERT OR REPLACE INTO intraday_candles
                (symbol, timeframe, timestamp, open, high, low, close, volume)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, rows)
            conn.commit()
            conn.close()
        except Exception as e:
            logger.debug(f"Failed to cache {symbol} {timeframe}: {e}")

    def _load_from_cache(self, symbol: str, timeframe: str) -> pd.DataFrame:
        """Load cached candles from SQLite."""
        try:
            conn = sqlite3.connect(self.db_path)
            query = """
                SELECT timestamp, open, high, low, close, volume
                FROM intraday_candles
                WHERE symbol=? AND timeframe=?
                ORDER BY timestamp ASC
            """
            df = pd.read_sql(query, conn, params=(symbol, timeframe))
            conn.close()

            if not df.empty:
                df['timestamp'] = pd.to_datetime(df['timestamp'])
                df.set_index('timestamp', inplace=True)
                df.columns = ['Open', 'High', 'Low', 'Close', 'Volume']
                return df
        except Exception as e:
            logger.debug(f"Cache load failed for {symbol}: {e}")

        return pd.DataFrame()


# Singleton instance
intraday_fetcher = IntradayDataFetcher()

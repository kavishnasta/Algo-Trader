"""
ProfitMax — Live Data Feed (LTP Cache)
Real-time price engine that serves as the source of truth for LTP.
Supports multiple data sources with automatic fallback:
  1. AliceBlue Websocket (real-time, no delay)
  2. yfinance 1-minute data (15-min delay, current fallback)
  3. Manual/API price injection

This module provides a singleton `live_feed` that any component
can query for the latest price of any NSE symbol.
"""
import time
import threading
from datetime import datetime, timedelta
from typing import Dict, Optional, Tuple
from loguru import logger
import pytz

IST = pytz.timezone('Asia/Kolkata')

try:
    import yfinance as yf
    HAS_YF = True
except ImportError:
    HAS_YF = False


class LiveFeed:
    """
    Centralized live price cache. All components use this
    instead of making independent yfinance calls.
    """

    def __init__(self):
        self._ltp_cache: Dict[str, Tuple[float, datetime]] = {}
        self._cache_ttl_seconds = 30  # 30s cache for yfinance
        self._ws_connected = False
        self._lock = threading.Lock()
        self._alice_ws = None

    def get_ltp(self, symbol: str, fallback: float = 0.0) -> float:
        """
        Get latest price for a symbol.
        Checks cache first, falls back to yfinance if stale.
        """
        clean = symbol.replace('.NS', '').replace('.BSE', '')
        yf_sym = f"{clean}.NS"

        # Check cache
        with self._lock:
            if clean in self._ltp_cache:
                price, ts = self._ltp_cache[clean]
                age = (datetime.now() - ts).total_seconds()
                if age < self._cache_ttl_seconds:
                    return price

        # Fetch fresh price
        price = self._fetch_yf(yf_sym, fallback)
        if price > 0:
            with self._lock:
                self._ltp_cache[clean] = (price, datetime.now())
        return price

    def get_ltp_batch(self, symbols: list) -> Dict[str, float]:
        """Get LTP for multiple symbols efficiently."""
        result = {}
        stale = []

        # Check cache for all symbols
        with self._lock:
            for sym in symbols:
                clean = sym.replace('.NS', '').replace('.BSE', '')
                if clean in self._ltp_cache:
                    price, ts = self._ltp_cache[clean]
                    if (datetime.now() - ts).total_seconds() < self._cache_ttl_seconds:
                        result[clean] = price
                        continue
                stale.append(clean)

        # Batch fetch stale symbols via yfinance
        if stale:
            yf_symbols = [f"{s}.NS" for s in stale]
            try:
                import yfinance as yf
                data = yf.download(
                    yf_symbols, period="1d", interval="1m",
                    progress=False, auto_adjust=True, group_by="ticker"
                )
                for sym in stale:
                    try:
                        yf_sym = f"{sym}.NS"
                        if len(yf_symbols) == 1:
                            price = float(data['Close'].dropna().iloc[-1])
                        else:
                            price = float(data[yf_sym]['Close'].dropna().iloc[-1])
                        result[sym] = price
                        with self._lock:
                            self._ltp_cache[sym] = (price, datetime.now())
                    except Exception:
                        result[sym] = 0.0
            except Exception as e:
                logger.warning(f"Batch LTP fetch failed: {e}")
                for sym in stale:
                    result[sym] = 0.0

        return result

    def set_ltp(self, symbol: str, price: float):
        """Manually inject a price (e.g., from websocket callback)."""
        clean = symbol.replace('.NS', '').replace('.BSE', '')
        with self._lock:
            self._ltp_cache[clean] = (price, datetime.now())

    def _fetch_yf(self, yf_symbol: str, fallback: float) -> float:
        """Fetch latest price from yfinance 1-min data."""
        if not HAS_YF:
            return fallback
        try:
            ticker = yf.Ticker(yf_symbol)
            hist = ticker.history(period="1d", interval="1m")
            if hist is not None and len(hist) > 0:
                return float(hist['Close'].iloc[-1])
        except Exception as e:
            logger.debug(f"yfinance LTP fetch failed for {yf_symbol}: {e}")
        return fallback

    # ─── AliceBlue Websocket Integration ───

    def connect_aliceblue_ws(self, user_id: str, session_token: str, symbols: list):
        """
        Connect to AliceBlue ANT Websocket for real-time LTP.
        This replaces the yfinance polling with sub-second updates.
        """
        try:
            from pya3 import Aliceblue
            
            alice = Aliceblue(user_id=user_id, api_key=session_token)
            
            # Map symbols to instrument tokens
            instrument_tokens = []
            for sym in symbols:
                clean = sym.replace('.NS', '')
                try:
                    instrument = alice.get_instrument_by_symbol('NSE', f'{clean}-EQ')
                    if instrument:
                        instrument_tokens.append(instrument)
                except Exception:
                    continue

            if not instrument_tokens:
                logger.warning("No instrument tokens resolved for websocket")
                return

            def on_tick(ws, tick):
                """Callback for each price tick from AliceBlue."""
                try:
                    symbol = tick.get('tk', '')
                    ltp = float(tick.get('lp', 0))
                    if symbol and ltp > 0:
                        self.set_ltp(symbol, ltp)
                        self._cache_ttl_seconds = 300  # Extend TTL when WS active
                except Exception:
                    pass

            def on_connect(ws):
                self._ws_connected = True
                self._cache_ttl_seconds = 300  # WS prices are real-time
                logger.info(f"AliceBlue WS connected — streaming {len(instrument_tokens)} symbols")
                alice.subscribe(instrument_tokens)

            def on_close(ws):
                self._ws_connected = False
                self._cache_ttl_seconds = 30  # Fall back to yfinance TTL
                logger.warning("AliceBlue WS disconnected — falling back to yfinance")

            alice.start_websocket(
                subscribe_callback=on_tick,
                socket_open_callback=on_connect,
                socket_close_callback=on_close,
                run_in_background=True,
            )
            self._alice_ws = alice
            logger.info("AliceBlue websocket initialization started")

        except ImportError:
            logger.info("pya3 not installed — using yfinance for LTP. Install: pip install pya3")
        except Exception as e:
            logger.error(f"AliceBlue WS connection failed: {e}")

    @property
    def is_realtime(self) -> bool:
        """Whether we're getting real-time data (websocket) or delayed (yfinance)."""
        return self._ws_connected

    def get_status(self) -> dict:
        """Current feed status for dashboard display."""
        return {
            "source": "AliceBlue WS" if self._ws_connected else "yfinance (15m delay)",
            "is_realtime": self._ws_connected,
            "cached_symbols": len(self._ltp_cache),
            "cache_ttl": self._cache_ttl_seconds,
        }


# Singleton
live_feed = LiveFeed()

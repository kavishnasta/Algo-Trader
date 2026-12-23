"""
ProfitMax v4 — RegimeMaster
Single source of truth for market regime. Every strategy checks this before firing.
Cached for 15 minutes. Controls tradeable state, allowed strategies, and position sizing.
"""
import os
import json
import time
from datetime import datetime, time as dt_time
from typing import Dict, Any, Tuple, Optional
import pandas as pd
import yfinance as yf
import pytz
from loguru import logger

IST = pytz.timezone('Asia/Kolkata')

try:
    from config.settings import settings
except ImportError:
    class DummySettings:
        HOLIDAYS = []
    settings = DummySettings()


class RegimeMaster:
    """
    Single source of truth for market regime.
    Controls whether strategies are allowed to trade and specifies allowed strategy types.

    Usage:
        regime = RegimeMaster().get_regime()
        if not regime["tradeable"]:
            skip_all_trading()
        if "momentum" not in regime["allowed_strategy_types"]:
            skip_momentum()
    """
    _cache: Optional[Dict[str, Any]] = None
    _last_update: float = 0

    CACHE_DIR = os.path.join(os.path.dirname(__file__), "cache")
    CACHE_FILE = os.path.join(CACHE_DIR, "regime_cache.json")

    # Position size multiplier lookup: (nifty_trend, breadth) -> multiplier
    POS_MULT_TABLE = {
        ("bull",     "strong"):  1.0,
        ("bull",     "neutral"): 0.8,
        ("bull",     "weak"):    0.6,
        ("sideways", "strong"):  0.7,
        ("sideways", "neutral"): 0.6,
        ("sideways", "weak"):    0.4,
        ("bear",     "strong"):  0.0,
        ("bear",     "neutral"): 0.0,
        ("bear",     "weak"):    0.0,
    }

    @classmethod
    def force_refresh(cls) -> None:
        cls._last_update = 0
        cls._cache = None

    def __init__(self) -> None:
        self.cache_ttl = 900  # 15 minutes
        os.makedirs(self.CACHE_DIR, exist_ok=True)

    def get_regime(self, force_refresh=False) -> Dict[str, Any]:
        """
        Returns complete market regime. Cached for 15 minutes.
        Cached result stored in data/cache/regime_cache.json
        """
        now = time.time()
        if not force_refresh and self.__class__._cache is not None:
            if (now - self.__class__._last_update) < self.cache_ttl:
                return self.__class__._cache

        # Also check file cache
        if not force_refresh and self._cache_valid():
            cached = self._load_cache()
            if cached:
                self.__class__._cache = cached
                self.__class__._last_update = now
                return cached

        nifty_df = self._get_nifty_data()
        vix = self._get_vix()
        breadth_pct = self._compute_breadth()
        fii = self._get_fii_bias()

        nifty_trend = self._nifty_trend(nifty_df)
        vix_regime = self._vix_regime(vix)
        breadth_str = self._breadth_label(breadth_pct)

        # Tradeable check
        tradeable = all([
            vix_regime != "crisis",
            not self._is_holiday(),
            self._in_market_hours(),
            not (nifty_trend == "bear"
                 and breadth_str == "weak"
                 and fii == "selling"),
        ])

        # Position size multiplier
        pos_mult = self.POS_MULT_TABLE.get((nifty_trend, breadth_str), 0.5)

        if vix_regime == "crisis":
            pos_mult = 0.0
        elif vix_regime == "high":
            pos_mult *= 0.5

        # Allowed strategy types
        allowed = []
        if vix_regime != "crisis" and nifty_trend != "bear":
            if vix_regime in ["low", "normal"]:
                allowed = ["momentum", "breakout", "trend_pullback",
                           "options_income"]
            elif vix_regime == "high":
                allowed = ["momentum"]  # only low-risk strategy

        if not tradeable:
            allowed = []

        reason = self._build_reason(nifty_trend, vix_regime,
                                     breadth_str, fii, tradeable)

        result = {
            "tradeable":                tradeable,
            "nifty_trend":              nifty_trend,
            "vix":                      vix,
            "vix_regime":               vix_regime,
            "breadth_pct":              breadth_pct,
            "breadth":                  breadth_str,
            "fii_bias":                 fii,
            "allowed_strategy_types":   allowed,
            "position_size_multiplier": float(pos_mult),
            "reason":                   reason,
            "timestamp":                datetime.now(IST).isoformat(),
        }

        self._save_cache(result)
        self.__class__._cache = result
        self.__class__._last_update = now
        return result

    # ── Internal calculations ──────────────────────────────

    def _nifty_trend(self, nifty_df) -> str:
        """Determine Nifty trend from EMA50/EMA200 alignment and slope."""
        try:
            if nifty_df is None or nifty_df.empty or len(nifty_df) < 200:
                return "sideways"

            close = nifty_df['Close']
            if hasattr(close, 'squeeze'):
                close = close.squeeze()

            ema50 = close.ewm(span=50, adjust=False).mean()
            ema200 = close.ewm(span=200, adjust=False).mean()

            c = float(close.iloc[-1])
            e50 = float(ema50.iloc[-1])
            e200 = float(ema200.iloc[-1])

            # EMA50 slope over last 10 bars
            slope50 = float(ema50.iloc[-1]) - float(ema50.iloc[-11])

            if c > e50 > e200 and slope50 > 0:
                return "bull"
            elif c < e200 * 0.97:  # 3% below EMA200 = clear bear
                return "bear"
            return "sideways"
        except Exception as e:
            logger.error(f"Error getting Nifty trend: {e}")
            return "sideways"

    def _vix_regime(self, vix: float) -> str:
        """Classify VIX into regime buckets."""
        if vix < 13:   return "low"
        if vix <= 18:  return "normal"
        if vix <= 22:  return "high"
        return "crisis"

    def _compute_breadth(self) -> float:
        """% of quality stocks above their own EMA50."""
        try:
            from data.pull_nse_data import load_cached_data
            all_data = load_cached_data()
            if not all_data:
                return 0.50  # neutral default

            above_ema50 = 0
            total = 0
            for sym, df in all_data.items():
                if df is None or df.empty:
                    continue
                if len(df) < 50:
                    continue
                close = df['Close']
                if hasattr(close, 'squeeze'):
                    close = close.squeeze()
                ema50 = close.ewm(span=50, adjust=False).mean()
                if float(close.iloc[-1]) > float(ema50.iloc[-1]):
                    above_ema50 += 1
                total += 1

            if total == 0:
                return 0.50
            return round(above_ema50 / total, 3)
        except Exception as e:
            logger.error(f"Error computing breadth: {e}")
            return 0.50

    def _breadth_label(self, breadth: float) -> str:
        if breadth > 0.65: return "strong"
        if breadth > 0.40: return "neutral"
        return "weak"

    def _get_nifty_data(self):
        """Download ^NSEI last 250+ days."""
        try:
            df = yf.download("^NSEI", period="1y", progress=False)
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            return df
        except Exception as e:
            logger.error(f"Error downloading Nifty data: {e}")
            return pd.DataFrame()

    def _get_vix(self) -> float:
        """Get current India VIX value."""
        try:
            df = yf.download("^INDIAVIX", period="5d", progress=False)
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            if df.empty:
                return 16.0
            return float(df['Close'].iloc[-1])
        except Exception as e:
            logger.error(f"Error getting VIX: {e}")
            return 16.0

    def _get_fii_bias(self) -> str:
        """Load from daily cache built by NSE data hub."""
        try:
            cache_file = os.path.join(self.CACHE_DIR, "fii_flow_today.json")
            if os.path.exists(cache_file):
                with open(cache_file, "r") as f:
                    data = json.load(f)
                flows = data.get("last_3_days", [])
                if flows:
                    buys = sum(1 for f in flows if f > 0)
                    sells = sum(1 for f in flows if f < 0)
                    if buys >= 2:
                        return "buying"
                    if sells >= 2:
                        return "selling"
                trend = data.get("fii_3day_trend", "neutral")
                if "buy" in trend.lower():
                    return "buying"
                if "sell" in trend.lower():
                    return "selling"
            return "neutral"
        except Exception:
            return "neutral"

    def _is_holiday(self) -> bool:
        today_str = datetime.now(IST).strftime("%Y-%m-%d")
        return today_str in getattr(settings, 'HOLIDAYS', [])

    def _in_market_hours(self) -> bool:
        current_time = datetime.now(IST).time()
        return dt_time(9, 15) <= current_time <= dt_time(15, 30)

    def _build_reason(self, nifty_trend, vix_regime, breadth, fii, tradeable) -> str:
        if not tradeable:
            reasons = []
            if vix_regime == "crisis":
                reasons.append(f"VIX crisis (> 22)")
            if nifty_trend == "bear" and breadth == "weak" and fii == "selling":
                reasons.append("Bear trend + weak breadth + FII selling")
            if self._is_holiday():
                reasons.append("NSE holiday")
            if not self._in_market_hours():
                reasons.append("Outside market hours")
            return " | ".join(reasons) if reasons else "Trading halted."
        return "Trading allowed."

    def _cache_valid(self) -> bool:
        if not os.path.exists(self.CACHE_FILE):
            return False
        mtime = os.path.getmtime(self.CACHE_FILE)
        return (time.time() - mtime) < self.cache_ttl

    def _load_cache(self) -> Optional[Dict]:
        try:
            with open(self.CACHE_FILE, 'r') as f:
                return json.load(f)
        except Exception:
            return None

    def _save_cache(self, result: Dict) -> None:
        try:
            with open(self.CACHE_FILE, 'w') as f:
                json.dump(result, f, indent=2)
        except Exception as e:
            logger.warning(f"Could not save regime cache: {e}")

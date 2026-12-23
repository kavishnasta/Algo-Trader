"""
ProfitMax — Live Regime Detector
Detects current market regime using Nifty 50 trend + India VIX levels.
Updates every scan cycle so strategies are filtered by actual conditions.
"""
import yfinance as yf
import pandas as pd
import numpy as np
from datetime import datetime
from loguru import logger
from typing import Dict, Any, Optional


class RegimeDetector:
    """
    Determines market regime from Nifty 50 trend analysis and VIX levels.
    
    Regimes:
      nifty_trend: 'bull' | 'bear' | 'sideways'
      vix_regime:  'low' | 'normal' | 'high' | 'extreme'
    """

    def __init__(self):
        self._cache: Dict[str, Any] = {}
        self._last_update: Optional[datetime] = None
        self._update_interval_seconds = 300  # 5 minutes

    def detect(self, force: bool = False) -> Dict[str, Any]:
        """
        Detect current market regime. Caches result for 5 minutes.
        
        Returns:
            dict with keys: nifty_trend, vix_regime, position_size_multiplier,
                           nifty_price, vix_value, details
        """
        now = datetime.now()
        if (not force 
            and self._cache 
            and self._last_update 
            and (now - self._last_update).total_seconds() < self._update_interval_seconds):
            return self._cache

        try:
            regime = self._analyze()
            self._cache = regime
            self._last_update = now
            logger.info(
                f"Regime detected: trend={regime['nifty_trend']} "
                f"vix={regime['vix_regime']} "
                f"multiplier={regime['position_size_multiplier']:.2f}"
            )
            return regime
        except Exception as e:
            logger.error(f"Regime detection failed: {e}")
            # Return safe defaults on failure
            return self._safe_default()

    def _analyze(self) -> Dict[str, Any]:
        """Run full regime analysis."""
        # 1. Nifty 50 Trend Analysis
        nifty_data = self._fetch_nifty()
        nifty_trend, nifty_details = self._classify_trend(nifty_data)
        nifty_price = float(nifty_data['Close'].iloc[-1]) if nifty_data is not None and len(nifty_data) > 0 else 0

        # 2. India VIX Analysis
        vix_value = self._fetch_vix()
        vix_regime = self._classify_vix(vix_value)

        # 3. Position Size Multiplier
        multiplier = self._compute_multiplier(nifty_trend, vix_regime)

        return {
            "nifty_trend": nifty_trend,
            "vix_regime": vix_regime,
            "position_size_multiplier": multiplier,
            "nifty_price": round(nifty_price, 2),
            "vix_value": round(vix_value, 2),
            "details": {
                **nifty_details,
                "vix_raw": round(vix_value, 2),
            },
            "timestamp": datetime.now().isoformat(),
        }

    def _fetch_nifty(self) -> Optional[pd.DataFrame]:
        """Fetch Nifty 50 daily data for trend analysis."""
        try:
            ticker = yf.Ticker("^NSEI")
            df = ticker.history(period="6mo", interval="1d")
            if df is not None and len(df) >= 50:
                return df
        except Exception as e:
            logger.warning(f"Failed to fetch Nifty data: {e}")

        # Fallback: try NSE index
        try:
            ticker = yf.Ticker("^NSEI")
            df = ticker.history(period="3mo", interval="1d")
            if df is not None and len(df) >= 20:
                return df
        except Exception:
            pass

        return None

    def _classify_trend(self, df: Optional[pd.DataFrame]) -> tuple:
        """
        Classify Nifty trend using EMA alignment + ADX.
        
        Bull:     Price > 20EMA > 50EMA > 200EMA
        Bear:     Price < 20EMA < 50EMA < 200EMA
        Sideways: Mixed alignment
        """
        if df is None or len(df) < 50:
            return "sideways", {"reason": "insufficient data"}

        close = df['Close']
        ema_20 = close.ewm(span=20).mean()
        ema_50 = close.ewm(span=50).mean()

        current_price = float(close.iloc[-1])
        e20 = float(ema_20.iloc[-1])
        e50 = float(ema_50.iloc[-1])

        # Check if we have enough data for 200 EMA
        if len(df) >= 200:
            ema_200 = close.ewm(span=200).mean()
            e200 = float(ema_200.iloc[-1])
        else:
            e200 = e50  # Approximate with 50 EMA

        # Price momentum (20-day returns)
        returns_20d = (current_price / float(close.iloc[-20]) - 1) * 100 if len(close) >= 20 else 0

        # ADX approximation using directional movement
        high = df['High']
        low = df['Low']
        tr = pd.DataFrame({
            'hl': high - low,
            'hc': abs(high - close.shift(1)),
            'lc': abs(low - close.shift(1))
        }).max(axis=1)
        atr_14 = tr.rolling(14).mean()
        
        plus_dm = (high - high.shift(1)).clip(lower=0)
        minus_dm = (low.shift(1) - low).clip(lower=0)
        
        plus_di = 100 * (plus_dm.rolling(14).mean() / atr_14)
        minus_di = 100 * (minus_dm.rolling(14).mean() / atr_14)
        
        dx = 100 * abs(plus_di - minus_di) / (plus_di + minus_di)
        adx = float(dx.rolling(14).mean().iloc[-1]) if not dx.rolling(14).mean().empty else 20

        details = {
            "price": round(current_price, 2),
            "ema_20": round(e20, 2),
            "ema_50": round(e50, 2),
            "ema_200": round(e200, 2),
            "adx": round(adx, 1),
            "returns_20d": round(returns_20d, 2),
        }

        # Classification logic
        if current_price > e20 > e50 and returns_20d > 2:
            trend = "bull"
            details["reason"] = "Price > 20EMA > 50EMA, +ve momentum"
        elif current_price < e20 < e50 and returns_20d < -2:
            trend = "bear"
            details["reason"] = "Price < 20EMA < 50EMA, -ve momentum"
        elif adx < 20:
            trend = "sideways"
            details["reason"] = f"ADX={adx:.0f} < 20, low directional strength"
        elif current_price > e20 and returns_20d > 0:
            trend = "bull"
            details["reason"] = "Price above 20EMA with positive returns"
        elif current_price < e20 and returns_20d < 0:
            trend = "bear"
            details["reason"] = "Price below 20EMA with negative returns"
        else:
            trend = "sideways"
            details["reason"] = "Mixed signals, no clear direction"

        return trend, details

    def _fetch_vix(self) -> float:
        """Fetch India VIX value."""
        try:
            ticker = yf.Ticker("^INDIAVIX")
            hist = ticker.history(period="5d", interval="1d")
            if hist is not None and len(hist) > 0:
                return float(hist['Close'].iloc[-1])
        except Exception as e:
            logger.warning(f"Failed to fetch India VIX: {e}")

        return 15.0  # Default normal VIX

    def _classify_vix(self, vix_value: float) -> str:
        """
        Classify VIX regime.
        Low:     < 14  (complacency, good for momentum)
        Normal:  14-20 (healthy market)
        High:    20-28 (elevated fear, tighter stops)
        Extreme: > 28  (crisis/panic, defensive only)
        """
        if vix_value < 14:
            return "low"
        elif vix_value < 20:
            return "normal"
        elif vix_value < 28:
            return "high"
        else:
            return "extreme"

    def _compute_multiplier(self, trend: str, vix: str) -> float:
        """
        Position size multiplier based on regime.
        Bull + Low VIX  = 1.25 (maximum conviction)
        Bear + High VIX = 0.50 (defensive)
        """
        matrix = {
            ("bull", "low"):     1.25,
            ("bull", "normal"):  1.00,
            ("bull", "high"):    0.75,
            ("bull", "extreme"): 0.50,
            ("sideways", "low"):     0.85,
            ("sideways", "normal"):  0.70,
            ("sideways", "high"):    0.55,
            ("sideways", "extreme"): 0.35,
            ("bear", "low"):     0.70,
            ("bear", "normal"):  0.60,
            ("bear", "high"):    0.40,
            ("bear", "extreme"): 0.25,
        }
        return matrix.get((trend, vix), 0.70)

    def _safe_default(self) -> Dict[str, Any]:
        """Safe default regime when detection fails."""
        return {
            "nifty_trend": "sideways",
            "vix_regime": "normal",
            "position_size_multiplier": 0.70,
            "nifty_price": 0,
            "vix_value": 15.0,
            "details": {"reason": "detection failed, using safe defaults"},
            "timestamp": datetime.now().isoformat(),
        }


# Singleton
regime_detector = RegimeDetector()

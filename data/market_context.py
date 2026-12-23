"""
ProfitMax — Market Context Module
Downloads India VIX, computes market breadth, and provides
market-level context for strategy routing and ML features.
"""
import pandas as pd
import numpy as np
from loguru import logger

try:
    import yfinance as yf
    HAS_YF = True
except ImportError:
    HAS_YF = False


class MarketContext:
    """
    Provides market-level context:
    - India VIX regime (low_vol / normal / high_vol / crisis)
    - Market breadth (% stocks above EMA 50)
    - Nifty momentum (trend direction)
    """

    VIX_THRESHOLDS = {
        "low_vol": 13,
        "normal": 18,
        "high_vol": 25,
        # Above 25 = crisis
    }

    def __init__(self):
        self._vix = None
        self._vix_regime = "normal"
        self._breadth = 0.5
        self._nifty_trend = "neutral"

    def update(self, all_data: dict = None):
        """Refresh all market context. Call daily at 6AM."""
        self._update_vix()
        if all_data:
            self._update_breadth(all_data)
            self._update_nifty_trend()
        logger.info(
            f"Market context: VIX={self._vix:.1f} ({self._vix_regime}) | "
            f"Breadth={self._breadth:.0%} | Nifty={self._nifty_trend}"
        )

    def _update_vix(self):
        """Download India VIX from yfinance."""
        if not HAS_YF:
            return
        try:
            df = yf.download("^INDIAVIX", period="1mo", interval="1d",
                             auto_adjust=True, progress=False)
            if df is not None and len(df) > 0:
                if isinstance(df.columns, pd.MultiIndex):
                    df.columns = df.columns.get_level_values(0)
                self._vix = float(df["Close"].iloc[-1])
                if self._vix < self.VIX_THRESHOLDS["low_vol"]:
                    self._vix_regime = "low_vol"
                elif self._vix < self.VIX_THRESHOLDS["normal"]:
                    self._vix_regime = "normal"
                elif self._vix < self.VIX_THRESHOLDS["high_vol"]:
                    self._vix_regime = "high_vol"
                else:
                    self._vix_regime = "crisis"
        except Exception as e:
            logger.exception(f"VIX fetch failed: {e}")
            self._vix = 15.0
            self._vix_regime = "normal"

    def _update_breadth(self, all_data: dict):
        """Compute market breadth: % of stocks above EMA 50."""
        above = 0
        total = 0
        for sym, df in all_data.items():
            if len(df) < 50 or "EMA_50" not in df.columns:
                continue
            total += 1
            if df["Close"].iloc[-1] > df["EMA_50"].iloc[-1]:
                above += 1
        self._breadth = above / max(total, 1)

    def _update_nifty_trend(self):
        """Determine Nifty 50 trend direction."""
        if not HAS_YF:
            return
        try:
            df = yf.download("^NSEI", period="6mo", interval="1d",
                             auto_adjust=True, progress=False)
            if df is not None and len(df) > 50:
                if isinstance(df.columns, pd.MultiIndex):
                    df.columns = df.columns.get_level_values(0)
                c = df["Close"]
                ema50 = c.ewm(span=50).mean()
                ema200 = c.ewm(span=200).mean()
                if c.iloc[-1] > ema50.iloc[-1] > ema200.iloc[-1]:
                    self._nifty_trend = "bullish"
                elif c.iloc[-1] < ema50.iloc[-1] < ema200.iloc[-1]:
                    self._nifty_trend = "bearish"
                else:
                    self._nifty_trend = "neutral"
        except Exception as e:
            logger.exception(f"Nifty trend fetch failed: {e}")

    @property
    def vix(self) -> float:
        return self._vix or 15.0

    @property
    def vix_regime(self) -> str:
        return self._vix_regime

    @property
    def breadth(self) -> float:
        return self._breadth

    @property
    def nifty_trend(self) -> str:
        return self._nifty_trend

    def should_trade(self) -> tuple:
        """
        Master kill switch based on market context.
        Returns (ok: bool, reason: str)
        """
        if self._vix_regime == "crisis":
            return False, f"VIX={self._vix:.1f} — CRISIS mode, all trading halted"
        if self._breadth < 0.20:
            return False, f"Breadth={self._breadth:.0%} — market crash, no BUY signals"
        return True, "OK"

    def get_active_strategy_types(self) -> list:
        """Returns which strategy types should be active based on VIX."""
        if self._vix_regime == "low_vol":
            return ["momentum", "trend", "breakout"]
        elif self._vix_regime == "normal":
            return ["momentum", "trend", "breakout", "mean_reversion", "pullback"]
        elif self._vix_regime == "high_vol":
            return ["mean_reversion", "pullback", "support_resistance"]
        else:
            return []  # Crisis — no trading

    def as_features(self) -> dict:
        """Returns market context as ML features."""
        return {
            "india_vix": self._vix or 15.0,
            "vix_regime_encoded": {"low_vol": 0, "normal": 1, "high_vol": 2, "crisis": 3}.get(
                self._vix_regime, 1),
            "market_breadth": self._breadth,
            "nifty_trend_encoded": {"bearish": -1, "neutral": 0, "bullish": 1}.get(
                self._nifty_trend, 0),
        }

"""
ProfitMax Research — Market Regime Detector
Uses HMM on Nifty50 (^NSEI) returns + volatility → 4 market states.
MUST use Nifty50 index — NOT individual stocks (gives market regime, not stock regime).
Falls back to simple EMA-based detection if hmmlearn is unavailable.
"""
import numpy as np
import pandas as pd
from loguru import logger

try:
    from hmmlearn.hmm import GaussianHMM
    HAS_HMM = True
except ImportError:
    HAS_HMM = False

try:
    import yfinance as yf
    HAS_YF = True
except ImportError:
    HAS_YF = False


REGIME_NAMES = {0: 'ranging', 1: 'trending_up', 2: 'trending_down', 3: 'high_vol'}


class RegimeDetector:
    """HMM on Nifty50 returns + volatility → 4 market states."""

    def __init__(self):
        self.model = GaussianHMM(
            n_components=4, covariance_type='diag',
            n_iter=200, random_state=42
        ) if HAS_HMM else None
        self._last_regime = 'ranging'
        self._fitted = False

    def detect(self) -> str:
        """Returns current regime. Run daily at 6AM before market opens."""
        if not HAS_YF:
            logger.warning('yfinance not available — returning last regime')
            return self._last_regime

        try:
            # MUST use Nifty50 (^NSEI) — not individual stocks
            df = yf.download(
                "^NSEI", period="6mo", interval="1d",
                auto_adjust=True, progress=False
            )
            if df is None or len(df) < 60:
                return self._last_regime

            # Flatten multi-level columns if present
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)

            returns = df['Close'].pct_change().dropna()
            vol5 = returns.rolling(5).std().dropna()
            n = min(len(returns), len(vol5))
            features = np.column_stack([returns.values[-n:], vol5.values[-n:]])

            if self.model is not None:
                self.model.fit(features)
                self._fitted = True
                current_state = int(self.model.predict(features)[-1])
                regime = self._map_regime(current_state, returns, vol5)
            else:
                regime = self._simple_regime(returns, vol5)

            self._last_regime = regime
            logger.info(f'Market regime (Nifty50): {regime}')
            return regime
        except Exception as e:
            logger.exception(f'Regime detection failed: {e} — using {self._last_regime}')
            return self._last_regime

    def _map_regime(self, state: int, returns, vol5) -> str:
        """Map HMM state to named regime using recent return characteristics."""
        recent_ret = returns.iloc[-5:].mean()
        recent_vol = vol5.iloc[-5:].mean()
        if recent_vol > vol5.quantile(0.80):
            return 'high_vol'
        if recent_ret > 0.002:
            return 'trending_up'
        if recent_ret < -0.002:
            return 'trending_down'
        return 'ranging'

    def _simple_regime(self, returns, vol5) -> str:
        """Fallback when HMM is not available."""
        recent_ret = returns.iloc[-5:].mean()
        recent_vol = vol5.iloc[-5:].mean()
        if recent_vol > vol5.quantile(0.80):
            return 'high_vol'
        if recent_ret > 0.002:
            return 'trending_up'
        if recent_ret < -0.002:
            return 'trending_down'
        return 'ranging'


def detect_regime_hmm(close: pd.Series, n_regimes=3) -> pd.Series:
    """
    Uses Hidden Markov Model to detect market regimes per-bar.
    3 regimes: trending up, ranging, trending down/volatile.
    Used for backtest regime tagging.
    """
    if not HAS_HMM:
        return detect_regime_simple_series(close)

    returns = close.pct_change().dropna().values.reshape(-1, 1)
    vol = pd.Series(returns.flatten()).rolling(20).std().fillna(0).values.reshape(-1, 1)
    features = np.column_stack([returns[19:], vol[19:]])

    model = GaussianHMM(n_components=n_regimes, covariance_type="full",
                        n_iter=200, random_state=42)
    model.fit(features)
    states = model.predict(features)

    # Map states to labels based on mean returns
    means = []
    for s in range(n_regimes):
        mask = states == s
        means.append(features[mask, 0].mean() if mask.any() else 0)

    state_map = {}
    sorted_states = np.argsort(means)
    state_map[sorted_states[0]] = -1   # bearish/volatile
    state_map[sorted_states[1]] = 0    # ranging
    state_map[sorted_states[2]] = 1    # bullish/trending

    regime = pd.Series(0, index=close.index)
    regime.iloc[20:] = [state_map.get(s, 0) for s in states]
    return regime


def detect_regime_simple_series(close: pd.Series) -> pd.Series:
    """Simple EMA-based regime detection on a price series."""
    ema50 = close.ewm(span=50, adjust=False).mean()
    ema200 = close.ewm(span=200, adjust=False).mean()
    regime = pd.Series(0, index=close.index)
    regime[(close > ema50) & (ema50 > ema200)] = 1
    regime[(close < ema50) & (ema50 < ema200)] = -1
    return regime


def detect_regime_simple(df: pd.DataFrame) -> pd.Series:
    """
    Simple EMA-based regime detection (fallback).
    +1 = uptrend (Close > EMA50 > EMA200)
    -1 = downtrend (Close < EMA50 < EMA200)
     0 = range (everything else)
    """
    c = df["Close"]
    ema50 = df.get("EMA_50", c.ewm(span=50).mean())
    ema200 = df.get("EMA_200", c.ewm(span=200).mean())

    regime = pd.Series(0, index=df.index)
    regime[(c > ema50) & (ema50 > ema200)] = 1
    regime[(c < ema50) & (ema50 < ema200)] = -1
    return regime


def detect_regime(df: pd.DataFrame) -> pd.Series:
    """Auto-selects HMM if available, otherwise simple."""
    if HAS_HMM:
        try:
            return detect_regime_hmm(df["Close"])
        except Exception:
            pass
    return detect_regime_simple(df)


def add_regime_to_all(all_data: dict) -> dict:
    """Adds 'Regime' column to all stock DataFrames."""
    for symbol, df in all_data.items():
        df["Regime"] = detect_regime(df)
    logger.info(f'Added regime detection to {len(all_data)} stocks')
    return all_data

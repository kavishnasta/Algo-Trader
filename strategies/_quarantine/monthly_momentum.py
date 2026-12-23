"""
ProfitMax v3 -- Strategy 1: Monthly Momentum (Rebuilt FACTOR01)
Academic basis: Jegadeesh & Titman (1993), sector-neutral, monthly rebalance.

KEY FIX from v1: Rebalance MONTHLY only (not daily). The old FACTOR01 
generated 4,383 trades in 10 years by running daily. Cross-sectional 
momentum only works with MONTHLY rebalancing.
"""
import pandas as pd
import numpy as np
from typing import Optional, Tuple
from strategies.base import BaseStrategy, Signal
from strategies.registry import register_strategy
from config.nifty_sector_map import SECTOR_MAP, get_sector
from loguru import logger


@register_strategy
class MonthlyMomentumStrategy(BaseStrategy):
    name = "MonthlyMomentum"

    def __init__(self):
        super().__init__(
            name="MonthlyMomentum",
            code="FACTOR-01v2",
            category="factor",
            direction="long",
            timeframe="1d",
            sl_pct=0.05,   # Monthly holds need room; 3% was stopping 63% of trades prematurely
            tp_pct=0.10,
        )
        self.strategy_type = "momentum"
        self.optimal_regimes = ["trending_up"]
        self.lookback = 126    # ~6 months of trading days
        self.skip_recent = 21  # Skip last month (reversal avoidance)
        self.top_n = 8         # Number of stocks to hold
        self.max_per_sector = 2
        self._all_data = None  # Set externally for cross-sectional ranking

    def set_universe_data(self, all_data: dict) -> None:
        """Must be called before generate_signals with the full universe."""
        self._all_data = all_data

    def _compute_momentum_score(self, close: pd.Series) -> float:
        """6-month return, skipping last month."""
        if len(close) < self.lookback + self.skip_recent:
            return np.nan
        end_idx = -self.skip_recent if self.skip_recent > 0 else len(close)
        start_idx = end_idx - self.lookback
        if start_idx < 0:
            return np.nan
        start_val = float(close.iloc[start_idx])
        end_val = float(close.iloc[end_idx])
        if start_val <= 0:
            return np.nan
        return (end_val / start_val) - 1.0

    def _get_monthly_rebalance_mask(self, dates: pd.DatetimeIndex) -> pd.Series:
        """Returns True only on the first trading day of each month."""
        # Use year-month string comparison to avoid timezone issues
        ym = pd.Series([f"{d.year}-{d.month:02d}" for d in dates], index=dates)
        first_of_month = ym != ym.shift(1)
        # First row is always a "new month" boundary, skip it
        first_of_month.iloc[0] = False
        return first_of_month

    def _rank_universe_at_date(self, all_data: dict, as_of_idx: int) -> list:
        """
        Rank all stocks by momentum score using data up to as_of_idx.
        Returns list of (symbol, score) tuples, sector-capped.
        """
        scores = {}
        for sym, df in all_data.items():
            if len(df) < self.lookback + self.skip_recent + 10:
                continue
            # Only use data up to as_of_idx
            close = df['Close'].iloc[:as_of_idx + 1]
            if hasattr(close, 'squeeze'):
                close = close.squeeze()
            score = self._compute_momentum_score(close)
            if not np.isnan(score):
                scores[sym] = score

        if not scores:
            return []

        # Sort descending by momentum score
        ranked = sorted(scores.items(), key=lambda x: -x[1])

        # Apply sector neutrality cap
        sector_count = {}
        selected = []
        for sym, score in ranked:
            sector = get_sector(sym)
            count = sector_count.get(sector, 0)
            if count >= self.max_per_sector:
                continue
            selected.append((sym, score))
            sector_count[sector] = count + 1
            if len(selected) >= self.top_n:
                break

        return selected

    def _load_index_data(self):
        if hasattr(self, "nifty_df"):
            return
        import yfinance as yf
        logger.info("Downloading Nifty and VIX for regime gating...")
        nifty = yf.download("^NSEI", period="10y", progress=False)
        vix = yf.download("^INDIAVIX", period="10y", progress=False)
        
        if nifty.index.tz is None:
            nifty.index = nifty.index.tz_localize('Asia/Kolkata')
        else:
            nifty.index = nifty.index.tz_convert('Asia/Kolkata')
            
        if vix.index.tz is None:
            vix.index = vix.index.tz_localize('Asia/Kolkata')
        else:
            vix.index = vix.index.tz_convert('Asia/Kolkata')
            
        # Flatten MultiIndex columns if present
        if isinstance(nifty.columns, pd.MultiIndex):
            nifty.columns = nifty.columns.get_level_values(0)
        if isinstance(vix.columns, pd.MultiIndex):
            vix.columns = vix.columns.get_level_values(0)
            
        nifty['EMA200'] = nifty['Close'].ewm(span=200).mean()
        self.nifty_df = nifty
        self.vix_series = vix['Close']

    def _regime_ok_for_date(self, date, nifty_df, vix_series) -> bool:
        n_idx = nifty_df.index.get_indexer([date], method='pad')[0]
        v_idx = vix_series.index.get_indexer([date], method='pad')[0]
        if n_idx < 0: return True
        
        close = float(nifty_df['Close'].iloc[n_idx])
        ema200 = float(nifty_df['EMA200'].iloc[n_idx])
        vix = float(vix_series.iloc[v_idx]) if v_idx >= 0 else 16.0
        
        above_ema200 = close > ema200
        vix_ok = vix <= 22.0
        
        if not above_ema200:
            return False
        if not vix_ok:
            return False
        return True

    def generate_signals(self, df: pd.DataFrame) -> Tuple[pd.Series, pd.Series]:
        """
        Vectorized signal generation for backtesting.
        
        Monthly Momentum: entries fire on the first trading day of each month
        IF the stock has strong 6-month momentum. Exits fire on the NEXT
        month's first trading day (full rebalance — hold for ~21 bars).
        """
        self._load_index_data()
        
        close = df['Close']
        if hasattr(close, 'squeeze'):
            close = close.squeeze()
        dates = df.index

        # Monthly rebalance mask
        rebal = self._get_monthly_rebalance_mask(dates)

        entries = pd.Series(False, index=dates)
        exits = pd.Series(False, index=dates)

        in_position = False

        for i in range(self.lookback + self.skip_recent + 1, len(dates)):
            date = dates[i]
            
            # Mid-month emergency exit (runs daily)
            if in_position:
                n_idx = self.nifty_df.index.get_indexer([date], method='pad')[0]
                if n_idx >= 0:
                    n_close = float(self.nifty_df['Close'].iloc[n_idx])
                    n_ema200 = float(self.nifty_df['EMA200'].iloc[n_idx])
                    if n_close < n_ema200 * 0.97:  # Drop > 3% below EMA200
                        exits.iloc[i] = True
                        in_position = False
            
            if not rebal.iloc[i]:
                continue

            # On rebalance day: exit existing position first
            if in_position:
                exits.iloc[i] = True
                in_position = False

            # Compute 6-month return skipping last month
            if i >= self.lookback + self.skip_recent:
                end_pos = i - self.skip_recent
                start_pos = end_pos - self.lookback
                if start_pos >= 0 and end_pos >= 0:
                    start_val = float(close.iloc[start_pos])
                    end_val = float(close.iloc[end_pos])
                    if start_val > 0:
                        mom = (end_val / start_val) - 1.0
                        # Only enter if strong positive momentum AND regime ok
                        if mom > 0.15:
                            if self._regime_ok_for_date(date, self.nifty_df, self.vix_series):
                                entries.iloc[i] = True
                                in_position = True

        # Shift by 1 to prevent lookahead bias
        return entries.shift(1).fillna(False), exits.shift(1).fillna(False)

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        """Live trading signal generation -- runs on first trading day of month."""
        if len(df) < self.lookback + self.skip_recent + 10:
            return None

        close = df['Close']
        if hasattr(close, 'squeeze'):
            close = close.squeeze()

        # Check if today is a rebalance day (first trading day of month)
        today = df.index[-1]
        yesterday = df.index[-2]
        if today.month == yesterday.month:
            return None  # Not a rebalance day

        # Check regime gate
        try:
            from data.regime_master import RegimeMaster
            rm = RegimeMaster()
            regime = rm.get_regime()
            if "momentum" not in regime.get("allowed_strategy_types", []):
                return None
            if regime.get("nifty_trend") == "bear":
                return None
        except ImportError:
            pass

        # Compute momentum score
        score = self._compute_momentum_score(close)
        if np.isnan(score) or score < 0.10:
            return None

        # If universe data available, check rank
        if self._all_data:
            selected = self._rank_universe_at_date(self._all_data, len(df) - 1)
            selected_syms = [s for s, _ in selected]
            if symbol not in selected_syms:
                return None

        entry = float(close.iloc[-1])
        atr = float(df['ATR_14'].iloc[-2]) if 'ATR_14' in df.columns else entry * 0.02
        sl = round(entry - 1.5 * atr, 2)

        # Normalize confidence to 0.5-0.9 range
        confidence = min(0.9, max(0.5, 0.5 + score))

        return Signal(
            action="BUY",
            symbol=symbol,
            entry=entry,
            stop_loss=sl,
            target=0.0,  # Hold until next rebalance
            confidence=confidence,
            strategy_name=self.name,
            timeframe=self.timeframe,
            reason=f"Monthly momentum rebalance | 6m return={score*100:.1f}%"
        )

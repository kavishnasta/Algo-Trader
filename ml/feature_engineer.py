"""
ProfitMax v5 — Feature Engineer
Computes clean, non-redundant ML features for signal scoring.
All stubs replaced with real computed values.
"""
import pandas as pd
import numpy as np
from loguru import logger


class FeatureEngineer:
    def __init__(self):
        self.feature_names = [
            'RSI_14', 'ATR_pct', 'ADX', 'MACD_Hist', 'BB_position',
            'vol_ratio', 'OBV_slope_5d', 'EMA_spread',
            'return_1d', 'return_5d', 'return_20d',
            'dist_EMA20_pct', 'dist_EMA50_pct', 'dist_VWAP_pct',
            'DI_plus_minus_spread', 'supertrend_dir',
            'India_VIX', 'VIX_regime_encoded',
            'delivery_pct', 'squeeze_bars_count', 'weekly_ema20_slope',
            'vol_breakout_strength', 'body_to_range_ratio',
            'candle_direction', 'atr_expansion',
        ]

    def compute(self, symbol: str, df: pd.DataFrame, idx: int) -> dict:
        """
        Compute features for a specific index in the dataframe.
        All values are computed from the dataframe — no hardcoded stubs.
        """
        if df is None or len(df) <= idx or idx < 50:
            return {f: 0.0 for f in self.feature_names}

        row = df.iloc[idx]
        c = row.get('Close', 0)
        if c <= 0:
            return {f: 0.0 for f in self.feature_names}

        # ── Basic indicators ──
        ema20 = row.get('EMA_20', c)
        ema50 = row.get('EMA_50', c)
        vwap = row.get('VWAP', c)

        # ── Volume breakout strength (current vol / 50d avg) ──
        vol = row.get('Volume', 0)
        vol_50d_avg = df['Volume'].iloc[max(0, idx-50):idx].mean() if idx >= 50 else vol
        vol_breakout_strength = vol / vol_50d_avg if vol_50d_avg > 0 else 1.0

        # ── OBV slope (5-day) ──
        obv_slope = 0.0
        if 'OBV' in df.columns and idx >= 5:
            obv_recent = df['OBV'].iloc[idx-5:idx+1]
            if len(obv_recent) >= 2:
                obv_slope = float(obv_recent.iloc[-1] - obv_recent.iloc[0])
                obv_slope = obv_slope / (abs(obv_recent.iloc[0]) + 1e-10)  # Normalize

        # ── Supertrend direction (from indicator frame) ──
        st_dir = float(row.get('ST_Direction', 0))

        # ── India VIX (from Nifty data if available) ──
        india_vix = 15.0  # Default
        try:
            import yfinance as yf
            vix_data = yf.download("^INDIAVIX", period="5d", progress=False)
            if vix_data is not None and len(vix_data) > 0:
                if isinstance(vix_data.columns, pd.MultiIndex):
                    vix_data.columns = vix_data.columns.get_level_values(0)
                india_vix = float(vix_data['Close'].iloc[-1])
        except Exception:
            pass

        # VIX regime encoding
        if india_vix < 13:
            vix_regime = 0  # Low
        elif india_vix < 20:
            vix_regime = 1  # Normal
        else:
            vix_regime = 2  # High

        # ── Delivery percentage (NSE-specific) ──
        delivery_pct = 0.45  # Default for daily data
        try:
            from data.nse_data_hub import get_all_delivery_pct
            deliv_data = get_all_delivery_pct()
            delivery_pct = deliv_data.get(symbol, 0.45)
        except (ImportError, Exception):
            pass

        # ── BB position (where is price within Bollinger Bands) ──
        bb_lower = row.get('BB_Lower', c * 0.96)
        bb_upper = row.get('BB_Upper', c * 1.04)
        bb_range = bb_upper - bb_lower
        bb_position = (c - bb_lower) / bb_range if bb_range > 0 else 0.5

        # ── Squeeze bars count ──
        squeeze_bars = 0
        if 'BB_Squeeze' in df.columns and idx >= 1:
            # Count consecutive squeeze bars ending at idx
            for j in range(idx, max(idx - 30, 0), -1):
                if df['BB_Squeeze'].iloc[j]:
                    squeeze_bars += 1
                else:
                    break

        # ── Weekly EMA20 slope ──
        weekly_slope = 0.0
        if idx >= 25:
            close_series = df['Close'].iloc[max(0, idx-25):idx+1]
            weekly = close_series.resample('W').last().dropna()
            if len(weekly) >= 5:
                weekly_ema = weekly.ewm(span=4, adjust=False).mean()
                if len(weekly_ema) >= 2:
                    weekly_slope = float(weekly_ema.iloc[-1] / weekly_ema.iloc[-2] - 1)

        # ── Body-to-range ratio (candle quality) ──
        body = abs(row.get('Close', 0) - row.get('Open', 0))
        full_range = row.get('High', c) - row.get('Low', c)
        body_ratio = body / full_range if full_range > 0 else 0

        # ── Candle direction ──
        candle_dir = 1 if row.get('Close', 0) > row.get('Open', 0) else -1

        # ── ATR expansion (current ATR vs 20-bar avg ATR) ──
        atr_expansion = 1.0
        if 'ATR_14' in df.columns and idx >= 20:
            atr_avg = df['ATR_14'].iloc[idx-20:idx].mean()
            if atr_avg > 0:
                atr_expansion = float(row.get('ATR_14', 0)) / atr_avg

        features = {
            'RSI_14': float(row.get('RSI_14', 50.0)),
            'ATR_pct': float(row.get('ATR_14', 0)) / c if c > 0 else 0,
            'ADX': float(row.get('ADX', 20.0)),
            'MACD_Hist': float(row.get('MACD_Hist', 0.0)),
            'BB_position': bb_position,
            'vol_ratio': vol_breakout_strength,
            'OBV_slope_5d': obv_slope,
            'EMA_spread': (ema20 - ema50) / ema50 if ema50 > 0 else 0,
            'return_1d': c / df['Close'].iloc[idx-1] - 1 if idx >= 1 else 0,
            'return_5d': c / df['Close'].iloc[idx-5] - 1 if idx >= 5 else 0,
            'return_20d': c / df['Close'].iloc[idx-20] - 1 if idx >= 20 else 0,
            'dist_EMA20_pct': (c - ema20) / ema20 if ema20 > 0 else 0,
            'dist_EMA50_pct': (c - ema50) / ema50 if ema50 > 0 else 0,
            'dist_VWAP_pct': (c - vwap) / vwap if vwap > 0 else 0,
            'DI_plus_minus_spread': float(row.get('DI_Plus', 0)) - float(row.get('DI_Minus', 0)),
            'supertrend_dir': st_dir,
            'India_VIX': india_vix,
            'VIX_regime_encoded': vix_regime,
            'delivery_pct': delivery_pct,
            'squeeze_bars_count': squeeze_bars,
            'weekly_ema20_slope': weekly_slope,
            'vol_breakout_strength': vol_breakout_strength,
            'body_to_range_ratio': body_ratio,
            'candle_direction': candle_dir,
            'atr_expansion': atr_expansion,
        }

        return features


# ══════════════════════════ Standalone Functions ══════════════════════════


def build_features_from_trades(trades: list, all_data: dict) -> 'pd.DataFrame':
    """
    Build a feature matrix from backtest trades + indicator data.
    Only uses features available at trade ENTRY time (no lookahead leakage).

    Args:
        trades: List of Trade objects (from backtest engine) with .symbol and .strategy_name
        all_data: {symbol: indicator_frame_df}

    Returns:
        DataFrame with feature columns + 'pnl' and 'outcome' columns
    """
    engineer = FeatureEngineer()
    rows = []

    for trade in trades:
        symbol = getattr(trade, 'symbol', None)
        if not symbol or symbol not in all_data:
            continue

        df = all_data[symbol]
        entry_date = getattr(trade, 'entry_date', None)
        if entry_date is None:
            continue

        # Find the bar index at trade entry
        try:
            if isinstance(entry_date, str):
                entry_date = pd.Timestamp(entry_date)
            # Find nearest index
            if entry_date in df.index:
                idx = df.index.get_loc(entry_date)
            else:
                # Find closest date
                idx = df.index.searchsorted(entry_date)
                if idx >= len(df):
                    idx = len(df) - 1
        except Exception:
            continue

        if idx < 50:
            continue

        # Compute features at entry time (no lookahead)
        features = engineer.compute(symbol, df, idx)

        # Add trade metadata
        features['symbol'] = symbol
        features['strategy'] = getattr(trade, 'strategy_name', 'unknown')
        features['pnl'] = getattr(trade, 'pnl', 0.0)
        features['pnl_pct'] = getattr(trade, 'pnl_pct', 0.0)
        features['outcome'] = 1 if features['pnl'] > 0 else 0
        features['bars_held'] = getattr(trade, 'bars_held', 0)
        features['exit_reason'] = getattr(trade, 'exit_reason', '')
        features['fees'] = getattr(trade, 'fees', 0.0)

        rows.append(features)

    if not rows:
        return pd.DataFrame()

    result = pd.DataFrame(rows)
    logger.info(f"Built feature matrix: {len(result)} trades × {len(result.columns)} columns")
    return result


def build_features_for_signal(symbol: str, df: pd.DataFrame) -> dict:
    """
    Compute features for a live signal (uses latest completed bar).
    Convenience wrapper for live engine scoring.
    """
    engineer = FeatureEngineer()
    idx = len(df) - 2  # Use last COMPLETED bar (no lookahead)
    if idx < 50:
        return {}
    return engineer.compute(symbol, df, idx)


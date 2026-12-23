"""
ProfitMax — Portfolio-Level Backtester
======================================
Simulates the FULL live engine pipeline on historical data:
  - All strategies run simultaneously
  - Deduplication (best signal per symbol)
  - Regime-filtered strategy activation
  - ML gate (base-rate scoring)
  - Portfolio risk (max positions, sector caps, no duplicates)
  - Position sizing (1% risk, regime-adjusted)
  - Trailing stops
  - Zerodha fee model + slippage

This produces results that match what the live engine would actually do.
"""
import os
import sys
import json
import numpy as np
import pandas as pd
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Optional, Tuple
from datetime import datetime, timedelta
from loguru import logger

# Ensure imports work
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backtest.india_fees import calculate_total_fees, get_slippage
from backtest.engine import calculate_metrics


# ── Data classes ──

@dataclass
class PortfolioTrade:
    """A single trade in the portfolio backtest."""
    trade_id: int
    symbol: str
    strategy: str
    strategy_code: str
    direction: str             # 'long' or 'short'
    entry_date: str
    entry_price: float
    stop_loss: float
    target: float
    qty: int
    entry_value: float
    ml_score: float
    regime: str
    confidence: float
    reason: str
    # Filled on exit
    exit_date: str = ""
    exit_price: float = 0.0
    exit_reason: str = ""      # 'sl', 'tp', 'signal', 'trailing', 'squareoff'
    pnl: float = 0.0
    pnl_pct: float = 0.0
    fees: float = 0.0
    bars_held: int = 0
    sector: str = ""


@dataclass
class PortfolioPosition:
    """An open position being tracked."""
    trade: PortfolioTrade
    entry_bar: int
    current_stop: float
    highest_since_entry: float     # For trailing stop
    lowest_since_entry: float      # For short trailing stop
    atr_at_entry: float


@dataclass
class PortfolioBacktestResult:
    """Complete result from a portfolio backtest run."""
    trades: List[dict]
    equity_curve: List[dict]        # [{date, equity, drawdown_pct, benchmark}]
    metrics: dict
    monthly_returns: dict           # {YYYY-MM: return_pct}
    per_strategy: List[dict]        # [{strategy, trades, win_rate, pnl, sharpe}]
    regime_performance: List[dict]  # [{regime, trades, win_rate, pnl}]
    benchmark_metrics: dict         # Nifty50 buy-and-hold
    config: dict


# ── Sector map (inline to avoid import issues) ──

SECTOR_MAP = {
    "RELIANCE.NS": "energy", "ONGC.NS": "energy", "NTPC.NS": "energy", "POWERGRID.NS": "energy",
    "TCS.NS": "IT", "INFY.NS": "IT", "WIPRO.NS": "IT", "HCLTECH.NS": "IT", "TECHM.NS": "IT",
    "HDFCBANK.NS": "banking", "ICICIBANK.NS": "banking", "KOTAKBANK.NS": "banking",
    "AXISBANK.NS": "banking", "SBIN.NS": "banking", "INDUSINDBK.NS": "banking",
    "BAJFINANCE.NS": "financial", "BAJAJFINSV.NS": "financial",
    "HINDUNILVR.NS": "FMCG", "ITC.NS": "FMCG", "NESTLEIND.NS": "FMCG", "BRITANNIA.NS": "FMCG",
    "SUNPHARMA.NS": "pharma", "DRREDDY.NS": "pharma", "CIPLA.NS": "pharma", "DIVISLAB.NS": "pharma",
    "MARUTI.NS": "auto", "TATAMOTORS.NS": "auto", "BAJAJ-AUTO.NS": "auto", "M&M.NS": "auto",
    "HINDALCO.NS": "metals", "JSWSTEEL.NS": "metals", "TATASTEEL.NS": "metals", "COALINDIA.NS": "metals",
    "LT.NS": "infra", "ULTRACEMCO.NS": "infra", "GRASIM.NS": "infra", "ADANIENT.NS": "infra",
    "BHARTIARTL.NS": "telecom",
    "TITAN.NS": "consumer", "ASIANPAINT.NS": "consumer", "EICHERMOT.NS": "consumer",
    "ADANIPORTS.NS": "infra", "APOLLOHOSP.NS": "pharma", "BPCL.NS": "energy",
    "HEROMOTOCO.NS": "auto", "SBILIFE.NS": "financial", "TATACONSUM.NS": "FMCG",
    "UPL.NS": "pharma", "LTIM.NS": "IT",
}


def _detect_regime_for_bar(nifty_df: pd.DataFrame, bar_idx: int) -> str:
    """Detect regime at a specific bar using Nifty50 data (no lookahead)."""
    if nifty_df is None or bar_idx < 50:
        return "ranging"

    close = nifty_df['Close'].iloc[:bar_idx + 1]
    ema50 = close.ewm(span=50, adjust=False).mean()
    ema200 = close.ewm(span=200, adjust=False).mean()

    c = close.iloc[-1]
    e50 = ema50.iloc[-1]
    e200 = ema200.iloc[-1]

    # Check recent volatility
    returns = close.pct_change().dropna()
    vol5 = returns.iloc[-5:].std() if len(returns) >= 5 else 0

    if vol5 > returns.std() * 1.5:
        return "high_vol"
    if c > e50 > e200:
        return "trending_up"
    if c < e50 < e200:
        return "trending_down"
    return "ranging"


def _get_regime_multiplier(regime: str) -> float:
    """Position size multiplier based on regime."""
    return {
        "trending_up": 1.0,
        "ranging": 0.7,
        "trending_down": 0.0,    # No new longs in downtrend
        "high_vol": 0.5,
    }.get(regime, 0.7)


def run_portfolio_backtest(
    all_data: Dict[str, pd.DataFrame],
    nifty_data: pd.DataFrame = None,
    initial_capital: float = 1000000.0,
    max_positions: int = 5,
    max_sector_exposure: float = 0.30,
    risk_per_trade: float = 0.01,
    max_position_pct: float = 0.15,
    min_rr: float = 1.5,
    ml_gate_threshold: float = 0.55,
    fee_segment: str = "intraday",
    regime_filter: bool = True,
    start_date: str = None,
    end_date: str = None,
    strategy_codes: List[str] = None,
) -> PortfolioBacktestResult:
    """
    Runs a full portfolio-level backtest simulating the live engine.

    Args:
        all_data: {symbol: indicator_frame_df} — must have indicators computed
        nifty_data: Nifty50 index data for regime detection + benchmark
        initial_capital: Starting capital in INR
        max_positions: Max concurrent open trades
        max_sector_exposure: Max fraction of capital in one sector
        risk_per_trade: Risk per trade as fraction of capital (0.01 = 1%)
        max_position_pct: Max single position as fraction of capital
        min_rr: Minimum risk:reward ratio
        ml_gate_threshold: Minimum ML score (base rate) to pass
        fee_segment: 'intraday' or 'delivery'
        regime_filter: Whether to filter strategies by regime
        start_date: Optional start date (YYYY-MM-DD)
        end_date: Optional end date (YYYY-MM-DD)
        strategy_codes: Optional list of strategy codes to include (None = all)

    Returns:
        PortfolioBacktestResult with all data needed for dashboard display
    """
    logger.info("=" * 60)
    logger.info("  PORTFOLIO BACKTEST STARTING")
    logger.info(f"  Capital: ₹{initial_capital:,.0f} | Max Positions: {max_positions}")
    logger.info(f"  Risk/Trade: {risk_per_trade*100}% | Fee Segment: {fee_segment}")
    logger.info(f"  Regime Filter: {regime_filter} | ML Gate: {ml_gate_threshold}")
    logger.info("=" * 60)

    # Load strategies
    from strategies.registry import get_all_strategies
    strategies = get_all_strategies()

    # Filter to selected strategies if specified
    if strategy_codes:
        strategies = [s for s in strategies if s.code in strategy_codes]
        logger.info(f"  Filtered to {len(strategies)} selected strategies: {strategy_codes}")
    else:
        logger.info(f"  Loaded {len(strategies)} strategies")

    # Load ML scorer for base rates
    try:
        from ml.signal_scorer import SignalScorer
        scorer = SignalScorer()
    except Exception:
        scorer = None

    # Build unified date index from all stocks
    all_dates = set()
    for symbol, df in all_data.items():
        if isinstance(df.index, pd.DatetimeIndex):
            all_dates.update(df.index.tolist())
    all_dates = sorted(all_dates)

    if start_date:
        all_dates = [d for d in all_dates if d >= pd.Timestamp(start_date)]
    if end_date:
        all_dates = [d for d in all_dates if d <= pd.Timestamp(end_date)]

    if len(all_dates) < 50:
        logger.error(f"Only {len(all_dates)} trading days — need at least 50")
        return _empty_result(initial_capital)

    logger.info(f"  Date range: {all_dates[0].date()} → {all_dates[-1].date()} ({len(all_dates)} bars)")

    # ── State ──
    capital = initial_capital
    positions: List[PortfolioPosition] = []
    closed_trades: List[PortfolioTrade] = []
    equity_curve = []
    trade_counter = 0

    # ── Benchmark: Nifty50 buy-and-hold ──
    benchmark_equity = []
    nifty_start_price = None
    if nifty_data is not None and len(nifty_data) > 0:
        nifty_close = nifty_data['Close']
        if isinstance(nifty_close, pd.DataFrame):
            nifty_close = nifty_close.iloc[:, 0]

    # ══════════════════════════ MAIN LOOP ══════════════════════════

    if nifty_data is not None and isinstance(nifty_data.index, pd.DatetimeIndex) and nifty_data.index.tz is not None:
        nifty_data.index = nifty_data.index.tz_localize(None)

    for bar_idx, date in enumerate(all_dates):
        date_naive = date.tz_localize(None) if (hasattr(date, 'tz_localize') and date.tz is not None) else date

        if bar_idx < 50:
            # Need warmup for indicators
            equity_curve.append({
                "date": date.isoformat(),
                "equity": capital,
                "drawdown_pct": 0,
                "benchmark": initial_capital,
            })
            continue

        # ── 1. Detect regime ──
        regime = "ranging"
        if regime_filter and nifty_data is not None:
            nifty_mask = nifty_data.index <= date_naive
            nifty_idx = nifty_mask.sum() - 1
            if nifty_idx >= 50:
                regime = _detect_regime_for_bar(nifty_data, nifty_idx)

        regime_mult = _get_regime_multiplier(regime)

        # ── 2. Manage existing positions (trailing stops, exits) ──
        positions_to_close = []
        for pos_idx, pos in enumerate(positions):
            symbol = pos.trade.symbol
            if symbol not in all_data:
                continue

            df = all_data[symbol]
            if date not in df.index:
                continue

            row_idx = df.index.get_loc(date)
            row = df.iloc[row_idx]
            high = row.get('High', row['Close'])
            low = row.get('Low', row['Close'])
            close = row['Close']

            # Update highest/lowest for trailing stop
            pos.highest_since_entry = max(pos.highest_since_entry, high)
            pos.lowest_since_entry = min(pos.lowest_since_entry, low)

            # ── Trailing stop logic (Institutional Chandelier Exit) ──
            atr = pos.atr_at_entry
            if atr > 0 and pos.trade.direction == 'long':
                move_from_entry = pos.highest_since_entry - pos.trade.entry_price
                if move_from_entry >= 2.0 * atr:
                    # Move trailing stop to Breakeven + trail 1.5 ATR behind peak
                    new_stop = max(pos.trade.entry_price * 1.002, pos.highest_since_entry - 1.5 * atr)
                    pos.current_stop = max(pos.current_stop, new_stop)  # Only moves up
            elif atr > 0 and pos.trade.direction == 'short':
                move_from_entry = pos.trade.entry_price - pos.lowest_since_entry
                if move_from_entry >= 2.0 * atr:
                    new_stop = min(pos.trade.entry_price * 0.998, pos.lowest_since_entry + 1.5 * atr)
                    pos.current_stop = min(pos.current_stop, new_stop)  # Only moves down

            # ── Check exit conditions ──
            exit_reason = None
            exit_price = 0.0

            if pos.trade.direction == 'long':
                if low <= pos.current_stop:
                    exit_price = pos.current_stop
                    exit_reason = "sl" if pos.current_stop <= pos.trade.stop_loss else "trailing"
                elif high >= pos.trade.target:
                    exit_price = pos.trade.target
                    exit_reason = "tp"
            else:  # short
                if high >= pos.current_stop:
                    exit_price = pos.current_stop
                    exit_reason = "sl" if pos.current_stop >= pos.trade.stop_loss else "trailing"
                elif low <= pos.trade.target:
                    exit_price = pos.trade.target
                    exit_reason = "tp"

            if exit_reason:
                # Apply slippage on exit
                slip_pct = get_slippage(symbol, exit_price * pos.trade.qty)
                if pos.trade.direction == 'long':
                    exit_price *= (1 - slip_pct)
                else:
                    exit_price *= (1 + slip_pct)

                fees = calculate_total_fees(
                    pos.trade.entry_price, exit_price, pos.trade.qty, fee_segment
                )

                if pos.trade.direction == 'long':
                    gross_pnl = (exit_price - pos.trade.entry_price) * pos.trade.qty
                else:
                    gross_pnl = (pos.trade.entry_price - exit_price) * pos.trade.qty

                net_pnl = gross_pnl - fees

                pos.trade.exit_date = date.isoformat()
                pos.trade.exit_price = round(exit_price, 2)
                pos.trade.exit_reason = exit_reason
                pos.trade.pnl = round(net_pnl, 2)
                pos.trade.pnl_pct = round(net_pnl / pos.trade.entry_value * 100, 2) if pos.trade.entry_value > 0 else 0
                pos.trade.fees = round(fees, 2)
                pos.trade.bars_held = bar_idx - pos.entry_bar

                capital += net_pnl
                closed_trades.append(pos.trade)
                positions_to_close.append(pos_idx)

        # Remove closed positions (reverse order to preserve indices)
        for idx in sorted(positions_to_close, reverse=True):
            positions.pop(idx)

        # ── 3. Generate signals from all strategies × all symbols ──
        if regime == "trending_down" and regime_filter:
            # Skip new entries in bear market (for long-only strategies)
            pass
        elif len(positions) < max_positions:
            raw_signals = []

            for symbol, df in all_data.items():
                if date not in df.index:
                    continue

                # Skip if already holding this symbol
                if any(p.trade.symbol == symbol for p in positions):
                    continue

                row_idx = df.index.get_loc(date)
                if row_idx < 50:  # Need indicator warmup
                    continue

                # ADX check for trend strategies in ranging markets
                current_adx = float(df.iloc[row_idx].get('ADX_14', 20))

                for strat in strategies:
                    # Regime filter
                    if regime_filter and regime not in getattr(strat, 'optimal_regimes', []):
                        continue

                    # ADX filter: Trend strategies in ranging regime require ADX > 25
                    if regime == 'ranging' and getattr(strat, 'category', '') in ('core', 'factor'):
                        if current_adx < 25.0:
                            continue

                    try:
                        signal = strat.generate_signal(symbol, df.iloc[:row_idx + 1])
                        if signal is not None and signal.is_valid(min_rr):
                            raw_signals.append((signal, strat))
                    except Exception:
                        continue

            # ── 4. Deduplicate: best signal per symbol ──
            best_per_symbol = {}
            for signal, strat in raw_signals:
                existing = best_per_symbol.get(signal.symbol)
                if existing is None or signal.confidence > existing[0].confidence:
                    best_per_symbol[signal.symbol] = (signal, strat)

            # Strategy quality multipliers to prioritize high-Sharpe strategies
            STRATEGY_QUALITY = {
                "FACTOR-01": 2.0,   # Momentum Factor (+₹5.21L PnL)
                "IN-06": 1.8,       # RSI Divergence Bull (61.2% WR, 2.86 PF, +₹2.54L)
                "FACTOR-01v2": 1.7, # Monthly Momentum (+₹2.15L PnL)
                "CORE-01v4": 1.5,   # Supertrend Pullback (+₹1.82L PnL)
                "CORE-05": 1.4,     # Momentum Continuation (+₹1.28L PnL)
                "PA-01": 1.3,       # Pinbar Volume (+₹30.7k PnL)
                "PA-03": 1.2,       # Inside Bar Breakout (+₹14.8k PnL)
                "VOL-01v2": 1.2,    # BBSqueeze (+₹9.6k PnL)
                "HY-12": 1.2,       # EMA Pullback (+₹110k PnL)
                "CORE-01": 0.2,     # Demoted toxic strategy
                "IN-07": 0.2,       # Demoted toxic strategy
                "PA-05S": 0.1,      # Demoted short strategy
                "PA-01S": 0.1,      # Demoted short strategy
                "IN-08": 0.1,       # Demoted strategy
            }

            # Rank candidate signals by (Quality × Confidence)
            sorted_candidates = sorted(
                best_per_symbol.values(),
                key=lambda x: (STRATEGY_QUALITY.get(x[1].code, 1.0) * x[0].confidence),
                reverse=True
            )

            # ── 5. Score, size, and execute ──
            for signal, strat in sorted_candidates:
                if len(positions) >= max_positions:
                    break

                # ML gate (base rate scoring)
                ml_score = 0.50
                if scorer:
                    base_rate = scorer.STRATEGY_BASE_RATES.get(
                        signal.strategy_name,
                        scorer.STRATEGY_BASE_RATES.get("unknown", 0.48)
                    )
                    # Adjust for confidence and R:R
                    ml_score = base_rate
                    ml_score += (signal.confidence - 0.5) * 0.1
                    rr = signal.risk_reward
                    if rr >= 2.5:
                        ml_score += 0.03
                    elif rr >= 2.0:
                        ml_score += 0.02
                    elif rr < 1.5:
                        ml_score -= 0.05

                # Demoted / Heavy losing strategies require elevated ML gate (0.65)
                TOXIC_STRATEGIES = ("CORE-01", "IN-07", "PA-05S", "PA-01S", "IN-08", "CORE-02", "PA-02", "PA-05", "HY-14")
                effective_gate = 0.65 if (strat.code in TOXIC_STRATEGIES or getattr(strat, "code", "") in TOXIC_STRATEGIES) else ml_gate_threshold
                if ml_score < effective_gate:
                    continue

                # Sector cap check
                sector = SECTOR_MAP.get(signal.symbol, "other")
                sector_exposure = sum(
                    p.trade.entry_value for p in positions
                    if p.trade.sector == sector
                )
                if sector_exposure / capital > max_sector_exposure:
                    continue

                # Position sizing (1% risk model)
                risk_amount = capital * risk_per_trade * regime_mult
                risk_per_share = abs(signal.entry - signal.stop_loss)
                if risk_per_share <= 0:
                    continue

                qty = int(risk_amount / risk_per_share)
                # Cap at max position size
                max_qty = int(capital * max_position_pct / signal.entry)
                qty = min(qty, max_qty)

                if qty <= 0:
                    continue

                # Apply slippage on entry
                entry_value = signal.entry * qty
                slip_pct = get_slippage(signal.symbol, entry_value)
                if signal.action == "BUY":
                    actual_entry = signal.entry * (1 + slip_pct)
                else:
                    actual_entry = signal.entry * (1 - slip_pct)

                # Get ATR for trailing stop
                df = all_data[signal.symbol]
                row_idx = df.index.get_loc(date)
                atr = float(df.iloc[row_idx].get('ATR_14', actual_entry * 0.02))

                trade_counter += 1
                trade = PortfolioTrade(
                    trade_id=trade_counter,
                    symbol=signal.symbol,
                    strategy=strat.name,
                    strategy_code=strat.code,
                    direction=strat.direction,
                    entry_date=date.isoformat(),
                    entry_price=round(actual_entry, 2),
                    stop_loss=round(signal.stop_loss, 2),
                    target=round(signal.target, 2),
                    qty=qty,
                    entry_value=round(actual_entry * qty, 2),
                    ml_score=round(ml_score, 3),
                    regime=regime,
                    confidence=round(signal.confidence, 3),
                    reason=signal.reason,
                    sector=sector,
                )

                pos = PortfolioPosition(
                    trade=trade,
                    entry_bar=bar_idx,
                    current_stop=signal.stop_loss,
                    highest_since_entry=actual_entry,
                    lowest_since_entry=actual_entry,
                    atr_at_entry=atr,
                )
                positions.append(pos)

        # ── 6. Record equity ──
        # Mark-to-market open positions
        unrealized = 0.0
        for pos in positions:
            symbol = pos.trade.symbol
            if symbol in all_data and date in all_data[symbol].index:
                current_price = all_data[symbol].loc[date, 'Close']
                if isinstance(current_price, pd.Series):
                    current_price = current_price.iloc[0]
                if pos.trade.direction == 'long':
                    unrealized += (current_price - pos.trade.entry_price) * pos.trade.qty
                else:
                    unrealized += (pos.trade.entry_price - current_price) * pos.trade.qty

        total_equity = capital + unrealized

        # Benchmark
        benchmark_val = initial_capital
        if nifty_data is not None and len(nifty_data) > 0:
            nifty_at_date = nifty_data.loc[nifty_data.index <= date_naive, 'Close']
            if isinstance(nifty_at_date, pd.DataFrame):
                nifty_at_date = nifty_at_date.iloc[:, 0]
            if len(nifty_at_date) > 0:
                if nifty_start_price is None:
                    nifty_start_price = float(nifty_at_date.iloc[0])
                benchmark_val = initial_capital * (float(nifty_at_date.iloc[-1]) / nifty_start_price)

        # Drawdown
        peak_equity = max(e["equity"] for e in equity_curve) if equity_curve else total_equity
        peak_equity = max(peak_equity, total_equity)
        dd_pct = ((total_equity - peak_equity) / peak_equity * 100) if peak_equity > 0 else 0

        equity_curve.append({
            "date": date.isoformat(),
            "equity": round(total_equity, 2),
            "drawdown_pct": round(dd_pct, 2),
            "benchmark": round(benchmark_val, 2),
        })

    # ── Close any remaining open positions at last price ──
    for pos in positions:
        symbol = pos.trade.symbol
        last_date = all_dates[-1]
        if symbol in all_data and last_date in all_data[symbol].index:
            exit_price = float(all_data[symbol].loc[last_date, 'Close'])
            if isinstance(exit_price, (pd.Series, pd.DataFrame)):
                exit_price = float(exit_price.iloc[0]) if hasattr(exit_price, 'iloc') else float(exit_price)

            fees = calculate_total_fees(pos.trade.entry_price, exit_price, pos.trade.qty, fee_segment)
            if pos.trade.direction == 'long':
                gross_pnl = (exit_price - pos.trade.entry_price) * pos.trade.qty
            else:
                gross_pnl = (pos.trade.entry_price - exit_price) * pos.trade.qty

            pos.trade.exit_date = last_date.isoformat()
            pos.trade.exit_price = round(exit_price, 2)
            pos.trade.exit_reason = "end"
            pos.trade.pnl = round(gross_pnl - fees, 2)
            pos.trade.pnl_pct = round((gross_pnl - fees) / pos.trade.entry_value * 100, 2) if pos.trade.entry_value > 0 else 0
            pos.trade.fees = round(fees, 2)
            pos.trade.bars_held = len(all_dates) - 1 - pos.entry_bar
            closed_trades.append(pos.trade)

    # ══════════════════════════ COMPUTE RESULTS ══════════════════════════

    logger.info(f"\n{'='*60}")
    logger.info(f"  PORTFOLIO BACKTEST COMPLETE")
    logger.info(f"  Total trades: {len(closed_trades)}")
    logger.info(f"  Final equity: ₹{equity_curve[-1]['equity']:,.0f}" if equity_curve else "  No data")
    logger.info(f"{'='*60}")

    # Build equity Series for metrics calculation
    eq_dates = pd.to_datetime([e["date"] for e in equity_curve])
    eq_values = pd.Series([e["equity"] for e in equity_curve], index=eq_dates)

    # Compute portfolio metrics using enhanced engine
    from backtest.engine import Trade as BtTrade
    bt_trades = []
    for t in closed_trades:
        bt = BtTrade(
            entry_date=pd.Timestamp(t.entry_date),
            exit_date=pd.Timestamp(t.exit_date) if t.exit_date else pd.Timestamp.now(),
            entry_price=t.entry_price,
            exit_price=t.exit_price,
            direction=t.direction,
            exit_reason=t.exit_reason,
            pnl=t.pnl,
            pnl_pct=t.pnl_pct,
            fees=t.fees,
            bars_held=t.bars_held,
        )
        bt_trades.append(bt)

    metrics = calculate_metrics(bt_trades, eq_values, initial_capital)

    # Per-strategy breakdown
    strategy_map = {}
    for t in closed_trades:
        key = t.strategy_code
        if key not in strategy_map:
            strategy_map[key] = {"strategy": t.strategy, "code": key, "trades": [], "pnl": 0}
        strategy_map[key]["trades"].append(t)
        strategy_map[key]["pnl"] += t.pnl

    per_strategy = []
    for code, data in sorted(strategy_map.items(), key=lambda x: x[1]["pnl"], reverse=True):
        trades = data["trades"]
        wins = sum(1 for t in trades if t.pnl > 0)
        per_strategy.append({
            "strategy": data["strategy"],
            "code": code,
            "total_trades": len(trades),
            "wins": wins,
            "win_rate": round(wins / len(trades) * 100, 1) if trades else 0,
            "total_pnl": round(data["pnl"], 2),
            "avg_pnl": round(data["pnl"] / len(trades), 2) if trades else 0,
        })

    # Regime performance
    regime_map = {}
    for t in closed_trades:
        r = t.regime
        if r not in regime_map:
            regime_map[r] = {"regime": r, "trades": [], "pnl": 0}
        regime_map[r]["trades"].append(t)
        regime_map[r]["pnl"] += t.pnl

    regime_performance = []
    for r, data in regime_map.items():
        trades = data["trades"]
        wins = sum(1 for t in trades if t.pnl > 0)
        regime_performance.append({
            "regime": r,
            "total_trades": len(trades),
            "wins": wins,
            "win_rate": round(wins / len(trades) * 100, 1) if trades else 0,
            "total_pnl": round(data["pnl"], 2),
        })

    # Benchmark metrics (Nifty buy-and-hold)
    benchmark_metrics = {"cagr": 0, "total_return_pct": 0, "max_drawdown": 0}
    if equity_curve and equity_curve[-1].get("benchmark", 0) > 0:
        bench_final = equity_curve[-1]["benchmark"]
        bench_return = (bench_final - initial_capital) / initial_capital * 100
        days = len(equity_curve)
        years = days / 252 if days > 0 else 1
        bench_cagr = ((bench_final / initial_capital) ** (1 / years) - 1) * 100 if years > 0 else 0

        bench_series = pd.Series([e["benchmark"] for e in equity_curve])
        bench_peak = bench_series.expanding().max()
        bench_dd = ((bench_series - bench_peak) / bench_peak).min() * 100

        benchmark_metrics = {
            "cagr": round(bench_cagr, 2),
            "total_return_pct": round(bench_return, 2),
            "max_drawdown": round(bench_dd, 2),
        }

    # Serialize trades
    trades_dicts = []
    for t in closed_trades:
        trades_dicts.append({
            "trade_id": t.trade_id,
            "symbol": t.symbol,
            "strategy": t.strategy,
            "strategy_code": t.strategy_code,
            "direction": t.direction,
            "entry_date": t.entry_date,
            "entry_price": t.entry_price,
            "stop_loss": t.stop_loss,
            "target": t.target,
            "qty": t.qty,
            "entry_value": t.entry_value,
            "ml_score": t.ml_score,
            "regime": t.regime,
            "confidence": t.confidence,
            "reason": t.reason,
            "exit_date": t.exit_date,
            "exit_price": t.exit_price,
            "exit_reason": t.exit_reason,
            "pnl": t.pnl,
            "pnl_pct": t.pnl_pct,
            "fees": t.fees,
            "bars_held": t.bars_held,
            "sector": t.sector,
        })

    # Print summary
    _print_summary(metrics, per_strategy, regime_performance, benchmark_metrics)

    return PortfolioBacktestResult(
        trades=trades_dicts,
        equity_curve=equity_curve,
        metrics=metrics,
        monthly_returns=metrics.get("monthly_returns", {}),
        per_strategy=per_strategy,
        regime_performance=regime_performance,
        benchmark_metrics=benchmark_metrics,
        config={
            "initial_capital": initial_capital,
            "max_positions": max_positions,
            "risk_per_trade": risk_per_trade,
            "max_sector_exposure": max_sector_exposure,
            "max_position_pct": max_position_pct,
            "min_rr": min_rr,
            "ml_gate_threshold": ml_gate_threshold,
            "fee_segment": fee_segment,
            "regime_filter": regime_filter,
            "strategies_count": len(strategies),
            "symbols_count": len(all_data),
        },
    )


def _empty_result(capital: float) -> PortfolioBacktestResult:
    return PortfolioBacktestResult(
        trades=[], equity_curve=[], metrics={}, monthly_returns={},
        per_strategy=[], regime_performance=[], benchmark_metrics={},
        config={"initial_capital": capital},
    )


def _print_summary(metrics, per_strategy, regime_perf, benchmark):
    """Print a nice summary table."""
    logger.info("\n" + "=" * 70)
    logger.info("  PORTFOLIO METRICS")
    logger.info("=" * 70)
    logger.info(f"  Total Trades:        {metrics.get('total_trades', 0)}")
    logger.info(f"  Win Rate:            {metrics.get('win_rate', 0):.1f}%")
    logger.info(f"  CAGR:                {metrics.get('cagr', 0):.2f}%")
    logger.info(f"  Sharpe:              {metrics.get('sharpe', 0):.2f}")
    logger.info(f"  Sortino:             {metrics.get('sortino', 0):.2f}")
    logger.info(f"  Max Drawdown:        {metrics.get('max_drawdown', 0):.2f}%")
    logger.info(f"  Profit Factor:       {metrics.get('profit_factor', 0):.2f}")
    logger.info(f"  Expectancy:          ₹{metrics.get('expectancy', 0):,.2f}")
    logger.info(f"  Total Return:        {metrics.get('total_return_pct', 0):.2f}%")
    logger.info(f"  Max Consec Losses:   {metrics.get('max_consecutive_losses', 0)}")
    logger.info(f"  Total Fees:          ₹{metrics.get('total_fees', 0):,.2f}")

    if benchmark:
        logger.info(f"\n  BENCHMARK (Nifty50 Buy & Hold):")
        logger.info(f"  CAGR:                {benchmark.get('cagr', 0):.2f}%")
        logger.info(f"  Total Return:        {benchmark.get('total_return_pct', 0):.2f}%")

    if per_strategy:
        logger.info(f"\n  PER-STRATEGY BREAKDOWN:")
        for s in per_strategy[:10]:
            icon = "✅" if s["total_pnl"] > 0 else "❌"
            logger.info(f"  {icon} {s['code']:8s} {s['strategy']:25s} | "
                        f"Trades: {s['total_trades']:3d} | Win: {s['win_rate']:5.1f}% | "
                        f"P&L: ₹{s['total_pnl']:>10,.2f}")

    logger.info("=" * 70)


# ── CLI entry point ──

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="ProfitMax Portfolio Backtest")
    parser.add_argument("--period", default="1y", help="Data period (default: 1y)")
    parser.add_argument("--capital", type=float, default=1000000, help="Starting capital")
    parser.add_argument("--max-positions", type=int, default=5, help="Max positions")
    parser.add_argument("--no-regime", action="store_true", help="Disable regime filtering")
    parser.add_argument("--stocks", type=int, default=0, help="Limit stocks (0=all)")
    parser.add_argument("--save", default="", help="Save results to JSON file")
    args = parser.parse_args()

    import time
    start = time.time()

    # Download data
    from data.pull_nse_data import download_nifty50_data, NIFTY50_SYMBOLS
    from data.quality_guard import clean_all
    from data.indicator_frame import compute_all_indicators

    symbols = NIFTY50_SYMBOLS[:args.stocks] if args.stocks > 0 else NIFTY50_SYMBOLS
    logger.info(f"Downloading {len(symbols)} stocks ({args.period})...")
    all_data = download_nifty50_data(symbols=symbols, period=args.period)
    all_data = clean_all(all_data)
    all_data = compute_all_indicators(all_data)

    # Download Nifty index for benchmark + regime
    import yfinance as yf
    nifty = yf.download("^NSEI", period=args.period, auto_adjust=True, progress=False)
    if isinstance(nifty.columns, pd.MultiIndex):
        nifty.columns = nifty.columns.get_level_values(0)

    result = run_portfolio_backtest(
        all_data=all_data,
        nifty_data=nifty,
        initial_capital=args.capital,
        max_positions=args.max_positions,
        regime_filter=not args.no_regime,
    )

    elapsed = time.time() - start
    logger.info(f"\nCompleted in {elapsed:.1f}s")

    if args.save:
        output = {
            "trades": result.trades,
            "equity_curve": result.equity_curve,
            "metrics": result.metrics,
            "monthly_returns": result.monthly_returns,
            "per_strategy": result.per_strategy,
            "regime_performance": result.regime_performance,
            "benchmark_metrics": result.benchmark_metrics,
            "config": result.config,
        }
        with open(args.save, 'w') as f:
            json.dump(output, f, indent=2, default=str)
        logger.info(f"Results saved to {args.save}")

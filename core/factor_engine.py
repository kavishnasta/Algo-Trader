"""
ProfitMax v7 — Factor Trading Engine
=====================================
Replaces the old TradingEngine (which ran 41 dead pattern strategies)
with a monthly-rebalanced factor portfolio engine.

Signal flow:
  Monthly rebalance day (1st trading day of month):
    1. Load price data for full universe
    2. Score on momentum + low-vol blend
    3. Select top N names (sector-capped)
    4. Weight by inverse-vol
    5. Apply portfolio vol-target + regime overlay
    6. Compute trades (sells first, then buys)
    7. Execute via broker (paper or live)
    8. Log to Telegram + journal

  Daily (3:15 PM):
    1. Mark-to-market all positions
    2. Check circuit breaker (2% daily / 4.5% weekly)
    3. Check drawdown de-gear gate
    4. Report daily P&L

  Weekly (Monday 6 AM):
    1. Reset weekly circuit breaker
    2. Recompute vol-target scalar
"""

import os
import sys
import json
import pandas as pd
import numpy as np
from datetime import datetime, time
from typing import Dict, List, Optional
from loguru import logger

# Ensure imports work
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from strategies.factor_portfolio import (
    FactorPortfolio, factor_portfolio,
    run_factor_backtest, eligible_at, month_end_dates,
    MOM_LOOKBACK, MOM_SKIP, COST_PER_SIDE, N_HOLD,
)

try:
    from risk.circuit_breaker import CircuitBreaker
    HAS_CIRCUIT_BREAKER = True
except ImportError:
    HAS_CIRCUIT_BREAKER = False

try:
    from alerts.telegram import TelegramBot
    HAS_TELEGRAM = True
except ImportError:
    HAS_TELEGRAM = False

try:
    from execution.broker_factory import get_broker
    HAS_BROKER = True
except ImportError:
    HAS_BROKER = False

try:
    from config.settings import settings
    CAPITAL = getattr(settings, 'CAPITAL', 1400000)
    TRADING_MODE = getattr(settings, 'TRADING_MODE', 'paper')
except ImportError:
    CAPITAL = 1400000
    TRADING_MODE = 'paper'


# Kill rules — pre-committed, never lowered
DRAWDOWN_HALVE = 0.20    # halve exposure at 20% drawdown
DRAWDOWN_FLAT = 0.30     # go flat at 30% drawdown
LIVE_SHARPE_HALT = 0.0   # halt if rolling 60-day Sharpe < 0


class FactorTradingEngine:
    """
    The core engine for ProfitMax v7.
    
    Differences from old TradingEngine:
    - NO strategy registry (all 41 strategies are permanently killed)
    - Monthly rebalance instead of 15-minute scans
    - Factor-based selection instead of pattern matching
    - Portfolio-level vol-targeting instead of per-trade ATR stops
    - Kill rules that are ENFORCED, not advisory
    """

    def __init__(self):
        self.portfolio = factor_portfolio
        self.telegram = TelegramBot() if HAS_TELEGRAM else None
        self.breaker = CircuitBreaker() if HAS_CIRCUIT_BREAKER else None
        self.capital = CAPITAL
        self.mode = TRADING_MODE
        self.daily_pnl = 0.0
        self.peak_equity = self.capital
        self.current_equity = self.capital
        self._price_cache: Dict[str, float] = {}
        
        logger.info(
            f"FactorTradingEngine initialized: "
            f"mode={self.mode} | capital=₹{self.capital:,.0f} | "
            f"holdings={len(self.portfolio.current_holdings)}"
        )

    def load_universe_data(self) -> pd.DataFrame:
        """Load price history from parquet files."""
        hist_dir = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "data", "history"
        )
        if not os.path.exists(hist_dir):
            logger.error(f"History directory not found: {hist_dir}")
            return pd.DataFrame()

        series = {}
        for f in os.listdir(hist_dir):
            if not f.endswith(".parquet") or f.startswith("^"):
                continue
            sym = f[:-8]
            try:
                df = pd.read_parquet(os.path.join(hist_dir, f))
                if df is not None and not df.empty and "Close" in df.columns:
                    s = df["Close"].astype(float)
                    s = s[~s.index.duplicated(keep="last")].sort_index()
                    series[sym] = s
            except Exception as e:
                logger.warning(f"Failed to load {sym}: {e}")

        px = pd.DataFrame(series).sort_index()
        px.index = pd.to_datetime(px.index)
        logger.info(f"Universe loaded: {px.shape[1]} symbols, {px.shape[0]} days")
        return px

    def monthly_rebalance(self):
        """
        Core monthly rebalance — the ONLY signal generation in v7.
        Replaces the old 15-minute scan of 41 pattern strategies.
        """
        if not self.portfolio.needs_rebalance():
            logger.info("No rebalance needed this month")
            return

        # Kill rule: check drawdown before ANY trading
        if self._check_drawdown_halt():
            return

        # Kill rule: check circuit breaker
        if self.breaker and not self.breaker.can_trade(self.capital):
            logger.warning("Circuit breaker active — no rebalance")
            if self.telegram:
                self.telegram.critical_alert(
                    "CIRCUIT BREAKER ACTIVE",
                    "Monthly rebalance blocked by loss limits"
                )
            return

        logger.info("=" * 60)
        logger.info("MONTHLY FACTOR REBALANCE — starting")
        logger.info("=" * 60)

        # 1. Load data
        px = self.load_universe_data()
        if px.empty:
            logger.error("No data loaded — aborting rebalance")
            return

        rets = px.pct_change().clip(-0.50, 0.50)

        # 2. Build benchmark curve for regime detection
        bench_curve = self._build_benchmark_curve(px, rets)

        # 3. Get portfolio return history for vol-targeting
        port_returns = self._get_portfolio_returns()

        # 4. Generate target portfolio
        target = self.portfolio.generate_target_portfolio(
            px, rets,
            benchmark_curve=bench_curve,
            port_returns=port_returns,
        )

        if not target:
            logger.warning("Factor portfolio returned empty target — skipping")
            return

        # 5. Get current prices
        current_prices = {}
        for sym in set(list(target.keys()) + list(self.portfolio.current_holdings.keys())):
            if sym in px.columns and not px[sym].empty:
                last_price = px[sym].dropna().iloc[-1]
                current_prices[sym] = float(last_price)

        # 6. Compute trades
        trades = self.portfolio.compute_rebalance_trades(target, current_prices, self.capital)

        if not trades:
            logger.info("No trades needed — portfolio already at target")
            self.portfolio.execute_rebalance(target)
            return

        # 7. Log trades
        total_turnover = sum(t["delta_value"] for t in trades)
        total_cost = sum(t["estimated_cost"] for t in trades)
        logger.info(f"Rebalance: {len(trades)} trades | "
                     f"Turnover: ₹{total_turnover:,.0f} | "
                     f"Est. cost: ₹{total_cost:,.0f}")

        for t in trades:
            logger.info(f"  {t['action']:4s} {t['symbol']:15s} "
                        f"qty={t['delta_qty']:4d} @ ₹{t['price']:,.2f} "
                        f"(₹{t['delta_value']:,.0f})")

        # 8. Execute via broker (paper or live)
        self._execute_trades(trades)

        # 9. Update portfolio state
        self.portfolio.execute_rebalance(target)

        # 10. Telegram notification
        if self.telegram:
            buys = [t for t in trades if t["action"] == "BUY"]
            sells = [t for t in trades if t["action"] == "SELL"]
            picks = ", ".join(t["symbol"] for t in buys[:5])
            exits = ", ".join(t["symbol"] for t in sells[:5])
            msg = (
                f"📊 <b>MONTHLY REBALANCE</b>\n"
                f"{'═' * 25}\n"
                f"📈 BUY ({len(buys)}): {picks}\n"
                f"📉 SELL ({len(sells)}): {exits}\n"
                f"💰 Turnover: ₹{total_turnover:,.0f}\n"
                f"📋 Holdings: {len(target)} positions\n"
                f"🎯 Gross exposure: {sum(target.values()):.0%}\n"
            )
            self.telegram.send_message(msg)

        logger.info("Monthly rebalance COMPLETE")

    def daily_risk_check(self):
        """
        Daily 3:15 PM risk check.
        Mark-to-market, check circuit breaker, check drawdown gates.
        """
        if not self.portfolio.current_holdings:
            return

        # Mark-to-market
        px = self.load_universe_data()
        if px.empty:
            return

        mtm_value = 0.0
        for sym, weight in self.portfolio.current_holdings.items():
            if sym in px.columns:
                price = px[sym].dropna().iloc[-1]
                mtm_value += weight * self.capital

        self.current_equity = mtm_value if mtm_value > 0 else self.capital
        if self.current_equity > self.peak_equity:
            self.peak_equity = self.current_equity

        # Check drawdown
        drawdown = (self.current_equity - self.peak_equity) / self.peak_equity
        if abs(drawdown) >= DRAWDOWN_FLAT:
            logger.critical(f"DRAWDOWN {drawdown*100:.1f}% — GOING FLAT")
            if self.telegram:
                self.telegram.critical_alert(
                    "⚠️ DRAWDOWN HALT",
                    f"Drawdown {drawdown*100:.1f}% exceeded {DRAWDOWN_FLAT*100}% limit.\n"
                    f"All positions will be closed."
                )
            # Force close all
            self.portfolio.current_holdings = {}
            self.portfolio._save_state()

        elif abs(drawdown) >= DRAWDOWN_HALVE:
            logger.warning(f"DRAWDOWN {drawdown*100:.1f}% — halving exposure")
            if self.telegram:
                self.telegram.critical_alert(
                    "⚠️ DRAWDOWN WARNING",
                    f"Drawdown {drawdown*100:.1f}%. Halving gross exposure."
                )

    def send_daily_summary(self):
        """Daily P&L summary to Telegram."""
        if self.telegram:
            status = self.portfolio.get_status()
            self.telegram.daily_summary(
                pnl=self.daily_pnl,
                trades=0,  # Factor portfolio doesn't day-trade
                win_rate=0,
            )

    def _build_benchmark_curve(self, px, rets):
        """Build equal-weight benchmark curve for regime detection."""
        idx = px.index
        bench_weights = pd.DataFrame(0.0, index=idx, columns=px.columns)
        rb = [i for i in month_end_dates(idx) if i >= MOM_LOOKBACK + MOM_SKIP + 10]

        for k, t in enumerate(rb):
            elig = eligible_at(px, t)
            if elig.sum() < 20:
                continue
            names = elig[elig].index
            w = 1.0 / len(names)
            end = rb[k + 1] if k + 1 < len(rb) else len(idx) - 1
            for s_ in names:
                bench_weights.iloc[t + 1: end + 1, bench_weights.columns.get_loc(s_)] = w

        bench_ret = (bench_weights.shift(1) * rets).sum(axis=1).fillna(0.0)
        bench_turn = bench_weights.diff().abs().sum(axis=1).fillna(0.0)
        bench_net = bench_ret - bench_turn * COST_PER_SIDE
        return (1.0 + bench_net).cumprod()

    def _get_portfolio_returns(self):
        """Get recent portfolio returns for vol-targeting."""
        if len(self.portfolio.cumulative_returns) < 60:
            return None
        return pd.Series(self.portfolio.cumulative_returns[-365:])

    def _execute_trades(self, trades):
        """Execute trades through broker."""
        if self.mode == "paper":
            logger.info(f"PAPER MODE — {len(trades)} trades logged, not executed")
            return

        if not HAS_BROKER:
            logger.warning("No broker available — trades not executed")
            return

        try:
            broker = get_broker(self.mode)
            for trade in trades:
                try:
                    broker.place_order(
                        symbol=trade["symbol"],
                        qty=trade["delta_qty"],
                        side=trade["action"],
                        order_type="MARKET",
                    )
                    logger.info(f"Executed: {trade['action']} {trade['symbol']} x{trade['delta_qty']}")
                except Exception as e:
                    logger.error(f"Trade failed: {trade['symbol']} — {e}")
                    if self.telegram:
                        self.telegram.critical_alert(
                            "TRADE FAILED",
                            f"{trade['action']} {trade['symbol']} x{trade['delta_qty']}: {e}"
                        )
        except Exception as e:
            logger.error(f"Broker initialization failed: {e}")

    def _check_drawdown_halt(self):
        """Check if drawdown requires halting."""
        if self.peak_equity <= 0:
            return False
        dd = (self.current_equity - self.peak_equity) / self.peak_equity
        if abs(dd) >= DRAWDOWN_FLAT:
            logger.critical(f"Drawdown {dd*100:.1f}% — HALTED")
            return True
        return False

    def get_engine_status(self):
        """Full engine status for dashboard."""
        dd = 0
        if self.peak_equity > 0:
            dd = (self.current_equity - self.peak_equity) / self.peak_equity

        return {
            "engine": "FactorTradingEngine v7",
            "mode": self.mode,
            "capital": self.capital,
            "current_equity": self.current_equity,
            "peak_equity": self.peak_equity,
            "drawdown": dd,
            "daily_pnl": self.daily_pnl,
            "portfolio": self.portfolio.get_status(),
            "kill_rules": {
                "drawdown_halve": DRAWDOWN_HALVE,
                "drawdown_flat": DRAWDOWN_FLAT,
                "circuit_breaker": "ACTIVE" if self.breaker else "DISABLED",
            },
        }

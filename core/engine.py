"""
ProfitMax v6 — Trading Engine (Core Orchestrator)
The main engine that runs every 15 minutes during market hours.
Signal flow: Data → Indicators → Strategy → ML Gate → Risk Gate → Execute
"""
import pandas as pd
from loguru import logger
from typing import List, Optional
from config.settings import settings


class TradingEngine:
    """
    Orchestrates the full signal pipeline:
    1. Fetch latest OHLCV for watchlist
    2. Compute indicators once
    3. Run active strategies (filtered by regime)
    4. Deduplicate signals (keep highest confidence per symbol)
    5. ML gate (score >= threshold)
    6. Risk gate (circuit breaker, position limits, sector caps)
    7. Size position (strategy-aware, regime-adjusted)
    8. Execute via PaperBroker or OpenAlgoClient
    9. Log to TradeJournal + manage trailing stops
    """

    def __init__(self):
        # Lazy imports to avoid circular dependencies
        from strategies.registry import get_all_strategies
        from ml.signal_scorer import SignalScorer
        from ml.regime_detector import RegimeDetector
        from risk.sizer import PositionSizer, TrailingStopManager
        from risk.circuit_breaker import CircuitBreaker
        from risk.portfolio_risk import PortfolioRisk
        from risk.trade_journal import TradeJournal
        from alerts.telegram import TelegramBot

        self.strategies = get_all_strategies()
        self.scorer = SignalScorer()
        self.sizer = PositionSizer()
        self.trailing = TrailingStopManager()
        self.breaker = CircuitBreaker()
        self.port_risk = PortfolioRisk()
        self.journal = TradeJournal()
        self.telegram = TelegramBot()

        # ML Feature Store — records signal features for model training
        try:
            from ml.feature_store import feature_store
            self.feature_store = feature_store
        except ImportError:
            self.feature_store = None
        self.active_regime = 'ranging'
        self._regime_dict = {
            "nifty_trend": "sideways",
            "vix_regime": "normal",
            "position_size_multiplier": 1.0,
        }

        # Broker routing via factory
        from execution.broker_factory import get_broker
        self.broker = get_broker(settings.BROKER_MODE)

        # Sync risk manager with active open trades in SQLite database
        self._sync_portfolio_risk()

        logger.info(f'TradingEngine ready: {len(self.strategies)} strategies, '
                     f'broker={settings.BROKER_MODE}, regime={self.active_regime}, '
                     f'open_positions={self.port_risk.open_count}')

    def _sync_portfolio_risk(self):
        """Synchronize in-memory risk manager with SQLite journal open trades."""
        try:
            open_trades = self.journal.get_open_trades()
            self.port_risk.sync_from_journal(open_trades)
        except Exception as e:
            logger.warning(f"Could not sync portfolio risk from journal: {e}")

    def set_active_regime(self, regime: str):
        """
        Set today's market regime — aggressively controls which strategies can trade.
        
        Regime-aware hard shutoff rules:
          trending_up:   Full allocation, all strategies active
          trending_down: 30% size, disable long-only momentum, enable short strategies
          high_vol:      20% size, ONLY options selling + mean-reversion active
          ranging:       70% size, disable trend-following, enable mean-reversion + options
        """
        self.active_regime = regime

        if regime == 'trending_up':
            self._regime_dict = {
                "nifty_trend": "bull", "vix_regime": "normal",
                "position_size_multiplier": 1.0,
                "blocked_categories": [],  # Nothing blocked
                "blocked_types": [],
            }
        elif regime == 'trending_down':
            self._regime_dict = {
                "nifty_trend": "bear", "vix_regime": "normal",
                "position_size_multiplier": 0.30,  # Aggressive reduction from 0.5
                "blocked_categories": ["factor"],   # Momentum strategies OFF in bear
                "blocked_types": ["breakout"],       # Breakouts fail in downtrends
            }
        elif regime == 'high_vol':
            self._regime_dict = {
                "nifty_trend": "sideways", "vix_regime": "high",
                "position_size_multiplier": 0.20,  # Aggressive reduction from 0.3
                "blocked_categories": ["factor", "indicator", "core"],  # Only options + PA survive
                "blocked_types": ["breakout", "momentum"],
            }
        else:  # ranging / sideways
            self._regime_dict = {
                "nifty_trend": "sideways", "vix_regime": "normal",
                "position_size_multiplier": 0.70,
                "blocked_categories": [],
                "blocked_types": ["momentum"],  # Momentum fails in sideways
            }

        # Count active strategies after regime filter
        active = []
        blocked = []
        for s in self.strategies:
            optimal = getattr(s, 'optimal_regimes', ['trending_up', 'trending_down', 'ranging', 'high_vol'])
            cat = getattr(s, 'category', '')
            stype = getattr(s, 'strategy_type', '')
            blocked_cats = self._regime_dict.get('blocked_categories', [])
            blocked_types = self._regime_dict.get('blocked_types', [])

            if regime not in optimal or cat in blocked_cats or stype in blocked_types:
                blocked.append(s.name)
            else:
                active.append(s.name)

        logger.info(
            f'Regime={regime} | Size={self._regime_dict["position_size_multiplier"]:.0%} | '
            f'Active: {len(active)}/{len(self.strategies)} | '
            f'Blocked: {", ".join(blocked[:5])}{"..." if len(blocked) > 5 else ""}'
        )

    def scan(self):
        """
        Main scan loop — called every 30 seconds by scheduler.
        Fetches data, detects regime, runs strategies, filters, executes.
        """
        can_trade, reason = self.breaker.can_trade(settings.CAPITAL)
        if not can_trade:
            logger.warning(f'Circuit breaker active — {reason} — skipping scan')
            return

        from data.pull_nse_data import download_nifty50_data
        from data.quality_guard import clean_all
        from data.indicator_frame import compute_all_indicators

        # Use watchlist symbols (strip .NS for download, add back for matching)
        symbols = [s.replace('.NS', '') for s in settings.WATCHLIST]

        logger.info(f'=== SCAN START === ({len(symbols)} symbols)')

        try:
            # Live regime detection (cached for 5 min)
            try:
                from core.regime_detector import regime_detector
                regime_data = regime_detector.detect()
                self._regime_dict = regime_data
                # Map the new regime format to engine's active_regime
                trend = regime_data.get('nifty_trend', 'sideways')
                vix = regime_data.get('vix_regime', 'normal')
                if trend == 'bull':
                    self.active_regime = 'trending_up'
                elif trend == 'bear':
                    self.active_regime = 'trending_down'
                elif vix in ('high', 'extreme'):
                    self.active_regime = 'high_vol'
                else:
                    self.active_regime = 'ranging'
                self.set_active_regime(self.active_regime)
            except Exception as e:
                logger.warning(f'Regime detection skipped: {e}')

            # Download latest data
            all_data = download_nifty50_data(symbols=symbols, period='6mo', interval='1d')
            if not all_data:
                logger.error('No data downloaded — aborting scan')
                return

            # Quality guard
            cleaned = clean_all(all_data)

            # Compute indicators once
            indicator_frames = compute_all_indicators(cleaned)

            # Sync open positions from journal and manage exits
            self._sync_portfolio_risk()
            self._manage_open_positions(indicator_frames)

            # Run all active strategies against all symbols
            all_signals = []
            for symbol, df in indicator_frames.items():
                if len(df) < 50:
                    continue
                symbol_signals = self._scan_symbol(symbol, df)
                all_signals.extend(symbol_signals)

            # Deduplicate: keep highest-confidence signal per symbol
            deduped = self._deduplicate_signals(all_signals)

            # Process each signal through ML + Risk gates
            for sig in deduped:
                self._process_signal(sig, indicator_frames.get(
                    sig.symbol.replace('.NS', ''), pd.DataFrame()))

            logger.info(f'=== SCAN COMPLETE === {len(all_signals)} raw → {len(deduped)} deduped')

        except Exception as e:
            logger.exception(f'Scan failed: {e}')

    def _scan_symbol(self, symbol: str, df: pd.DataFrame) -> list:
        """Run all active strategies on a single symbol. Per-symbol exception isolation."""
        signals = []
        from execution.strategy_state import strategy_state

        for strat in self.strategies:
            # Check strategy state manager (Strategy Lab ON/OFF switch)
            code = getattr(strat, 'code', '')
            name = getattr(strat, 'name', '')
            if not (strategy_state.is_enabled(code) or strategy_state.is_enabled(name)):
                continue

            # Regime filter: check optimal_regimes
            optimal = getattr(strat, 'optimal_regimes',
                              ['trending_up', 'trending_down', 'ranging', 'high_vol'])
            if self.active_regime not in optimal:
                continue

            # Hard shutoff: block by category (e.g., "factor" in bear market)
            # NOTE: these live on _regime_dict, set by set_active_regime(). They were
            # previously read as bare locals here, raising NameError on every symbol —
            # which the caller's `except Exception` swallowed as "no signals today".
            blocked_cats = self._regime_dict.get('blocked_categories', [])
            blocked_types = self._regime_dict.get('blocked_types', [])

            cat = getattr(strat, 'category', '')
            if cat in blocked_cats:
                continue

            # Hard shutoff: block by strategy type (e.g., "breakout" in downtrend)
            stype = getattr(strat, 'strategy_type', '')
            if stype in blocked_types:
                continue

            try:
                sig = strat.generate_signal(symbol, df)
                if sig and sig.is_valid(settings.MIN_RR):
                    signals.append(sig)
            except Exception as e:
                logger.exception(f'{strat.name} failed on {symbol}: {e}')

        return signals

    def _deduplicate_signals(self, signals: list) -> list:
        """Keep only highest-confidence signal per symbol."""
        best = {}
        for sig in signals:
            if sig.symbol not in best or sig.confidence > best[sig.symbol].confidence:
                best[sig.symbol] = sig
        return list(best.values())

    def _process_signal(self, sig, df: pd.DataFrame):
        """ML gate → Multi-Timeframe Confirmation → Risk gate → Size → Execute → Log."""
        # ── Intraday Cutoff Guard (No new position entries after 2:30 PM IST)
        import pytz
        from datetime import datetime
        now_ist = datetime.now(pytz.timezone('Asia/Kolkata'))
        if now_ist.hour > 14 or (now_ist.hour == 14 and now_ist.minute >= 30):
            logger.info(f"Cutoff Guard: skipping new entry for {sig.symbol} — past 2:30 PM IST cutoff")
            return

        # ── Earnings Guard
        try:
            from data.earnings_calendar import is_near_earnings
            if is_near_earnings(sig.symbol):
                logger.info(f"Earnings guard block: skipping {sig.symbol} — near earnings")
                return
        except ImportError:
            pass  # earnings calendar not available, skip guard

        # ── Multi-Timeframe Confirmation
        try:
            from data.multi_timeframe import MultiTimeframeAnalyzer
            confirmed, mtf_reason = MultiTimeframeAnalyzer.confirm_signal(df, None, sig.action)
            if not confirmed:
                logger.info(f"Multi-Timeframe filter: {sig.symbol} — {mtf_reason}")
                return
        except Exception as e:
            logger.warning(f"MTF confirmation error: {e}")

        # ── Build feature vector from indicator DataFrame
        features = {}
        if len(df) > 0:
            last = df.iloc[-1]
            for col in ['RSI_14', 'ADX_14', 'ATR_14', 'MACD_12_26_9',
                        'BB_UPPER', 'BB_LOWER', 'EMA_20', 'SMA_50', 'Volume']:
                if col in df.columns:
                    val = last.get(col, 0)
                    features[col.lower()] = float(val) if not pd.isna(val) else 0.0
            # Derived features
            if 'Close' in df.columns and 'ATR_14' in df.columns:
                close_val = float(last.get('Close', 0))
                atr_val = float(last.get('ATR_14', 1))
                features['atr_pct'] = round(atr_val / close_val * 100, 4) if close_val > 0 else 0
            if 'Volume' in df.columns and len(df) >= 20:
                vol_sma = float(df['Volume'].rolling(20).mean().iloc[-1])
                features['volume_ratio'] = round(float(last.get('Volume', 0)) / vol_sma, 4) if vol_sma > 0 else 1.0

        # ── ML Gate
        regime_dict = self._regime_dict
        ml_score, ml_explanation = self.scorer.score_with_explanation(
            sig, features, regime_dict
        )
        gate = self.scorer.get_gate(regime_dict)

        if ml_score < gate:
            logger.info(f'ML filtered: {sig.symbol} {sig.strategy_name} '
                        f'score={ml_score:.2f} < gate={gate:.2f}')
            self.journal.log_filtered(sig, ml_score, f'ml_score {ml_score:.2f} < {gate:.2f}')
            return

        # ── Circuit breaker (re-check in case it tripped during scan)
        can_trade, reason = self.breaker.can_trade(settings.CAPITAL)
        if not can_trade:
            logger.warning(f'Circuit breaker tripped — {reason} — cannot trade {sig.symbol}')
            return

        # ── Portfolio risk
        ok, reason = self.port_risk.check(sig)
        if not ok:
            logger.info(f'Portfolio risk: {reason}')
            self.journal.log_filtered(sig, ml_score, f'risk: {reason}')
            return

        # ── Position sizing (strategy-aware, regime-adjusted)
        open_positions = list(self.port_risk._open_positions.values())
        qty = self.sizer.calculate_qty(sig, settings.CAPITAL, open_positions, regime_dict)
        if qty <= 0:
            logger.info(f'Sizer returned qty=0 for {sig.symbol}')
            return

        # ── Execute via broker
        try:
            fill = self.broker.execute(sig, qty)
        except TypeError:
            # Fallback for OpenAlgoClient which has different signature
            fill = self.broker.execute(sig.action, sig.symbol, qty, sig.entry, sig.stop_loss)

        if fill and fill.get('status') == 'FILLED':
            # Register position for sector/portfolio tracking
            position_value = fill.get('fill_price', sig.entry) * qty
            self.port_risk.register_position(sig.symbol, position_value)

            # Log to trade journal
            self.journal.log_fill(sig, fill, ml_score, self.active_regime)

            # Record signal features for ML training
            if self.feature_store:
                try:
                    self.feature_store.record_signal(
                        signal=sig,
                        features=features,
                        ml_score=ml_score,
                        regime=self.active_regime,
                    )
                except Exception:
                    pass  # Don't let feature store failure block trading

            # P&L is recorded when the trade CLOSES (not on entry)
            # The circuit breaker will be fed real P&L in _manage_open_positions()
            # and square_off_intraday() when positions actually exit.

            # Check circuit breaker warning threshold
            warning, warning_msg = self.breaker.check_warning(settings.CAPITAL)
            if warning:
                logger.warning(f'Circuit breaker warning: {warning_msg}')
                try:
                    self.telegram.send_message(f'⚠️ {warning_msg}')
                except Exception:
                    pass

            # Send Telegram alert
            try:
                self.telegram.signal_alert(sig)
            except Exception:
                pass  # Don't let notification failure block trading

            logger.info(f'TRADE: {sig.action} {qty}x{sig.symbol} '
                        f'@{fill.get("fill_price", sig.entry):.2f} '
                        f'[{sig.strategy_name}] ML={ml_score:.2f}')
        elif fill:
            logger.info(f'Order not filled: {sig.symbol} status={fill.get("status")}')

    def _manage_open_positions(self, indicator_frames: dict):
        """Update trailing stops and evaluate exit rules using High/Low for accurate intraday detection."""
        open_trades = self.journal.get_open_trades()
        if open_trades is None or len(open_trades) == 0:
            return

        for _, trade in open_trades.iterrows():
            symbol = trade.get('symbol', '').replace('.NS', '')
            if symbol not in indicator_frames:
                continue

            df = indicator_frames[symbol]
            if len(df) == 0:
                continue

            current_price = float(df['Close'].iloc[-1])
            high_price = float(df['High'].iloc[-1]) if 'High' in df.columns else current_price
            low_price = float(df['Low'].iloc[-1]) if 'Low' in df.columns else current_price
            atr_val = float(df['ATR_14'].iloc[-1]) if 'ATR_14' in df.columns else current_price * 0.02

            # Also try real-time LTP for more accurate exit evaluation
            live_price = self._fetch_live_ltp(f"{symbol}.NS", current_price)
            # Use the most recent data point: live if available, else close
            check_price = live_price if abs(live_price - current_price) / current_price < 0.05 else current_price

            action = str(trade.get('action', 'BUY')).upper()
            is_long = action in ['BUY', 'LONG']
            entry_price = float(trade.get('fill_price', trade.get('entry', current_price)))
            stop_loss = float(trade.get('stop_loss', entry_price * 0.98 if is_long else entry_price * 1.02))
            target_price = float(trade.get('target', entry_price * 1.03 if is_long else entry_price * 0.97))
            qty = int(trade.get('qty', 1))
            trade_id = int(trade.get('id', 0))

            position = {
                'entry': entry_price,
                'stop_loss': stop_loss,
                'atr': atr_val,
                'highest_price': max(entry_price, high_price, check_price),
                'phase': 'initial',
            }

            # 1. Target (Take-Profit) Hit Check — use High for longs, Low for shorts
            if is_long and (high_price >= target_price or check_price >= target_price):
                exit_at = target_price  # Filled at target (limit order simulation)
                logger.info(f'TARGET HIT {symbol}: high={high_price:.2f}/live={check_price:.2f} >= target={target_price:.2f}')
                self.journal.close_trade(trade_id, 'target_hit', exit_at)
                self.port_risk.close_position(trade.get('symbol', ''))
                pnl = (exit_at - entry_price) * qty
                self.breaker.record_trade_pnl(pnl)
                continue
            elif not is_long and (low_price <= target_price or check_price <= target_price):
                exit_at = target_price
                logger.info(f'TARGET HIT {symbol} (Short): low={low_price:.2f}/live={check_price:.2f} <= target={target_price:.2f}')
                self.journal.close_trade(trade_id, 'target_hit', exit_at)
                self.port_risk.close_position(trade.get('symbol', ''))
                pnl = (entry_price - exit_at) * qty
                self.breaker.record_trade_pnl(pnl)
                continue

            # 2. Trailing Stop & Stop Loss Hit Check — use Low for longs, High for shorts
            new_sl = self.trailing.update(symbol, check_price, position) if is_long else stop_loss

            if is_long and (low_price <= new_sl or check_price <= new_sl):
                exit_at = new_sl  # Stopped out at stop price
                logger.info(f'STOP HIT {symbol}: low={low_price:.2f}/live={check_price:.2f} <= SL={new_sl:.2f}')
                self.journal.close_trade(trade_id, 'trailing_stop', exit_at)
                self.port_risk.close_position(trade.get('symbol', ''))
                pnl = (exit_at - entry_price) * qty
                self.breaker.record_trade_pnl(pnl)
            elif not is_long and (high_price >= new_sl or check_price >= new_sl):
                exit_at = new_sl
                logger.info(f'STOP HIT {symbol} (Short): high={high_price:.2f}/live={check_price:.2f} >= SL={new_sl:.2f}')
                self.journal.close_trade(trade_id, 'stop_loss', exit_at)
                self.port_risk.close_position(trade.get('symbol', ''))
                pnl = (entry_price - exit_at) * qty
                self.breaker.record_trade_pnl(pnl)

    def _fetch_live_ltp(self, symbol: str, fallback: float) -> float:
        """Fetch real-time last traded price via yfinance."""
        try:
            import yfinance as yf
            yf_symbol = symbol if ('.' in symbol or '^' in symbol) else f"{symbol}.NS"
            ticker = yf.Ticker(yf_symbol)
            hist = ticker.history(period='1d', interval='1m')
            if not hist.empty:
                return float(hist['Close'].iloc[-1])
        except Exception:
            pass
        return fallback

    def square_off_intraday(self):
        """Auto square-off all intraday positions at 15:15 using real market prices."""
        logger.info('Auto square-off: closing all intraday positions')

        open_trades = self.journal.get_open_trades()
        if open_trades is not None and len(open_trades) > 0:
            for _, trade in open_trades.iterrows():
                symbol = trade.get('symbol', '')
                entry_price = float(trade.get('fill_price', trade.get('entry', 0)))
                # Fetch actual market price — never fall back to target
                exit_price = self._fetch_live_ltp(symbol, entry_price)
                self.journal.close_trade(
                    trade.get('id', 0), 'square_off_1515', exit_price
                )
                self.port_risk.close_position(symbol)
                logger.info(f'Squared off {symbol} @ {exit_price:.2f} (entry was {entry_price:.2f})')
            logger.info(f'Squared off {len(open_trades)} positions')

        # Reset daily circuit breaker
        self.breaker.reset_daily()

    def send_daily_summary(self):
        """Send daily P&L summary via Telegram at 15:35."""
        stats = self.journal.daily_stats()
        try:
            self.telegram.daily_summary(
                pnl=stats.get('pnl', 0),
                trades=stats.get('trades', 0),
                win_rate=(stats['wins'] / stats['trades'] * 100) if stats.get('trades', 0) > 0 else 0
            )
        except Exception as e:
            logger.exception(f'Failed to send daily summary: {e}')

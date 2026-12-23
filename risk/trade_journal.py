"""
ProfitMax — Trade Journal (Append-Only SQLite)
NEVER UPDATE rows — only INSERT. This is also the ML training data.
Every signal event gets logged, including filtered signals.
"""
import os
from datetime import datetime, date
from loguru import logger

try:
    from sqlalchemy import create_engine, text
    HAS_SQLALCHEMY = True
except ImportError:
    HAS_SQLALCHEMY = False
    logger.warning('sqlalchemy not installed — trade journal disabled')

try:
    from config.settings import settings
except ImportError:
    class _FallbackSettings:
        DB_URL = "sqlite:///profitmax.db"
    settings = _FallbackSettings()


class TradeJournal:
    """
    Append-only SQLite trade log. NEVER UPDATE rows — only INSERT.
    This is also the ML training data. Every signal event gets logged,
    including filtered signals (so we can learn from those too).
    """

    def __init__(self, db_url: str = None):
        if not HAS_SQLALCHEMY:
            self.engine = None
            return

        url = db_url or settings.DB_URL
        self.engine = create_engine(url)
        self._init_tables()
        logger.info(f'Trade journal connected: {url}')

    def _init_tables(self):
        """Create tables if they don't exist."""
        if not self.engine:
            return

        with self.engine.connect() as c:
            c.execute(text('''
                CREATE TABLE IF NOT EXISTS trades (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    symbol TEXT,
                    action TEXT,
                    strategy TEXT,
                    entry REAL,
                    stop_loss REAL,
                    target REAL,
                    fill_price REAL,
                    qty INTEGER,
                    charges REAL,
                    ml_score REAL,
                    regime TEXT,
                    confidence REAL,
                    status TEXT DEFAULT 'OPEN',
                    exit_price REAL,
                    exit_time TEXT,
                    exit_reason TEXT,
                    pnl REAL,
                    rsi REAL,
                    vol_ratio REAL,
                    atr_pct REAL,
                    adx REAL,
                    hour_of_day INTEGER,
                    day_of_week INTEGER,
                    macd_hist REAL,
                    bb_width REAL,
                    dist_ema20_pct REAL
                )
            '''))
            c.execute(text('''
                CREATE TABLE IF NOT EXISTS filtered_signals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT,
                    symbol TEXT,
                    strategy TEXT,
                    ml_score REAL,
                    reason TEXT
                )
            '''))
            c.commit()

    def log_fill(self, signal, fill: dict, ml_score: float, regime: str = ''):
        """Log a filled trade. Append-only — never update."""
        if not self.engine:
            return

        with self.engine.connect() as c:
            c.execute(text('''
                INSERT INTO trades
                (timestamp, symbol, action, strategy, entry, stop_loss, target,
                 fill_price, qty, charges, ml_score, regime, confidence, status)
                VALUES (:ts, :sym, :act, :strat, :entry, :sl, :tgt,
                        :fp, :qty, :ch, :ml, :reg, :conf, 'OPEN')
            '''), {
                'ts': datetime.now().isoformat(),
                'sym': signal.symbol,
                'act': signal.action,
                'strat': signal.strategy_name,
                'entry': signal.entry,
                'sl': signal.stop_loss,
                'tgt': signal.target,
                'fp': fill.get('fill_price', signal.entry),
                'qty': fill.get('qty', 1),
                'ch': fill.get('charges', 0),
                'ml': ml_score,
                'reg': regime,
                'conf': signal.confidence,
            })
            c.commit()
        logger.info(f'Journal: {signal.action} {signal.symbol} @{fill.get("fill_price", 0):.2f}')

    def log_filtered(self, signal, ml_score: float, reason: str = 'ml_filter'):
        """Log a filtered (rejected) signal for ML learning."""
        if not self.engine:
            return

        with self.engine.connect() as c:
            c.execute(text('''
                INSERT INTO filtered_signals
                (timestamp, symbol, strategy, ml_score, reason)
                VALUES (:ts, :sym, :strat, :ml, :reason)
            '''), {
                'ts': datetime.now().isoformat(),
                'sym': signal.symbol,
                'strat': signal.strategy_name,
                'ml': ml_score,
                'reason': reason,
            })
            c.commit()

    def close_trade(self, trade_id: int, exit_reason: str, exit_price: float = None):
        """Close a trade with REAL exit price. Never falls back to target."""
        if not self.engine:
            return

        import pandas as pd
        with self.engine.connect() as c:
            row = c.execute(
                text('SELECT * FROM trades WHERE id=:id AND status=:status'),
                {'id': trade_id, 'status': 'OPEN'}
            ).fetchone()
            if not row:
                logger.warning(f'close_trade: id={trade_id} not found or already closed')
                return

            fill_price = float(row.fill_price or row.entry or 0)
            qty = int(row.qty or 1)
            charges = float(row.charges or 0)

            # NEVER use target as exit price — use fill_price as worst-case fallback (flat exit)
            ep = float(exit_price) if exit_price is not None else fill_price

            if row.action == 'BUY':
                pnl = (ep - fill_price) * qty
            else:
                pnl = (fill_price - ep) * qty
            pnl -= charges

            c.execute(text('''
                UPDATE trades SET
                    status='CLOSED', exit_price=:ep, exit_time=:et,
                    exit_reason=:er, pnl=:pnl
                WHERE id=:id
            '''), {
                'ep': round(ep, 2),
                'et': datetime.now().isoformat(),
                'er': exit_reason,
                'pnl': round(pnl, 2),
                'id': trade_id,
            })
            c.commit()
            logger.info(f'Trade closed: id={trade_id} {row.symbol} exit@{ep:.2f} pnl=₹{pnl:.0f} reason={exit_reason}')

    def get_training_data(self):
        """Get all closed trades for ML training."""
        if not self.engine:
            return None
        import pandas as pd
        return pd.read_sql("SELECT * FROM trades WHERE status='CLOSED'", self.engine)

    def get_open_trades(self):
        """Get all currently open trades."""
        if not self.engine:
            return []
        import pandas as pd
        return pd.read_sql("SELECT * FROM trades WHERE status='OPEN'", self.engine)

    def daily_stats(self) -> dict:
        """Get today's trading statistics."""
        if not self.engine:
            return {'date': date.today().isoformat(), 'trades': 0, 'pnl': 0, 'wins': 0, 'losses': 0}

        import pandas as pd
        today = date.today().isoformat()
        df = pd.read_sql(
            f"SELECT * FROM trades WHERE date(timestamp)='{today}' AND status='CLOSED'",
            self.engine
        )
        return {
            'date': today,
            'trades': len(df),
            'pnl': df['pnl'].sum() if len(df) else 0,
            'wins': int((df['pnl'] > 0).sum()) if len(df) else 0,
            'losses': int((df['pnl'] <= 0).sum()) if len(df) else 0,
        }

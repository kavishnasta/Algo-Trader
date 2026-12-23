"""
ProfitMax v6 — ML Feature Store
=================================
SQLite-backed feature storage for ML model training.
Records features at signal-generation time + trade outcomes.
Used for:
  1. LightGBM training data (features + outcome)
  2. Post-hoc signal quality analysis
  3. Feature importance tracking over time
"""
import os
import json
import sqlite3
from datetime import datetime
from typing import Dict, Optional, List
from loguru import logger


DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "profitmax.db")


class FeatureStore:
    """Stores signal features + outcomes for ML training."""

    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        self._init_table()

    def _init_table(self):
        """Create feature store table if it doesn't exist."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS signal_features (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        timestamp TEXT NOT NULL,
                        symbol TEXT NOT NULL,
                        strategy_name TEXT NOT NULL,
                        strategy_code TEXT,
                        action TEXT,
                        entry_price REAL,
                        stop_loss REAL,
                        target REAL,
                        risk_reward REAL,
                        confidence REAL,
                        ml_score REAL,
                        regime TEXT,
                        features_json TEXT,
                        outcome INTEGER DEFAULT NULL,
                        exit_price REAL DEFAULT NULL,
                        pnl REAL DEFAULT NULL,
                        pnl_pct REAL DEFAULT NULL,
                        exit_reason TEXT DEFAULT NULL,
                        exit_timestamp TEXT DEFAULT NULL,
                        created_at TEXT DEFAULT CURRENT_TIMESTAMP
                    )
                """)
                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_sf_symbol
                    ON signal_features(symbol)
                """)
                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_sf_strategy
                    ON signal_features(strategy_name)
                """)
                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_sf_outcome
                    ON signal_features(outcome)
                """)
        except Exception as e:
            logger.error(f"Feature store init failed: {e}")

    def record_signal(
        self,
        signal,
        features: Dict[str, float],
        ml_score: float = 0.0,
        regime: str = "unknown",
    ) -> Optional[int]:
        """
        Record a signal with its features at generation time.
        Returns the row ID for later outcome update.
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.execute("""
                    INSERT INTO signal_features
                    (timestamp, symbol, strategy_name, strategy_code, action,
                     entry_price, stop_loss, target, risk_reward, confidence,
                     ml_score, regime, features_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    datetime.now().isoformat(),
                    getattr(signal, 'symbol', ''),
                    getattr(signal, 'strategy_name', ''),
                    getattr(signal, 'strategy_code', ''),
                    getattr(signal, 'action', ''),
                    getattr(signal, 'entry', 0),
                    getattr(signal, 'stop_loss', 0),
                    getattr(signal, 'target', 0),
                    getattr(signal, 'risk_reward', 0),
                    getattr(signal, 'confidence', 0),
                    ml_score,
                    regime,
                    json.dumps(features),
                ))
                row_id = cursor.lastrowid
                logger.debug(f"Feature store: recorded signal {row_id} for "
                             f"{signal.strategy_name}/{signal.symbol}")
                return row_id
        except Exception as e:
            logger.error(f"Feature store record failed: {e}")
            return None

    def update_outcome(
        self,
        row_id: int,
        outcome: int,
        exit_price: float,
        pnl: float,
        pnl_pct: float,
        exit_reason: str,
    ):
        """
        Update a signal record with trade outcome.
        Args:
            row_id: The signal's feature store ID.
            outcome: 1 = win (profitable), 0 = loss.
            exit_price: Actual exit price.
            pnl: Net P&L in INR.
            pnl_pct: P&L as percentage.
            exit_reason: Why the trade closed (sl, tp, signal, trailing_stop, etc.)
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute("""
                    UPDATE signal_features
                    SET outcome = ?, exit_price = ?, pnl = ?, pnl_pct = ?,
                        exit_reason = ?, exit_timestamp = ?
                    WHERE id = ?
                """, (outcome, exit_price, pnl, pnl_pct, exit_reason,
                      datetime.now().isoformat(), row_id))
        except Exception as e:
            logger.error(f"Feature store outcome update failed: {e}")

    def get_training_data(self, min_trades: int = 50) -> Optional['pd.DataFrame']:
        """
        Fetch completed trades with features for ML training.
        Only returns records where outcome is not NULL.
        """
        import pandas as pd
        try:
            with sqlite3.connect(self.db_path) as conn:
                df = pd.read_sql_query("""
                    SELECT * FROM signal_features
                    WHERE outcome IS NOT NULL
                    ORDER BY timestamp ASC
                """, conn)

            if len(df) < min_trades:
                logger.info(f"Feature store: {len(df)} completed trades "
                            f"(need {min_trades} for training)")
                return None

            # Parse features JSON
            features_list = []
            for _, row in df.iterrows():
                try:
                    feats = json.loads(row['features_json'])
                    feats['outcome'] = row['outcome']
                    feats['strategy_name'] = row['strategy_name']
                    feats['risk_reward'] = row['risk_reward']
                    feats['confidence'] = row['confidence']
                    features_list.append(feats)
                except (json.JSONDecodeError, TypeError):
                    continue

            if features_list:
                return pd.DataFrame(features_list)
            return None

        except Exception as e:
            logger.error(f"Feature store training data fetch failed: {e}")
            return None

    def get_stats(self) -> dict:
        """Get feature store statistics for dashboard display."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                total = conn.execute(
                    "SELECT COUNT(*) FROM signal_features"
                ).fetchone()[0]
                completed = conn.execute(
                    "SELECT COUNT(*) FROM signal_features WHERE outcome IS NOT NULL"
                ).fetchone()[0]
                wins = conn.execute(
                    "SELECT COUNT(*) FROM signal_features WHERE outcome = 1"
                ).fetchone()[0]
                pending = conn.execute(
                    "SELECT COUNT(*) FROM signal_features WHERE outcome IS NULL"
                ).fetchone()[0]

            return {
                "total_signals": total,
                "completed_trades": completed,
                "pending_trades": pending,
                "wins": wins,
                "losses": completed - wins,
                "win_rate": round(wins / completed * 100, 1) if completed > 0 else 0,
                "ready_for_training": completed >= 50,
            }
        except Exception as e:
            return {"error": str(e)}


# Singleton
feature_store = FeatureStore()

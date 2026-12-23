from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional, List
import pandas as pd

@dataclass
class Signal:
    action: str          # "BUY" | "SELL"
    symbol: str
    entry: float
    stop_loss: float
    target: float
    confidence: float    # 0.0 - 1.0 (strategy's own estimate)
    strategy_name: str
    timeframe: str
    reason: str          # Human-readable: why this signal fired

    @property
    def risk_reward(self) -> float:
        risk = abs(self.entry - self.stop_loss)
        if risk == 0: return 0
        return abs(self.target - self.entry) / risk

    def is_valid(self, min_rr: float = 1.5) -> bool:
        return self.risk_reward >= min_rr and self.entry > 0 and self.stop_loss > 0


class BaseStrategy(ABC):
    def __init__(self, name: str, code: str, category: str, 
                 sl_pct: float = 0.02, tp_pct: float = 0.04, 
                 direction: str = "long", timeframe: str = "15m"):
        self.name = name
        self.code = code
        self.category = category
        self.sl_pct = sl_pct
        self.tp_pct = tp_pct
        self.direction = direction
        self.timeframe = timeframe
        self.universe: List[str] = []
        self.optimal_regimes: List[str] = ["trending_up", "trending_down", "ranging", "high_vol"]

    @abstractmethod
    def generate_signals(self, df: pd.DataFrame) -> tuple:
        """
        Vectorized signal generation for backtesting.
        Returns: (entries_series, exits_series)
        """
        pass

    @abstractmethod
    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        """
        Single signal generation for live trading.
        MUST use df.iloc[-2] for conditions to prevent lookahead bias.
        """
        pass

    def on_fill(self, trade: dict): pass
    def on_stop_hit(self, trade: dict): pass
    def on_target_hit(self, trade: dict): pass

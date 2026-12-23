"""
ProfitMax — Type-Safe Configuration
Pydantic BaseSettings loading from .env file.
All constants and secrets centralized here.
"""
from pydantic_settings import BaseSettings
from typing import List


class Settings(BaseSettings):
    # ── Capital & Risk ──
    PAPER_CAPITAL: float = 1000000.0    # Paper simulation capital (INR)
    LIVE_CAPITAL: float = 500000.0      # Real money live trading capital (INR)
    CAPITAL: float = 1000000.0          # Active trading capital (INR)
    RISK_PCT: float = 0.01              # 1% risk per trade
    MAX_POSITIONS: int = 10             # Max concurrent open trades
    DAILY_LOSS_LIMIT: float = 0.02      # Circuit breaker at -2%
    MAX_POSITION_PCT: float = 0.15      # No single position > 15% capital
    MAX_SECTOR_EXPOSURE: float = 0.30   # No sector > 30% capital
    MIN_RR: float = 1.5                 # Reject signals with R:R < 1.5

    # ── ML ──
    ML_CONFIDENCE_THRESHOLD: float = 0.60  # Min score to trade
    ML_MIN_TRADES: int = 200               # Min trades before training

    # ── Execution ──
    BROKER_MODE: str = "paper"          # "paper" | "aliceblue" | "openalgo" | "kite"
    OPENALGO_BASE_URL: str = "http://localhost:5000"
    OPENALGO_API_KEY: str = ""

    # ── Alice Blue ──
    ALICE_USER_ID: str = ""             # Alice Blue user/client ID
    ALICE_API_KEY: str = ""             # Alice Blue API key from developer console
    ALICE_TOTP_SECRET: str = ""         # TOTP secret for auto-login (from authenticator setup)

    # ── Data ──
    WATCHLIST: List[str] = [
        "RELIANCE.NS", "HDFCBANK.NS", "TCS.NS", "INFY.NS", "ICICIBANK.NS",
        "AXISBANK.NS", "SBIN.NS", "BAJFINANCE.NS", "KOTAKBANK.NS", "LT.NS",
        "HINDUNILVR.NS", "ITC.NS", "WIPRO.NS", "MARUTI.NS", "BHARTIARTL.NS",
        "ADANIENT.NS", "SUNPHARMA.NS", "TITAN.NS", "ASIANPAINT.NS", "ULTRACEMCO.NS", "POWERGRID.NS",
    ]
    NIFTY_SYMBOL: str = "^NSEI"

    # ── Telegram ──
    TELEGRAM_TOKEN: str = ""
    TELEGRAM_CHAT_ID: str = ""

    # ── Database ──
    DB_URL: str = "sqlite:///profitmax.db"
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()

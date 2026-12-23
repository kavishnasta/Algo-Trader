# ProfitMax — Algorithmic Trading System for NSE/Nifty 50

A production-grade automated trading system for the Indian equity market (NSE Nifty 50). Built with a 7-layer architecture spanning data ingestion, 40+ technical indicators, 15+ trading strategies across 7 families, ML-powered signal scoring, portfolio risk management, and automated execution.

## Architecture

`
Layer 1: Data Pipeline     → NSE OHLCV ingestion via yfinance, quality guards, gap handling
Layer 2: Indicator Engine  → 40+ vectorized indicators (EMA, RSI, MACD, Bollinger, ADX, VWAP, OBV...)
Layer 3: Strategy Registry → 15+ strategies across 7 families (Trend, Factor, Hybrid, Indicator, Options, PA, Volatility)
Layer 4: ML Signal Scorer  → XGBoost classifier with feature engineering, regime detection, cross-sectional ranking
Layer 5: Portfolio Risk     → Position sizing (1% risk/trade), sector caps, correlation filters
Layer 6: Execution          → OpenAlgo broker integration, paper trading mode, kill switch
Layer 7: Monitoring         → Streamlit dashboard, Telegram alerts, automated reporting
`

## Key Features

- **Walk-Forward Validation**: Every strategy backtested with honest OOS (out-of-sample) validation — no lookahead bias
- **ML Signal Filtering**: XGBoost model scores signals with probability threshold (>0.6) before execution
- **Regime Detection**: HMM-based market regime detector adapts strategy allocation dynamically
- **Risk Management**: 1% risk per trade, sector concentration limits, daily drawdown kill switch
- **Factor Research Pipeline**: Automated factor discovery, scoring, and portfolio construction
- **15-Minute Scheduling**: APScheduler runs cycles during live NSE hours (9:15 AM – 3:30 PM IST)

## Strategy Families

| Family | Count | Description |
|--------|-------|-------------|
| CORE | 6 | Trend following, breakout, pullback strategies |
| FACTOR | 4 | Cross-sectional momentum, mean reversion |
| HYBRID | 8 | Multi-signal combinations (VWAP+RSI, ORB, Gap) |
| INDICATOR | 8 | Pure indicator-based (RSI divergence, BB squeeze) |
| OPTIONS | 4 | Options-aware strategies |
| PA (Price Action) | 6 | Candlestick patterns, support/resistance |
| VOLATILITY | 5 | Volatility expansion/contraction plays |

## Tech Stack

- **Language**: Python 3.10+
- **ML**: XGBoost, scikit-learn, HMMLearn
- **Data**: yfinance, pandas, numpy
- **Viz**: Streamlit, Plotly, matplotlib, seaborn
- **Scheduling**: APScheduler (Asia/Kolkata timezone)
- **Database**: SQLAlchemy + SQLite (trade journal)
- **Alerts**: python-telegram-bot
- **Config**: pydantic-settings, loguru

## Project Structure

`
profitmax/
├── data/           # Data ingestion, quality guards, indicator computation
├── strategies/     # 15+ strategies across 7 families + quarantine
├── ml/             # XGBoost signal scorer, feature engineering, regime detection
├── backtest/       # Walk-forward backtesting engine
├── risk/           # Position sizing, portfolio risk management
├── execution/      # Broker integration, order management
├── core/           # Trading engine, orchestration
├── dashboard/      # Streamlit real-time dashboard
├── analytics/      # Performance analytics, factor research
├── alerts/         # Telegram notifications
├── monitoring/     # System health, heartbeat
├── portfolio/      # Portfolio construction, rebalancing
├── config/         # Configuration management
├── scheduler.py    # Live trading scheduler (APScheduler)
└── main.py         # Entry point
`

## Quick Start

`ash
pip install -r requirements.txt
cp .env.example .env  # Add your API keys

# Run backtest
python run_full_backtest.py

# Start live trading (paper mode by default)
python main.py

# Launch dashboard
streamlit run dashboard/app.py
`

## Disclaimer

This is an educational/research project. Past performance does not guarantee future results. Use at your own risk. Paper trading is the default mode — live trading requires explicit configuration.

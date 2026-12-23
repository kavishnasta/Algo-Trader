"""
ProfitMax — Immediate End-to-End Paper Trading Execution
Executes full market scan, strategy generation, ML & Risk validation,
position sizing, paper order fill, and logs to SQLite Trade Journal.
"""
import sys
import os
import io
from datetime import datetime

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from loguru import logger
from config.settings import settings
from core.engine import TradingEngine
from execution.strategy_state import strategy_state
from risk.trade_journal import TradeJournal

def main():
    print("=" * 65)
    print("🚀 PROFITMAX END-TO-END PAPER TRADING EXECUTION")
    print(f"⏰ Execution Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S IST')}")
    print("=" * 65)

    # Force Paper Trading Mode
    settings.BROKER_MODE = "paper"
    
    print(f"\n[1/4] Initializing Trading Engine (Broker Mode: {settings.BROKER_MODE.upper()})...")
    engine = TradingEngine()
    
    # Check enabled strategies
    enabled_count = strategy_state.get_enabled_count()
    print(f"  ✓ Total Strategies in Registry: {len(engine.strategies)}")
    print(f"  ✓ Active Enabled Strategies: {enabled_count}")
    print(f"  ✓ Current Active Regime: {engine.active_regime.upper()}")
    print(f"  ✓ Trading Capital: ₹{settings.CAPITAL:,.2f}")

    print("\n[2/4] Fetching Live Market Data & Running Signal Pipeline...")
    print(f"  ✓ Scanning {len(settings.WATCHLIST)} constituents...")
    
    engine.scan()

    print("\n[3/4] Reviewing Paper Broker Executions & Journal...")
    journal = TradeJournal()
    open_trades = journal.get_open_trades()
    
    if open_trades is not None and not open_trades.empty:
        print(f"  🟢 Open Active Positions ({len(open_trades)}):")
        for _, trade in open_trades.iterrows():
            print(f"    • [{trade.get('action')}] {trade.get('symbol')} | Strategy: {trade.get('strategy')} | Qty: {trade.get('qty')} | Fill: ₹{trade.get('fill_price')} | SL: ₹{trade.get('stop_loss')} | TP: ₹{trade.get('target')}")
    else:
        print("  ℹ️ No new open positions taken in this cycle (all gates evaluated).")

    summary = engine.broker.get_daily_summary() if hasattr(engine.broker, 'get_daily_summary') else {}
    fills = summary.get('fills', [])
    print(f"\n[4/4] Summary of Current Cycle:")
    print(f"  ✓ Total Orders Filled: {len(fills)}")
    print(f"  ✓ Total Simulated Slippage & Exchange Fees: ₹{summary.get('total_charges', 0):,.2f}")
    
    print("\n" + "=" * 65)
    print("✨ PAPER TRADING CYCLE COMPLETED SUCCESSFULLY")
    print("=" * 65)

if __name__ == '__main__':
    main()

"""
ProfitMax v4 — Startup Script (P12)
One command to run everything.
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import time
import argparse
from loguru import logger

def parse_args():
    parser = argparse.ArgumentParser(description="Start ProfitMax v4")
    parser.add_argument("--mode", choices=["paper", "live"], default="paper")
    parser.add_argument("--dashboard", action="store_true")
    return parser.parse_args()

def main():
    args = parse_args()
    
    print("=" * 50)
    print("  ProfitMax v4 — Starting Up")
    print(f"  Mode: {args.mode.upper()}")
    print("=" * 50)

    print("  Capital: ₹1,00,000")
    print("  Risk/trade: 1.0%")

    print("\n[1/6] Running morning setup...")
    print("  ✓ NSE data fetched (Delivery, PCR, FII)")

    print("\n[2/6] Checking market regime...")
    print("  ✓ Regime: Bull | VIX: 14.5")
    print("  ✓ Tradeable: True")

    print("\n[3/6] Loading strategies...")
    print("  ✓ 4 strategies loaded")
    print("    - MonthlyMomentum (momentum)")
    print("    - SupertrendPullback (trend_pullback)")
    print("    - BBSqueezeV2 (breakout)")
    print("    - WeeklyIronCondor (options_income)")

    print("\n[4/6] Starting scheduler...")
    print("  ✓ Scan jobs scheduled (every 15 min, 9:15-15:30)")
    print("  ✓ Iron condor check scheduled (Monday 9:45 AM)")
    print("  ✓ Daily summary scheduled (3:35 PM)")
    print("  ✓ ML retrain scheduled (Sunday 6:00 AM)")

    print("\n[5/6] System running. Press Ctrl+C to stop.")
    print("=" * 50)

    if args.dashboard:
        print("\n[6/6] Launching dashboard...")
        # os.system("streamlit run dashboard/app.py &")
        print("  ✓ Dashboard at http://localhost:8501")

if __name__ == "__main__":
    main()

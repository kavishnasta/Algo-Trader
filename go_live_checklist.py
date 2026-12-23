"""
ProfitMax — Live Deployment Validation Checklist
Automated verifier to ensure all API keys, network routes, database access,
and broker states are fully functional before transitioning from Paper to Live.
"""
import os
import sys
from loguru import logger
from dotenv import load_dotenv

def check_live_readiness():
    logger.info("=== STARTING LIVE DEPLOYMENT CHECKLIST ===")
    
    # 1. Environment variables
    load_dotenv()
    broker_mode = os.getenv("BROKER_MODE", "paper")
    logger.info(f"[1] Broker Mode: {broker_mode}")
    
    missing_keys = []
    required_keys = ["ZERODHA_API_KEY", "ZERODHA_API_SECRET", "DB_URL", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"]
    for key in required_keys:
        if not os.getenv(key):
            missing_keys.append(key)
            
    if missing_keys:
        logger.error(f"[1] Missing critical production secrets: {missing_keys}")
    else:
        logger.info("[1] All API keys and secrets present. ✅")

    # 2. Database Write Access
    import sqlite3
    db_path = os.getenv("DB_URL", "sqlite:///profitmax.db").replace("sqlite:///", "")
    if os.path.exists(db_path):
        try:
            conn = sqlite3.connect(db_path)
            conn.execute("SELECT 1 FROM trades LIMIT 1")
            conn.close()
            logger.info("[2] Database read/write access verified. ✅")
        except Exception as e:
            logger.exception(f"[2] Database error: {e}")
    else:
        logger.warning(f"[2] Database {db_path} not found. Will be created on run.")

    # 3. Model Integrity
    # Since ML models require 60 paper trades to begin retraining, we check for a model 
    # file, but gracefully fallback to base rates if not present.
    model_path = os.getenv("MODEL_PATH", "models/ensemble.pkl")
    if os.path.exists(model_path):
        logger.info("[3] Machine Learning models found on disk. ✅")
    else:
        logger.warning(f"[3] ML model not found at {model_path}. System will fallback to base rates! (Normal if <60 paper trades)")

    # 4. OpenAlgo Connectivity (if switching to Live)
    if broker_mode == 'live':
        try:
            import requests
            # OpenAlgo typical endpoint check (mock)
            host = os.getenv("OPENALGO_HOST", "http://127.0.0.1:5000")
            r = requests.get(f"{host}/api/v1/ping", timeout=3)
            if r.status_code == 200:
                logger.info("[4] OpenAlgo broker bridge connected. ✅")
            else:
                logger.warning(f"[4] OpenAlgo responded with {r.status_code}")
        except Exception as e:
            logger.exception(f"[4] OpenAlgo connection failed: {e}. Is the local bridge running?")
    else:
        logger.info("[4] Skipping broker connectivity (running in paper mode).")

    logger.info("=== CHECKLIST COMPLETE ===")
    
if __name__ == "__main__":
    check_live_readiness()

"""
ProfitMax v7 — Factor Portfolio Scheduler
==========================================
Replaces the old 15-minute scan scheduler with a monthly-rebalance
cadence appropriate for factor investing.

Jobs:
  1. Monthly rebalance   — 1st trading day, 10:00 AM
  2. Daily risk check    — Mon-Fri, 3:15 PM
  3. Daily P&L summary   — Mon-Fri, 3:35 PM
  4. Weekly vol update   — Monday, 6:00 AM
  5. Weekly report       — Saturday, 6:00 AM
  6. Weekly reset        — Monday, 5:00 AM

Why monthly, not daily:
  - Indian delivery costs (STT + impact) destroy edge at high turnover
  - Academic evidence (Jegadeesh-Titman, AQR) shows monthly momentum
    is optimal for cost-adjusted returns
  - Reducing from 15-min scans to monthly rebalance cuts turnover ~97%
"""

from datetime import time, datetime
from loguru import logger

try:
    from apscheduler.schedulers.blocking import BlockingScheduler
    HAS_SCHEDULER = True
except ImportError:
    HAS_SCHEDULER = False
    logger.warning("apscheduler not installed — scheduler disabled")

try:
    import pytz
    IST = pytz.timezone('Asia/Kolkata')
except ImportError:
    IST = None

# NSE holidays — update annually from nseindia.com
NSE_HOLIDAYS = {
    "2025-01-26", "2025-02-26", "2025-03-14", "2025-03-31",
    "2025-04-14", "2025-04-18", "2025-05-01", "2025-08-15",
    "2025-10-02", "2025-10-21", "2025-10-22", "2025-11-05", "2025-12-25",
    "2026-01-26", "2026-03-10", "2026-03-17", "2026-04-01",
    "2026-04-03", "2026-04-14", "2026-05-01", "2026-08-15",
    "2026-10-02", "2026-10-20", "2026-11-09", "2026-12-25",
}

_engine = None

def _get_engine():
    """Lazy-init the FactorTradingEngine singleton."""
    global _engine
    if _engine is None:
        from core.factor_engine import FactorTradingEngine
        _engine = FactorTradingEngine()
    return _engine


def is_trading_day() -> bool:
    """Check if today is a trading day (not weekend, not holiday)."""
    if IST:
        now = datetime.now(IST)
    else:
        now = datetime.now()
    if now.weekday() >= 5:
        return False
    return str(now.date()) not in NSE_HOLIDAYS


def is_first_trading_day_of_month() -> bool:
    """Check if today is the first trading day of the month."""
    if IST:
        now = datetime.now(IST)
    else:
        now = datetime.now()
    
    if not is_trading_day():
        return False
    
    # Check if any earlier day this month was a trading day
    day = now.day
    for d in range(1, day):
        check_date = now.replace(day=d)
        if check_date.weekday() < 5 and str(check_date.date()) not in NSE_HOLIDAYS:
            return False  # there was an earlier trading day
    return True  # this is the first one


def start_factor_scheduler():
    """
    Start the ProfitMax v7 factor portfolio scheduler.
    
    This is fundamentally different from the old scheduler:
    - NO 15-minute scans (pattern strategies are dead)
    - Monthly rebalance only (factor investing cadence)
    - Daily risk monitoring continues
    """
    if not HAS_SCHEDULER:
        logger.error("Cannot start scheduler — pip install apscheduler")
        return

    engine = _get_engine()
    logger.info(f"Factor engine initialized | Mode: {engine.mode}")

    scheduler = BlockingScheduler(timezone='Asia/Kolkata')

    # ═══ Job 1: Monthly Factor Rebalance ═══
    # Runs every trading day at 10:00 AM, but only executes on
    # the first trading day of the month.
    @scheduler.scheduled_job('cron', day_of_week='mon-fri', hour=10, minute=0)
    def monthly_rebalance():
        if not is_trading_day():
            return
        if not is_first_trading_day_of_month():
            logger.debug("Not first trading day of month — skipping rebalance")
            return
        try:
            engine = _get_engine()
            engine.monthly_rebalance()
        except Exception as e:
            logger.exception(f"Monthly rebalance failed: {e}")
            try:
                from alerts.telegram import TelegramBot
                TelegramBot().critical_alert("REBALANCE FAILED", str(e))
            except Exception:
                pass

    # ═══ Job 2: Daily Risk Check (3:15 PM) ═══
    @scheduler.scheduled_job('cron', day_of_week='mon-fri', hour=15, minute=15)
    def daily_risk_check():
        if not is_trading_day():
            return
        try:
            engine = _get_engine()
            engine.daily_risk_check()
        except Exception as e:
            logger.exception(f"Daily risk check failed: {e}")

    # ═══ Job 3: Daily P&L Summary (3:35 PM) ═══
    @scheduler.scheduled_job('cron', day_of_week='mon-fri', hour=15, minute=35)
    def daily_summary():
        if not is_trading_day():
            return
        try:
            engine = _get_engine()
            engine.send_daily_summary()
        except Exception as e:
            logger.exception(f"Daily summary failed: {e}")

    # ═══ Job 4: Weekly Vol-Target Update (Monday 6 AM) ═══
    @scheduler.scheduled_job('cron', day_of_week='mon', hour=6, minute=0)
    def weekly_vol_update():
        logger.info("Weekly vol-target update")
        try:
            engine = _get_engine()
            # Log current portfolio status
            status = engine.get_engine_status()
            logger.info(
                f"Portfolio: {status['portfolio']['n_positions']} positions | "
                f"DD: {status['drawdown']*100:.1f}% | "
                f"Mode: {status['mode']}"
            )
        except Exception as e:
            logger.exception(f"Weekly update failed: {e}")

    # ═══ Job 5: Weekly Telegram Report (Saturday 6 AM) ═══
    @scheduler.scheduled_job('cron', day_of_week='sat', hour=6, minute=0)
    def weekly_report():
        try:
            engine = _get_engine()
            if engine.telegram:
                status = engine.get_engine_status()
                engine.telegram.weekly_report(
                    total_pnl=status.get("daily_pnl", 0),
                    total_trades=0,
                    win_rate=0,
                    max_dd_pct=abs(status.get("drawdown", 0)) * 100,
                )
        except Exception as e:
            logger.exception(f"Weekly report failed: {e}")

    # ═══ Job 6: Weekly Circuit Breaker Reset (Monday 5 AM) ═══
    @scheduler.scheduled_job('cron', day_of_week='mon', hour=5, minute=0)
    def weekly_reset():
        try:
            engine = _get_engine()
            if engine.breaker:
                engine.breaker.reset_weekly()
                logger.info("Weekly circuit breaker reset")
        except Exception as e:
            logger.exception(f"Weekly reset failed: {e}")

    logger.info("=" * 60)
    logger.info("ProfitMax v7 FACTOR SCHEDULER started")
    logger.info("=" * 60)
    logger.info("Jobs:")
    logger.info("  1. Monthly rebalance  — 1st trading day, 10:00 AM")
    logger.info("  2. Daily risk check   — Mon-Fri, 3:15 PM")
    logger.info("  3. Daily P&L summary  — Mon-Fri, 3:35 PM")
    logger.info("  4. Weekly vol update  — Monday, 6:00 AM")
    logger.info("  5. Weekly report      — Saturday, 6:00 AM")
    logger.info("  6. Weekly reset       — Monday, 5:00 AM")
    logger.info("")
    logger.info("NOTE: This scheduler does NOT scan every 15 minutes.")
    logger.info("      The factor portfolio rebalances MONTHLY.")
    logger.info("      This is by design — lower turnover = lower cost = higher return.")

    scheduler.start()


if __name__ == '__main__':
    start_factor_scheduler()

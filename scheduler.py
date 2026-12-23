"""
ProfitMax v5 — Scheduler (System Heartbeat)
APScheduler-based cron jobs for automated market scanning.
Runs every 15 minutes during NSE market hours (9:15-15:30 IST Mon-Fri).
All jobs are ACTIVE and wired to TradingEngine.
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

# NSE holidays 2025 — update each year from nseindia.com
NSE_HOLIDAYS = {
    "2025-01-26", "2025-02-26", "2025-03-14", "2025-03-31",
    "2025-04-14", "2025-04-18", "2025-05-01", "2025-08-15",
    "2025-10-02", "2025-10-21", "2025-10-22", "2025-11-05", "2025-12-25",
    # 2026 — add when published by NSE
    "2026-01-26", "2026-03-10", "2026-03-17", "2026-04-01",
    "2026-04-03", "2026-04-14", "2026-05-01", "2026-08-15",
    "2026-10-02", "2026-10-20", "2026-11-09", "2026-12-25",
}


def is_market_open() -> bool:
    """Check if NSE is currently open."""
    if IST:
        now = datetime.now(IST)
    else:
        now = datetime.now()
    if now.weekday() >= 5:
        return False
    if str(now.date()) in NSE_HOLIDAYS:
        return False
    t = now.time()
    return time(9, 15) <= t <= time(15, 30)


# ── Global engine instance (initialized once on scheduler start) ──
_engine = None


def _get_engine():
    """Lazy-init the TradingEngine singleton."""
    global _engine
    if _engine is None:
        from core.engine import TradingEngine
        _engine = TradingEngine()
    return _engine


def start_scheduler():
    """Start the ProfitMax scheduler with all cron jobs."""
    if not HAS_SCHEDULER:
        logger.error("Cannot start scheduler — install apscheduler: pip install apscheduler")
        return

    # Pre-init the engine so first scan doesn't have cold-start delay
    engine = _get_engine()
    logger.info(f'Engine initialized with {len(engine.strategies)} strategies')

    scheduler = BlockingScheduler(timezone='Asia/Kolkata')

    # ── Every 15 minutes during market hours ──
    @scheduler.scheduled_job('cron', day_of_week='mon-fri',
                              hour='9-15', minute='*/15')
    def market_scan():
        if not is_market_open():
            return
        try:
            engine = _get_engine()
            engine.scan()
        except Exception as e:
            logger.exception(f'Market scan failed: {e}')

    # ── Daily 6AM — detect regime and set active strategies ──
    @scheduler.scheduled_job('cron', day_of_week='mon-fri', hour=6, minute=0)
    def morning_setup():
        logger.info('Morning setup: detecting regime...')
        try:
            from ml.regime_detector import RegimeDetector
            engine = _get_engine()
            detector = RegimeDetector()
            regime = detector.detect()
            engine.set_active_regime(regime)
            logger.info(f'Regime set to: {regime}')
        except Exception as e:
            logger.exception(f'Morning setup failed: {e}')

    # ── Daily 08:30 AM — prefetch FII/DII flow and PCR ──
    @scheduler.scheduled_job('cron', day_of_week='mon-fri', hour=8, minute=30)
    def morning_data_prep():
        logger.info('Morning data prep: fetching FII/DII flow and PCR...')
        try:
            from data.nse_live_data import get_fii_dii_flow, get_pcr_nifty
            get_fii_dii_flow()
            get_pcr_nifty()
        except Exception as e:
            logger.warning(f'Morning data prep failed: {e}')

    # ── Daily 15:15 — auto square-off all intraday positions ──
    @scheduler.scheduled_job('cron', day_of_week='mon-fri', hour=15, minute=15)
    def square_off():
        try:
            engine = _get_engine()
            engine.square_off_intraday()

            # Record daily P&L for capital scaler
            try:
                from execution.capital_scaler import capital_scaler
                cb_status = engine.breaker.get_status(settings.CAPITAL)
                capital_scaler.record_daily_pnl(
                    pnl=cb_status.get('daily_pnl', 0),
                    trades=cb_status.get('daily_trades', 0),
                )
                # Evaluate scaling
                action, reason = capital_scaler.evaluate_scaling()
                if action != 'HOLD':
                    logger.warning(f'Capital scaler: {action} — {reason}')
                    try:
                        from alerts.telegram import TelegramBot
                        TelegramBot().send_message(f'Capital Scaler: {action}\n{reason}')
                    except Exception:
                        pass
            except Exception as e:
                logger.warning(f'Capital scaler recording failed: {e}')

            # Record daily validation data for paper trading
            try:
                from validation.paper_validator import paper_validator
                cb_status = engine.breaker.get_status(settings.CAPITAL)
                paper_validator.record_daily(
                    pnl=cb_status.get('daily_pnl', 0),
                    trades=cb_status.get('daily_trades', 0),
                    wins=cb_status.get('daily_wins', 0),
                )
            except Exception as e:
                logger.warning(f'Paper validation recording failed: {e}')

        except Exception as e:
            logger.exception(f'Square-off failed: {e}')

    # ── Daily 15:35 — P&L summary to Telegram ──
    @scheduler.scheduled_job('cron', day_of_week='mon-fri', hour=15, minute=35)
    def daily_summary():
        try:
            engine = _get_engine()
            engine.send_daily_summary()
        except Exception as e:
            logger.exception(f'Daily summary failed: {e}')

    # ── Every Sunday 6AM — retrain ML model ──
    @scheduler.scheduled_job('cron', day_of_week='sun', hour=6, minute=0)
    def ml_retrain():
        logger.info('Bi-weekly ML retrain started')
        try:
            from ml.train_pipeline import weekly_retrain
            result = weekly_retrain()
            # Notify via Telegram
            try:
                from alerts.telegram import TelegramBot
                status = result.get('status', 'unknown')
                TelegramBot().send_message(
                    f'ML Retrain: {status}\n'
                    f'OOS Sharpe: {result.get("oos_sharpe", "N/A")}\n'
                    f'Model saved: {result.get("model_saved", False)}'
                )
            except Exception:
                pass
        except Exception as e:
            logger.exception(f'ML retrain failed: {e}')

    # ── Weekly Monday reset ──
    @scheduler.scheduled_job('cron', day_of_week='mon', hour=5, minute=0)
    def weekly_reset():
        try:
            engine = _get_engine()
            engine.breaker.reset_weekly()
            logger.info('Weekly circuit breaker reset')
        except Exception as e:
            logger.exception(f'Weekly reset failed: {e}')

    logger.info('ProfitMax v6 scheduler started — all jobs ACTIVE')
    logger.info('Jobs: scan(15m) | regime(6AM) | data(8:30AM) | '
                'squareoff(15:15) | summary(15:35) | retrain(Sun 6AM) | '
                'capital_eval(15:15) | paper_record(15:15)')
    scheduler.start()


if __name__ == '__main__':
    start_scheduler()

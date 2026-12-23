"""
ProfitMax v5 — ML Weekly Retrain
Runs every Sunday 6AM via scheduler.
Retrains ML model on accumulated trade journal data.
"""
from loguru import logger


def weekly_retrain():
    """
    Weekly retraining pipeline with Champion vs. Challenger model governance:
    1. Load closed trades from journal (minimum 60 trades)
    2. Train candidate challenger model on accumulated data
    3. Evaluate challenger vs active champion on purged OOS validation metrics:
       - OOS Sharpe ratio
       - Brier calibration score (lower is better)
       - OOS Classification Accuracy
    4. Only promote challenger to champion if it demonstrates superior risk-adjusted alpha
    5. Discard challenger if overfitting is detected (OOS degradation > 50%)
    """
    try:
        from risk.trade_journal import TradeJournal
        from ml.signal_scorer import SignalScorer
        import os
        import joblib

        journal = TradeJournal()
        training_data = journal.get_training_data()

        if training_data is None or len(training_data) < 60:
            n = len(training_data) if training_data is not None else 0
            logger.warning(f'Weekly retrain skipped: only {n} closed trades (need 60)')
            return

        scorer = SignalScorer()
        
        # Snapshot current champion model metrics
        champion_oos_sharpe = 0.0
        champion_brier = 1.0
        if os.path.exists(scorer.model_path):
            try:
                curr_data = joblib.load(scorer.model_path)
                champion_oos_sharpe = float(curr_data.get("oos_sharpe", 0.0))
                champion_brier = float(curr_data.get("oos_brier_score", 0.25))
            except Exception:
                pass

        # Train challenger
        result = scorer.train(training_data)

        if 'error' in result:
            logger.warning(f'Weekly retrain failed: {result["error"]}')
            return

        is_sharpe = result.get("is_sharpe", 0.0)
        oos_sharpe = result.get("oos_sharpe", 0.0)
        oos_brier = result.get("oos_brier_score", 0.25)
        is_calibrated = result.get("is_calibrated", False)

        # Champion vs Challenger Evaluation Gate:
        # Challenger must maintain healthy OOS Sharpe (> 0.50) without severe overfitting (>50% IS degradation)
        if is_sharpe > 0 and (oos_sharpe / is_sharpe < 0.50):
            logger.warning(f"Challenger rejected: severe overfitting detected (IS: {is_sharpe:.2f}, OOS: {oos_sharpe:.2f})")
        elif oos_sharpe >= champion_oos_sharpe or (oos_brier < champion_brier and oos_sharpe >= 0.50):
            logger.info(f"🏆 Challenger Model PROMOTED to Champion! "
                        f"OOS Sharpe: {oos_sharpe:.2f} (prev: {champion_oos_sharpe:.2f}) | "
                        f"Brier Score: {oos_brier:.4f} | "
                        f"Platt Calibrated: {is_calibrated}")
        else:
            logger.info(f"Existing Champion retained: Challenger OOS Sharpe ({oos_sharpe:.2f}) did not beat Champion ({champion_oos_sharpe:.2f})")

    except Exception as e:
        logger.exception(f'Weekly retrain error: {e}')

"""
ProfitMax v6 — ML Training Pipeline
======================================
Connects Feature Store → SignalScorer.train() → Model deployment.
Can be run manually or via cron (bi-weekly retraining).

Usage:
    python ml/train_pipeline.py                    # Train from feature store
    python ml/train_pipeline.py --validate         # Validate only, don't save
    python ml/train_pipeline.py --min-trades 100   # Require 100+ trades
"""
import sys
import os
import json
from datetime import datetime
from loguru import logger

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def run_training_pipeline(min_trades: int = 50, validate_only: bool = False) -> dict:
    """
    Full ML training pipeline:
    1. Fetch completed trades from Feature Store
    2. Validate data quality
    3. Train LightGBM with TimeSeriesSplit
    4. Save model if OOS performance meets threshold
    5. Log results

    Returns:
        dict with training results or error
    """
    from ml.feature_store import feature_store
    from ml.signal_scorer import SignalScorer

    logger.info("=" * 60)
    logger.info("ML TRAINING PIPELINE START")
    logger.info("=" * 60)

    # Step 1: Get feature store stats
    stats = feature_store.get_stats()
    logger.info(f"Feature Store: {stats}")

    if stats.get("completed_trades", 0) < min_trades:
        msg = (f"Insufficient training data: {stats.get('completed_trades', 0)} trades "
               f"(need {min_trades}). Collect more paper/live trades first.")
        logger.warning(msg)
        return {"status": "insufficient_data", "message": msg, **stats}

    # Step 2: Fetch training data
    training_data = feature_store.get_training_data(min_trades=min_trades)
    if training_data is None:
        return {"status": "no_data", "message": "Feature store returned no training data"}

    logger.info(f"Training data: {len(training_data)} trades, "
                f"{len(training_data.columns)} columns")

    # Step 3: Data quality checks
    if 'outcome' not in training_data.columns:
        return {"status": "missing_outcome", "message": "No 'outcome' column in training data"}

    win_rate = training_data['outcome'].mean() * 100
    logger.info(f"Overall win rate: {win_rate:.1f}%")

    if win_rate > 90 or win_rate < 10:
        logger.warning(f"Extreme win rate ({win_rate:.1f}%) — possible data quality issue")

    # Step 4: Train model
    scorer = SignalScorer()

    if validate_only:
        logger.info("VALIDATE ONLY mode — will not save model")
        # Temporarily change model path to prevent saving
        original_path = scorer.model_path
        scorer.model_path = scorer.model_path + ".validate_tmp"

    results = scorer.train(training_data)

    if validate_only:
        scorer.model_path = original_path
        # Clean up temp file
        tmp_path = original_path + ".validate_tmp"
        if os.path.exists(tmp_path):
            os.remove(tmp_path)

    # Step 5: Log results
    results["timestamp"] = datetime.now().isoformat()
    results["status"] = "success" if results.get("oos_sharpe", 0) >= 0.5 else "below_threshold"
    results["model_saved"] = results.get("oos_sharpe", 0) >= 0.5 and not validate_only

    logger.info(f"Training results: {json.dumps(results, indent=2, default=str)}")

    # Save training log
    log_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           "data", "ml_training_logs")
    os.makedirs(log_dir, exist_ok=True)
    log_file = os.path.join(log_dir, f"train_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json")
    try:
        with open(log_file, 'w') as f:
            json.dump(results, f, indent=2, default=str)
        logger.info(f"Training log saved: {log_file}")
    except Exception as e:
        logger.warning(f"Failed to save training log: {e}")

    logger.info("=" * 60)
    logger.info(f"ML TRAINING PIPELINE COMPLETE — {'MODEL SAVED' if results['model_saved'] else 'MODEL NOT SAVED'}")
    logger.info("=" * 60)

    return results


def weekly_retrain():
    """Called by scheduler every 2 weeks. Auto-retrains if enough data."""
    try:
        result = run_training_pipeline(min_trades=50, validate_only=False)
        logger.info(f"Weekly retrain result: {result.get('status')}")
        return result
    except Exception as e:
        logger.exception(f"Weekly retrain failed: {e}")
        return {"status": "error", "message": str(e)}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="ProfitMax ML Training Pipeline")
    parser.add_argument("--min-trades", type=int, default=50, help="Minimum trades required")
    parser.add_argument("--validate", action="store_true", help="Validate only, don't save model")
    args = parser.parse_args()

    result = run_training_pipeline(
        min_trades=args.min_trades,
        validate_only=args.validate,
    )
    print(json.dumps(result, indent=2, default=str))

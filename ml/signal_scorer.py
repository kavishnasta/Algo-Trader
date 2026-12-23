"""
ProfitMax v5 — Signal Scorer
Scores signals using trained LightGBM model or strategy base rates.
Now includes a real .train() method and SHAP explanations.
"""
import os
import joblib
import numpy as np
import pandas as pd
from typing import Tuple, Dict, Any, Optional
from loguru import logger
from strategies.base import Signal


class SignalScorer:
    def __init__(self):
        self.model_dir = os.path.dirname(__file__)
        self.model_path = os.path.join(self.model_dir, "model.pkl")
        self.model = None
        self.is_trained = False
        self.feature_names = []
        self._load_model()
        self.STRATEGY_BASE_RATES = {
            "FACTOR01_Momentum":     0.68,  # Top performer (+₹5.21L PnL)
            "RSI Divergence Bull":   0.65,  # Highest accuracy (61.2% Win Rate, 2.86 PF)
            "MonthlyMomentum":       0.64,  # High-performing momentum (+₹2.15L PnL)
            "SupertrendPullback":    0.62,  # Supertrend pullback (+₹1.82L PnL)
            "Intraday Short Straddle": 0.65,# Options theta decay engine
            "Pinbar Volume":         0.58,  # Pinbar support bounce
            "Inside Bar Breakout":   0.56,  # Inside bar breakout
            "CORE05_Momentum_Continuation": 0.58,
            "EMA Pullback Long":     0.58,
            "BBSqueezeV2":           0.60,
            "Connors RSI2 Long":     0.70,
            "Pairs Cointegration Long": 0.62,
            # Demoted / Heavy-loss strategies (gated out)
            "CORE01_Trend_Pullback": 0.35,  # Demoted toxic strategy
            "Supertrend + ADX":      0.35,  # Demoted toxic strategy
            "Turtle Breakout Long":  0.30,  # Lost -₹2.41L
            "Volume Breakout":       0.30,  # Lost -₹1.91L
            "Support Bounce":        0.30,  # Lost -₹1.87L
            "Gap And Go Long":       0.35,  # Lost -₹95.5k
            "unknown":               0.45,
        }

    def _load_model(self):
        """Load trained model from disk if exists."""
        if os.path.exists(self.model_path):
            try:
                data = joblib.load(self.model_path)
                self.model = data.get("model")
                self.feature_names = data.get("feature_names", [])
                self.is_trained = True
                logger.info(f"Loaded trained ML model ({len(self.feature_names)} features)")
            except Exception as e:
                logger.error(f"Failed to load model: {e}")

    def get_gate(self, regime: Dict[str, Any]) -> float:
        """Regime-adjusted gate thresholds. Lower when no trained model (fallback to base rates)."""
        nifty_trend = regime.get("nifty_trend", "sideways")
        vix_regime = regime.get("vix_regime", "normal")

        # When no ML model is trained, base rates average 0.55-0.62
        # so the gate must be lower to let legitimate signals through
        no_model_discount = 0.07 if not self.is_trained else 0.0

        if nifty_trend == "bull" and vix_regime in ["low", "normal"]:
            return 0.58 - no_model_discount  # 0.51 without model
        elif nifty_trend == "sideways":
            return 0.62 - no_model_discount  # 0.55 without model
        elif vix_regime == "high":
            return 0.68 - no_model_discount  # 0.61 without model
        elif nifty_trend == "bear":
            return 0.65 - no_model_discount  # 0.58 without model
        return 0.62 - no_model_discount

    @property
    def is_model_loaded(self) -> bool:
        """Whether a trained ML model is loaded."""
        return self.is_trained and self.model is not None

    def evaluate_expectancy(
        self,
        p_win: float,
        target_pct: float,
        sl_pct: float,
        fee_bps: float = 10.0,
        slippage_bps: float = 5.0,
    ) -> Dict[str, Any]:
        """
        Calculates post-friction expected value of the trade.
        E[R] = P(win) * (Reward - Friction) - (1 - P(win)) * (Risk + Friction)
        
        Args:
            p_win: Calibrated probability of profit [0.0, 1.0]
            target_pct: Target gain percentage (e.g. 0.04 for 4%)
            sl_pct: Stop loss risk percentage (e.g. 0.02 for 2%)
            fee_bps: Brokerage + STT + exchange turnover in bps (default 10 bps = 0.10%)
            slippage_bps: Estimated execution slippage in bps (default 5 bps = 0.05%)
            
        Returns:
            Dict containing expected return, R-multiple expectancy, and trade viability.
        """
        friction_pct = (fee_bps + slippage_bps) / 10000.0
        net_reward = max(0.0001, target_pct - friction_pct)
        net_risk = sl_pct + friction_pct
        
        expected_pnl_pct = (p_win * net_reward) - ((1.0 - p_win) * net_risk)
        r_multiple_expectancy = expected_pnl_pct / max(0.0001, net_risk)
        
        # Half-Kelly Criterion for optimal sizing
        b = net_reward / max(0.0001, net_risk)
        q = 1.0 - p_win
        raw_kelly = (p_win * b - q) / b if b > 0 else 0.0
        half_kelly = max(0.0, raw_kelly * 0.5)
        
        return {
            "expected_pnl_pct": expected_pnl_pct,
            "r_multiple_expectancy": r_multiple_expectancy,
            "is_positive_expectancy": expected_pnl_pct > 0.0,
            "half_kelly": half_kelly,
            "net_reward_pct": net_reward,
            "net_risk_pct": net_risk,
        }

    def position_multiplier(self, score: float, expectancy: Optional[float] = None) -> float:
        """
        Returns conservative position size multiplier based on calibrated score and expectancy.
        Caps at 1.25x (conservative institutional guardrail, avoiding aggressive Kelly over-allocation).
        """
        if score < 0.55:
            return 0.0
        if expectancy is not None and expectancy <= 0:
            return 0.0
            
        # Smooth conservative sizing curve
        if score >= 0.75:
            return 1.25
        if score >= 0.68:
            return 1.15
        if score >= 0.60:
            return 1.00
        return 0.75

    def score_with_explanation(self, signal: Signal, features: dict,
                                regime: dict) -> Tuple[float, str]:
        """
        Score a signal and return (score, explanation).
        Uses ML model if trained, otherwise falls back to strategy base rate.
        """
        # Start with strategy base rate
        base_rate = self.STRATEGY_BASE_RATES.get(
            signal.strategy_name, self.STRATEGY_BASE_RATES["unknown"]
        )
        score = base_rate
        explanation = f"Base rate for {signal.strategy_name}: {base_rate:.2f}"

        # Adjust based on signal confidence
        conf_adj = (signal.confidence - 0.5) * 0.1  # ±0.05 adjustment
        score += conf_adj

        # Adjust based on risk:reward
        rr = signal.risk_reward
        if rr >= 2.5:
            score += 0.03
        elif rr >= 2.0:
            score += 0.02
        elif rr < 1.5:
            score -= 0.05

        # If ML model is trained, use it
        if self.is_trained and self.model is not None and features:
            try:
                # Build feature vector
                feature_vec = {fn: features.get(fn, 0.0) for fn in self.feature_names}
                df_features = pd.DataFrame([feature_vec])

                # Get probability of positive outcome
                ml_score = float(self.model.predict_proba(df_features)[0][1])

                # Blend: 70% ML + 30% base rate (ML not fully trusted initially)
                score = 0.70 * ml_score + 0.30 * base_rate

                # SHAP explanation
                explanation = self._get_shap_explanation(df_features, ml_score)

            except Exception as e:
                logger.warning(f"ML scoring failed, using base rate: {e}")

        # Clamp to [0, 1]
        score = max(0.0, min(1.0, score))
        return score, explanation

    def _get_shap_explanation(self, features_df: pd.DataFrame, ml_score: float) -> str:
        """Generate SHAP-based explanation for the score."""
        try:
            import shap
            explainer = shap.TreeExplainer(self.model)
            shap_values = explainer.shap_values(features_df)

            if isinstance(shap_values, list):
                sv = shap_values[1][0]  # Positive class
            else:
                sv = shap_values[0]

            # Top 3 features by absolute SHAP value
            feature_importance = sorted(
                zip(self.feature_names, sv),
                key=lambda x: abs(x[1]),
                reverse=True
            )[:3]

            parts = [f"ML score: {ml_score:.2f}"]
            for name, val in feature_importance:
                direction = "↑" if val > 0 else "↓"
                parts.append(f"{name}({direction}{abs(val):.3f})")

            return " | ".join(parts)
        except ImportError:
            return f"ML score: {ml_score:.2f} (SHAP not installed)"
        except Exception as e:
            return f"ML score: {ml_score:.2f} (explanation error: {e})"

    def train(self, training_data: pd.DataFrame) -> dict:
        """
        Train a LightGBM model on closed trade data.

        Args:
            training_data: DataFrame with feature columns + 'outcome' (1=win, 0=loss)

        Returns:
            dict with training metrics
        """
        try:
            from sklearn.model_selection import TimeSeriesSplit
            from sklearn.metrics import accuracy_score, classification_report
            import lightgbm as lgb
        except ImportError:
            try:
                from sklearn.model_selection import TimeSeriesSplit
                from sklearn.metrics import accuracy_score
                from xgboost import XGBClassifier as LGBClassifier
                logger.info("LightGBM not available, using XGBoost")
            except ImportError:
                return {"error": "Neither lightgbm nor xgboost installed"}

        if training_data is None or len(training_data) < 60:
            return {"error": f"Not enough data: {len(training_data) if training_data is not None else 0} trades (need 60)"}

        # Determine feature columns (exclude metadata and target)
        exclude_cols = {'id', 'timestamp', 'symbol', 'action', 'strategy', 'entry',
                        'stop_loss', 'target', 'fill_price', 'qty', 'charges',
                        'status', 'exit_price', 'exit_time', 'exit_reason',
                        'pnl', 'outcome', 'regime', 'ml_score', 'confidence'}

        # Create outcome column if not present
        if 'outcome' not in training_data.columns:
            if 'pnl' in training_data.columns:
                training_data['outcome'] = (training_data['pnl'] > 0).astype(int)
            else:
                return {"error": "No 'pnl' or 'outcome' column in training data"}

        feature_cols = [c for c in training_data.columns
                        if c not in exclude_cols and training_data[c].dtype in ['float64', 'int64', 'float32', 'int32']]

        if len(feature_cols) < 3:
            return {"error": f"Only {len(feature_cols)} numeric features found"}

        X = training_data[feature_cols].fillna(0)
        y = training_data['outcome']

        # TimeSeriesSplit — never use random split for time series
        tscv = TimeSeriesSplit(n_splits=5)

        from sklearn.metrics import accuracy_score, brier_score_loss
        from sklearn.calibration import CalibratedClassifierCV

        # Track IS and OOS performance + calibration
        is_scores = []
        oos_scores = []
        oos_brier_scores = []

        for train_idx, test_idx in tscv.split(X):
            X_train, X_test = X.iloc[train_idx], X.iloc[test_idx]
            y_train, y_test = y.iloc[train_idx], y.iloc[test_idx]

            try:
                model = lgb.LGBMClassifier(
                    n_estimators=200,
                    max_depth=5,
                    learning_rate=0.05,
                    min_child_samples=10,
                    subsample=0.8,
                    colsample_bytree=0.8,
                    random_state=42,
                    verbose=-1,
                )
            except:
                model = LGBClassifier(
                    n_estimators=200,
                    max_depth=5,
                    learning_rate=0.05,
                    random_state=42,
                )

            model.fit(X_train, y_train)

            is_pred = model.predict(X_train)
            oos_pred = model.predict(X_test)
            oos_prob = model.predict_proba(X_test)[:, 1]

            is_scores.append(accuracy_score(y_train, is_pred))
            oos_scores.append(accuracy_score(y_test, oos_pred))
            oos_brier_scores.append(brier_score_loss(y_test, oos_prob))

        is_accuracy = float(np.mean(is_scores) * 100)
        oos_accuracy = float(np.mean(oos_scores) * 100)
        oos_brier = float(np.mean(oos_brier_scores))

        # Calculate Sharpe-like metric from OOS predictions
        is_sharpe = float((is_accuracy - 50) / max(np.std(is_scores) * 100, 1))
        oos_sharpe = float((oos_accuracy - 50) / max(np.std(oos_scores) * 100, 1))

        # Train base model on all data
        try:
            base_model = lgb.LGBMClassifier(
                n_estimators=200, max_depth=5, learning_rate=0.05,
                min_child_samples=10, subsample=0.8, colsample_bytree=0.8,
                random_state=42, verbose=-1,
            )
        except:
            base_model = LGBClassifier(
                n_estimators=200, max_depth=5, learning_rate=0.05,
                random_state=42,
            )

        base_model.fit(X, y)

        # Calibrate probabilities with Platt Scaling (sigmoid)
        try:
            calibrated_model = CalibratedClassifierCV(estimator=base_model, method='sigmoid', cv='prefit')
            calibrated_model.fit(X, y)
            final_model = calibrated_model
            is_calibrated = True
        except Exception as e:
            logger.warning(f"Probability calibration fallback to base model: {e}")
            final_model = base_model
            is_calibrated = False

        # Save model + metadata
        model_data = {
            "model": final_model,
            "base_model": base_model,
            "feature_names": feature_cols,
            "is_accuracy": is_accuracy,
            "oos_accuracy": oos_accuracy,
            "oos_brier_score": oos_brier,
            "is_calibrated": is_calibrated,
            "is_sharpe": is_sharpe,
            "oos_sharpe": oos_sharpe,
            "n_trades": len(training_data),
            "train_date": pd.Timestamp.now().isoformat(),
        }

        # Only save if OOS performance is reasonable
        if oos_sharpe >= 0.5:
            joblib.dump(model_data, self.model_path)
            self.model = final_model
            self.feature_names = feature_cols
            self.is_trained = True
            logger.info(f"Model saved: IS={is_accuracy:.1f}% OOS={oos_accuracy:.1f}% "
                        f"Brier={oos_brier:.4f} Calibrated={is_calibrated} "
                        f"IS_Sharpe={is_sharpe:.2f} OOS_Sharpe={oos_sharpe:.2f}")
        else:
            logger.warning(f"Model NOT saved (OOS Sharpe {oos_sharpe:.2f} < 0.5)")

        return {
            "cv_accuracy": oos_accuracy,
            "oos_brier_score": oos_brier,
            "is_calibrated": is_calibrated,
            "is_sharpe": is_sharpe,
            "oos_sharpe": oos_sharpe,
            "n_features": len(feature_cols),
            "n_trades": len(training_data),
            "feature_importance": dict(zip(feature_cols,
                                           base_model.feature_importances_.tolist()
                                           if hasattr(base_model, 'feature_importances_') else [])),
        }


if __name__ == "__main__":
    scorer = SignalScorer()
    regime = {"nifty_trend": "bull", "vix_regime": "normal"}
    gate = scorer.get_gate(regime)
    score = scorer.STRATEGY_BASE_RATES.get("BBSqueezeV2")
    mult = scorer.position_multiplier(score)
    print(f"Gate: {gate}, Score: {score}, Multiplier: {mult}")
    print(f"Model trained: {scorer.is_trained}")

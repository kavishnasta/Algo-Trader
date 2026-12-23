"""
ProfitMax v5 — Settings Manager
Read/write settings with validation and live updates.
Persists to both .env and settings.json for dashboard state.
"""
import os
import json
from datetime import datetime
from loguru import logger


SETTINGS_JSON_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "config", "settings_state.json"
)

# Safety bounds for all editable settings
BOUNDS = {
    "CAPITAL":              {"min": 10000, "max": 10000000, "type": float},
    "RISK_PER_TRADE":       {"min": 0.005, "max": 0.03, "type": float},
    "RISK_PER_TRADE_PCT":   {"min": 0.005, "max": 0.03, "type": float},
    "MAX_POSITIONS":        {"min": 1, "max": 15, "type": int},
    "MAX_OPEN_POSITIONS":   {"min": 1, "max": 15, "type": int},
    "DAILY_LOSS_LIMIT":     {"min": 0.01, "max": 0.05, "type": float},
    "DAILY_LOSS_LIMIT_PCT": {"min": 0.01, "max": 0.05, "type": float},
    "WEEKLY_LOSS_LIMIT":    {"min": 0.02, "max": 0.10, "type": float},
    "MAX_POSITION_SIZE":    {"min": 0.05, "max": 0.25, "type": float},
    "MAX_SECTOR_EXPOSURE":  {"min": 0.15, "max": 0.50, "type": float},
    "MIN_RR":               {"min": 1.0, "max": 3.0, "type": float},
    "ML_GATE_THRESHOLD":    {"min": 0.45, "max": 0.80, "type": float},
    "MIN_TRADES_FOR_TRAIN": {"min": 30, "max": 500, "type": int},
    "BROKER_MODE":          {"allowed": ["paper", "aliceblue", "openalgo", "kite", "live"], "type": str},
    "SCAN_INTERVAL":        {"min": 5, "max": 60, "type": int},
    "SLIPPAGE_BPS":         {"min": 1, "max": 20, "type": int},
}


class SettingsManager:
    def __init__(self):
        self._history = []
        self._overrides = self._load_state()

    def _load_state(self) -> dict:
        """Load persisted settings state."""
        if os.path.exists(SETTINGS_JSON_PATH):
            try:
                with open(SETTINGS_JSON_PATH, 'r') as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def _save_state(self):
        """Persist settings to JSON."""
        try:
            os.makedirs(os.path.dirname(SETTINGS_JSON_PATH), exist_ok=True)
            with open(SETTINGS_JSON_PATH, 'w') as f:
                json.dump(self._overrides, f, indent=2)
        except Exception as e:
            logger.error(f"Failed to save settings: {e}")

    def get_all(self) -> dict:
        """Get all current settings (base + overrides)."""
        try:
            from config.settings import settings
            base = {
                "CAPITAL": settings.CAPITAL,
                "RISK_PER_TRADE": getattr(settings, 'RISK_PCT', 0.01),
                "RISK_PER_TRADE_PCT": getattr(settings, 'RISK_PCT', 0.01),
                "MAX_POSITIONS": settings.MAX_POSITIONS,
                "MAX_OPEN_POSITIONS": settings.MAX_POSITIONS,
                "MAX_SECTOR_EXPOSURE": getattr(settings, 'MAX_SECTOR_EXPOSURE', 0.30),
                "DAILY_LOSS_LIMIT": getattr(settings, 'DAILY_LOSS_LIMIT', 0.02),
                "DAILY_LOSS_LIMIT_PCT": getattr(settings, 'DAILY_LOSS_LIMIT', 0.02),
                "MAX_POSITION_SIZE": getattr(settings, 'MAX_POSITION_PCT', 0.15),
                "MIN_RR": getattr(settings, 'MIN_RR', 1.5),
                "BROKER_MODE": settings.BROKER_MODE,
                "WATCHLIST": settings.WATCHLIST,
                "OPENALGO_BASE_URL": getattr(settings, 'OPENALGO_BASE_URL', 'http://localhost:5000'),
                "OPENALGO_API_KEY": getattr(settings, 'OPENALGO_API_KEY', ''),
                "TELEGRAM_BOT_TOKEN": getattr(settings, 'TELEGRAM_TOKEN', ''),
                "TELEGRAM_CHAT_ID": getattr(settings, 'TELEGRAM_CHAT_ID', ''),
                "ALICE_USER_ID": getattr(settings, 'ALICE_USER_ID', ''),
                "ALICE_API_KEY": getattr(settings, 'ALICE_API_KEY', ''),
                "ALICE_TOTP_SECRET": getattr(settings, 'ALICE_TOTP_SECRET', ''),
                "ML_GATE_THRESHOLD": getattr(settings, 'ML_CONFIDENCE_THRESHOLD', 0.60),
                "SLIPPAGE_BPS": 5,
            }
        except Exception:
            base = {
                "CAPITAL": 1400000, "RISK_PER_TRADE": 0.01,
                "RISK_PER_TRADE_PCT": 0.01,
                "MAX_POSITIONS": 5, "MAX_OPEN_POSITIONS": 5,
                "BROKER_MODE": "paper",
                "DAILY_LOSS_LIMIT": 0.02, "DAILY_LOSS_LIMIT_PCT": 0.02,
                "MAX_SECTOR_EXPOSURE": 0.30, "MIN_RR": 1.5,
                "ML_GATE_THRESHOLD": 0.60, "SLIPPAGE_BPS": 5,
            }

        # Apply overrides
        base.update(self._overrides)
        return base

    def update(self, updates: dict) -> dict:
        """
        Update settings with validation.
        Returns {"success": True, "changes": [...]} or {"success": False, "error": "..."}
        """
        changes = []
        errors = []

        for key, value in updates.items():
            # Validate against bounds
            if key in BOUNDS:
                bounds = BOUNDS[key]
                expected_type = bounds.get("type", str)

                try:
                    value = expected_type(value)
                except (ValueError, TypeError):
                    errors.append(f"{key}: invalid type (expected {expected_type.__name__})")
                    continue

                if "min" in bounds and value < bounds["min"]:
                    errors.append(f"{key}: {value} below minimum {bounds['min']}")
                    continue
                if "max" in bounds and value > bounds["max"]:
                    errors.append(f"{key}: {value} above maximum {bounds['max']}")
                    continue
                if "allowed" in bounds and value not in bounds["allowed"]:
                    errors.append(f"{key}: {value} not in allowed values {bounds['allowed']}")
                    continue

            old_value = self._overrides.get(key, "default")
            self._overrides[key] = value
            changes.append({"key": key, "old": old_value, "new": value})

            # Log the change
            self._history.append({
                "key": key, "old": old_value, "new": value,
                "timestamp": datetime.now().isoformat(),
            })

        if errors:
            return {"success": False, "errors": errors}

        # Apply to live settings object
        try:
            from config.settings import settings
            for change in changes:
                if hasattr(settings, change["key"]):
                    setattr(settings, change["key"], change["new"])
        except Exception as e:
            logger.warning(f"Could not apply to live settings: {e}")

        # Persist
        self._save_state()

        logger.info(f"Settings updated: {[c['key'] for c in changes]}")
        return {"success": True, "changes": changes}

    def get_history(self, limit: int = 50) -> list:
        """Get recent settings change history."""
        return self._history[-limit:]

    def get_bounds(self) -> dict:
        """Get validation bounds for frontend forms."""
        return BOUNDS

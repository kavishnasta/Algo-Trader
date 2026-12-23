"""
ProfitMax v4 — RegimeMaster Unit Tests
Tests 5 scenarios: bull, bear, sideways, VIX crisis, FII selling
Each test: check tradeable, nifty_trend, pos_mult, allowed_strategy_types
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from unittest.mock import patch, MagicMock
import pandas as pd
import numpy as np
from data.regime_master import RegimeMaster


def make_nifty_df(trend="bull"):
    """Create synthetic Nifty data for testing."""
    dates = pd.date_range("2024-01-01", periods=250, freq="B")
    if trend == "bull":
        prices = np.linspace(18000, 24000, 250)  # strong uptrend
    elif trend == "bear":
        prices = np.linspace(24000, 17000, 250)  # strong downtrend
    else:
        prices = 20000 + np.sin(np.linspace(0, 10, 250)) * 500  # sideways
    df = pd.DataFrame({"Close": prices}, index=dates)
    return df


def test_scenario(name, nifty_trend, vix, breadth, fii_bias, expected):
    """Run one scenario and check results."""
    RegimeMaster.force_refresh()
    rm = RegimeMaster()

    with patch.object(rm, '_get_nifty_data') as mock_nifty, \
         patch.object(rm, '_get_vix', return_value=vix), \
         patch.object(rm, '_compute_breadth', return_value=breadth), \
         patch.object(rm, '_get_fii_bias', return_value=fii_bias), \
         patch.object(rm, '_is_holiday', return_value=False), \
         patch.object(rm, '_in_market_hours', return_value=True), \
         patch.object(rm, '_save_cache'):

        mock_nifty.return_value = make_nifty_df(nifty_trend)
        regime = rm.get_regime(force_refresh=True)

    passed = True
    errors = []

    # Check tradeable
    if regime["tradeable"] != expected["tradeable"]:
        errors.append(f"tradeable: got {regime['tradeable']}, expected {expected['tradeable']}")
        passed = False

    # Check nifty_trend
    if regime["nifty_trend"] != expected["nifty_trend"]:
        errors.append(f"nifty_trend: got {regime['nifty_trend']}, expected {expected['nifty_trend']}")
        passed = False

    # Check position_size_multiplier
    if abs(regime["position_size_multiplier"] - expected["pos_mult"]) > 0.01:
        errors.append(f"pos_mult: got {regime['position_size_multiplier']}, expected {expected['pos_mult']}")
        passed = False

    # Check allowed_strategy_types
    if set(regime["allowed_strategy_types"]) != set(expected["allowed"]):
        errors.append(f"allowed: got {regime['allowed_strategy_types']}, expected {expected['allowed']}")
        passed = False

    status = "[PASS]" if passed else "[FAIL]"
    print(f"  {status} Scenario: {name}")
    if not passed:
        for e in errors:
            print(f"    ERROR: {e}")
    else:
        print(f"    tradeable={regime['tradeable']} | trend={regime['nifty_trend']} | "
              f"vix={regime['vix_regime']} | pos_mult={regime['position_size_multiplier']}")
        print(f"    allowed={regime['allowed_strategy_types']}")

    return passed


def run_tests():
    print("\n--- Running RegimeMaster PASS GATE Tests (v4) ---\n")

    results = []

    # Scenario 1: Bull market, normal VIX, strong breadth, FII buying
    results.append(test_scenario(
        "Bull Market (ideal conditions)",
        nifty_trend="bull", vix=15.0, breadth=0.70, fii_bias="buying",
        expected={
            "tradeable": True,
            "nifty_trend": "bull",
            "pos_mult": 1.0,
            "allowed": ["momentum", "breakout", "trend_pullback", "options_income"],
        }
    ))

    # Scenario 2: Bear market, weak breadth, FII selling -> halted
    results.append(test_scenario(
        "Bear Market (halted)",
        nifty_trend="bear", vix=16.0, breadth=0.30, fii_bias="selling",
        expected={
            "tradeable": False,
            "nifty_trend": "bear",
            "pos_mult": 0.0,
            "allowed": [],
        }
    ))

    # Scenario 3: VIX crisis -> halted
    results.append(test_scenario(
        "VIX Crisis (halted)",
        nifty_trend="bull", vix=28.0, breadth=0.55, fii_bias="neutral",
        expected={
            "tradeable": False,
            "nifty_trend": "bull",
            "pos_mult": 0.0,
            "allowed": [],
        }
    ))

    # Scenario 4: Sideways market, neutral breadth, normal VIX
    results.append(test_scenario(
        "Sideways Market",
        nifty_trend="sideways", vix=16.0, breadth=0.50, fii_bias="neutral",
        expected={
            "tradeable": True,
            "nifty_trend": "sideways",
            "pos_mult": 0.6,
            "allowed": ["momentum", "breakout", "trend_pullback", "options_income"],
        }
    ))

    # Scenario 5: Bull + high VIX (only momentum allowed, halved pos)
    results.append(test_scenario(
        "Bull + High VIX (restricted)",
        nifty_trend="bull", vix=20.0, breadth=0.70, fii_bias="buying",
        expected={
            "tradeable": True,
            "nifty_trend": "bull",
            "pos_mult": 0.5,   # 1.0 * 0.5 (high VIX)
            "allowed": ["momentum"],
        }
    ))

    passed = sum(results)
    total = len(results)
    print(f"\n--- Results: {passed}/{total} passed ---")

    if passed == total:
        print("[PASS] All RegimeMaster scenarios passed!")
    else:
        print(f"[FAIL] {total - passed} scenario(s) failed!")


if __name__ == "__main__":
    run_tests()

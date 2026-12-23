import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 1. Strategy State
with open("config/strategy_state.json", "r") as f:
    d = json.load(f)

enabled = [k for k, v in d.items() if k != "_system" and v.get("enabled")]
disabled = [k for k, v in d.items() if k != "_system" and not v.get("enabled")]
sys_state = d.get("_system", {})

print("STRATEGY STATE AUDIT")
print(f"Total strategy entries: {len(d) - (1 if '_system' in d else 0)}")
print(f"Enabled strategies: {len(enabled)}")
print(f"Disabled strategies: {len(disabled)}")
print(f"System trading active: {sys_state.get('is_trading', False)}")
print(f"\nEnabled list: {enabled}")

# 2. Strategy Registry
from strategies.registry import get_all_strategies
all_strats = get_all_strategies()
print(f"\nSTRATEGY REGISTRY")
print(f"Total strategies in registry: {len(all_strats)}")

# Check which are active for 'ranging' regime
active_ranging = []
for s in all_strats:
    optimal = getattr(s, 'optimal_regimes', [])
    if 'ranging' in optimal:
        active_ranging.append(s.name)
print(f"Active in 'ranging' regime: {len(active_ranging)}")

# 3. ML Gate
from ml.signal_scorer import SignalScorer
scorer = SignalScorer()
regime_dict = {"nifty_trend": "sideways", "vix_regime": "normal", "position_size_multiplier": 0.70}
gate = scorer.get_gate(regime_dict)
print(f"\nML GATE")
print(f"Model loaded: {scorer.model is not None}")
print(f"Gate threshold for 'ranging': {gate}")
print(f"Default gate: {scorer.default_gate}")

# 4. Check which strategies actually generate signals
print(f"\nSIGNAL GENERATION TEST (on SBIN)")
from data.pull_nse_data import download_nifty50_data
from data.quality_guard import clean_all
from data.indicator_frame import compute_all_indicators

test_data = download_nifty50_data(symbols=["SBIN"], period="6mo", interval="1d")
if test_data:
    cleaned = clean_all(test_data)
    indicator_frames = compute_all_indicators(cleaned)
    df = indicator_frames.get("SBIN")
    if df is not None and len(df) >= 50:
        signal_count = 0
        for s in all_strats:
            try:
                sig = s.generate_signal("SBIN", df)
                if sig:
                    is_valid = sig.is_valid(1.5)
                    signal_count += 1
                    print(f"  SIGNAL: {s.name} -> {sig.action} entry={sig.entry:.2f} SL={sig.stop_loss:.2f} target={sig.target:.2f} conf={sig.confidence:.2f} valid={is_valid}")
            except Exception as e:
                pass
        print(f"Total signals generated for SBIN: {signal_count}")
    else:
        print("  No data for SBIN")
else:
    print("  Failed to download SBIN data")

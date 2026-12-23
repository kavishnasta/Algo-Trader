"""Signal generation test across all 21 watchlist symbols."""
import sys, os, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config.settings import settings
from strategies.registry import get_all_strategies
from data.pull_nse_data import download_nifty50_data
from data.quality_guard import clean_all
from data.indicator_frame import compute_all_indicators
from ml.signal_scorer import SignalScorer

symbols = [s.replace('.NS', '') for s in settings.WATCHLIST]
print(f"Watchlist: {len(symbols)} symbols: {symbols}")

print("\nDownloading data...")
all_data = download_nifty50_data(symbols=symbols, period='6mo', interval='1d')
print(f"Downloaded: {len(all_data)} symbols")
if len(all_data) < len(symbols):
    missing = set(symbols) - set(all_data.keys())
    print(f"MISSING downloads: {missing}")

cleaned = clean_all(all_data)
print(f"Cleaned: {len(cleaned)} symbols")

indicator_frames = compute_all_indicators(cleaned)
print(f"Indicator frames: {len(indicator_frames)} symbols")

strategies = get_all_strategies()
scorer = SignalScorer()
regime_dict = {"nifty_trend": "sideways", "vix_regime": "normal", "position_size_multiplier": 0.70}
gate = scorer.get_gate(regime_dict)

print(f"\nML Gate threshold: {gate}")
print(f"Strategies count: {len(strategies)}")
print(f"MIN_RR: {settings.MIN_RR}")

total_signals = 0
valid_signals = 0
passing_ml = 0
symbol_signal_map = {}

for symbol, df in indicator_frames.items():
    if len(df) < 50:
        print(f"  {symbol}: SKIPPED (only {len(df)} rows)")
        continue
    
    sym_signals = []
    for strat in strategies:
        try:
            sig = strat.generate_signal(symbol, df)
            if sig:
                total_signals += 1
                is_valid = sig.is_valid(settings.MIN_RR)
                if is_valid:
                    valid_signals += 1
                    # Check ML gate
                    base_rate = scorer.STRATEGY_BASE_RATES.get(sig.strategy_name, 0.48)
                    score, _ = scorer.score_with_explanation(sig, {}, regime_dict)
                    passes_ml = score >= gate
                    if passes_ml:
                        passing_ml += 1
                    sym_signals.append({
                        'strategy': strat.name,
                        'action': sig.action,
                        'entry': sig.entry,
                        'rr': sig.risk_reward,
                        'conf': sig.confidence,
                        'ml_score': score,
                        'passes_ml': passes_ml,
                        'base_rate': base_rate,
                    })
        except Exception as e:
            pass
    
    if sym_signals:
        symbol_signal_map[symbol] = sym_signals
        print(f"  {symbol}: {len(sym_signals)} valid+ML signals")
        for s in sym_signals:
            ml_status = "PASS" if s['passes_ml'] else "FAIL"
            print(f"    -> {s['strategy']} | {s['action']} | R:R={s['rr']:.2f} | Conf={s['conf']:.2f} | ML={s['ml_score']:.3f} (gate={gate}) | {ml_status}")
    else:
        print(f"  {symbol}: 0 signals")

print(f"\n{'='*80}")
print(f"SUMMARY:")
print(f"  Total raw signals: {total_signals}")
print(f"  Valid signals (R:R >= {settings.MIN_RR}): {valid_signals}")
print(f"  Passing ML gate ({gate}): {passing_ml}")
print(f"  Symbols with signals: {len(symbol_signal_map)}")
print(f"  Symbols without signals: {len(indicator_frames) - len(symbol_signal_map)}")

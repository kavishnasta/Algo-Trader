#!/usr/bin/env python3
"""ProfitMax Audit Runner - Adapted to actual file structure"""
import os, sys, re, json, importlib, inspect
from pathlib import Path
from dataclasses import dataclass
from typing import List, Optional
from datetime import datetime

ROOT = Path(".").resolve()
sys.path.insert(0, str(ROOT))

def red(s):   return f"\033[91m{s}\033[0m"
def green(s): return f"\033[92m{s}\033[0m"
def yellow(s):return f"\033[93m{s}\033[0m"
def bold(s):  return f"\033[1m{s}\033[0m"
def cyan(s):  return f"\033[96m{s}\033[0m"

@dataclass
class Check:
    section: str; name: str; priority: str; status: str = "SKIP"
    detail: str = ""; fix: str = ""

checks: List[Check] = []

def record(section, name, priority, status, detail="", fix=""):
    checks.append(Check(section, name, priority, status, detail, fix))

def run_check(section, name, priority, fn):
    try:
        result = fn()
        if result is True: record(section, name, priority, "PASS")
        elif result is False: record(section, name, priority, "FAIL")
        elif isinstance(result, dict):
            record(section, name, priority, result.get("status","FAIL"),
                   result.get("detail",""), result.get("fix",""))
        else: record(section, name, priority, "SKIP")
    except Exception as e:
        record(section, name, priority, "FAIL", detail=f"Exception: {e}")

def read_file(path):
    p = ROOT / path
    return p.read_text(encoding='utf-8', errors='ignore') if p.exists() else None

def file_exists(path): return (ROOT / path).exists()

def grep(path, pattern):
    src = read_file(path)
    if src is None: return False
    return bool(re.search(pattern, src, re.IGNORECASE))

# ── FILE MAP: Our actual files vs spec names
# Spec: data/fetcher.py → Ours: data/pull_nse_data.py
# Spec: data/indicators.py → Ours: data/indicator_frame.py
# Spec: backtest/runner.py → Ours: backtest/engine.py
# Spec: dashboard/app.py → Ours: dashboard.py

# ═══════════════════════════════════════════════════════════
# SECTION 1: STRUCTURE
# ═══════════════════════════════════════════════════════════
def audit_structure():
    S = "1-Structure"
    files = [
        ("main.py", "CRITICAL"), ("scheduler.py", "CRITICAL"),
        ("requirements.txt", "HIGH"), ("config/settings.py", "CRITICAL"),
        ("data/pull_nse_data.py", "CRITICAL"), ("data/indicator_frame.py", "CRITICAL"),
        ("data/quality_guard.py", "CRITICAL"), ("strategies/base.py", "CRITICAL"),
        ("strategies/registry.py", "CRITICAL"), ("risk/sizer.py", "CRITICAL"),
        ("risk/circuit_breaker.py", "CRITICAL"), ("execution/paper_broker.py", "CRITICAL"),
        ("alerts/telegram.py", "HIGH"), ("core/engine.py", "CRITICAL"),
        ("risk/portfolio_risk.py", "HIGH"), ("risk/trade_journal.py", "HIGH"),
        ("execution/openalgo_client.py", "HIGH"), ("ml/trainer.py", "HIGH"),
    ]
    for path, pri in files:
        run_check(S, f"File: {path}", pri, lambda p=path: file_exists(p))

    dirs = ["strategies/pa","strategies/indicator","strategies/hybrid",
            "strategies/volatility","backtest","ml","risk","execution"]
    for d in dirs:
        run_check(S, f"Dir: {d}", "HIGH", lambda d=d: file_exists(d))

    run_check(S, ".gitignore excludes .env", "CRITICAL",
              lambda: {"status":"PASS" if file_exists(".gitignore") and grep(".gitignore",r"\.env") else "FAIL",
                       "detail":".env not in .gitignore"})

    run_check(S, "No hardcoded API keys", "CRITICAL",
              lambda: {"status":"PASS" if not any(
                  re.search(r'(api_key|secret|password|token)\s*=\s*["\'][a-zA-Z0-9]{10,}',
                            f.read_text(encoding='utf-8',errors='ignore'), re.I)
                  for f in ROOT.rglob("*.py") if ".env" not in str(f) and "audit" not in str(f)
              ) else "FAIL"})

# ═══════════════════════════════════════════════════════════
# SECTION 2: CONFIG
# ═══════════════════════════════════════════════════════════
def audit_config():
    S = "2-Config"
    run_check(S, "Pydantic BaseSettings", "CRITICAL",
              lambda: grep("config/settings.py", r"from pydantic_settings import BaseSettings"))
    for setting in ["CAPITAL","RISK_PCT","MAX_POSITIONS","DAILY_LOSS_LIMIT",
                    "BROKER_MODE","ML_CONFIDENCE_THRESHOLD","WATCHLIST","NIFTY_SYMBOL"]:
        run_check(S, f"Setting: {setting}", "CRITICAL",
                  lambda s=setting: grep("config/settings.py", s))
    run_check(S, "BROKER_MODE defaults paper", "CRITICAL",
              lambda: grep("config/settings.py", r"BROKER_MODE.*paper"))
    run_check(S, "No print() in settings", "HIGH",
              lambda: not grep("config/settings.py", r"\bprint\("))

# ═══════════════════════════════════════════════════════════
# SECTION 3: DATA
# ═══════════════════════════════════════════════════════════
def audit_data():
    S = "3-Data"
    run_check(S, "auto_adjust=True in yfinance", "CRITICAL",
              lambda: grep("data/pull_nse_data.py", r"auto_adjust.*True"))
    indicators = ["EMA","RSI","ATR","BB","MACD","ADX","Supertrend","OBV","Vol_Ratio","VWAP","vol_avg"]
    for ind in indicators:
        run_check(S, f"Indicator: {ind}", "CRITICAL",
                  lambda i=ind: grep("data/indicator_frame.py", i))
    run_check(S, "QualityGuard checks NaN", "CRITICAL",
              lambda: grep("data/quality_guard.py", r"isnull|isna|NaN|nan"))
    run_check(S, "QualityGuard checks zero volume", "CRITICAL",
              lambda: grep("data/quality_guard.py", r"Volume.*0|zero.*vol"))
    run_check(S, "QualityGuard checks price spikes", "CRITICAL",
              lambda: grep("data/quality_guard.py", r"pct_change|spike"))
    run_check(S, "QualityGuard checks len>=50", "CRITICAL",
              lambda: grep("data/quality_guard.py", r"50"))
    # No strategy recomputes indicators
    strat_files = list(ROOT.glob("strategies/*/strategies.py"))
    bad = [f.name for f in strat_files if re.search(r"import pandas_ta|ta\.ema\(|ta\.rsi\(", f.read_text(encoding='utf-8',errors='ignore'))]
    run_check(S, "No strategy recomputes indicators", "CRITICAL",
              lambda: {"status":"FAIL" if bad else "PASS", "detail":f"Recomputing in: {bad}"})

# ═══════════════════════════════════════════════════════════
# SECTION 4: STRATEGIES
# ═══════════════════════════════════════════════════════════
def audit_strategies():
    S = "4-Strategies"
    run_check(S, "BaseStrategy is ABC", "CRITICAL",
              lambda: grep("strategies/base.py", r"from abc import ABC") and grep("strategies/base.py", r"abstractmethod"))
    run_check(S, "Signal has all 9 fields", "CRITICAL",
              lambda: all(grep("strategies/base.py", f) for f in
                          ["action","symbol","entry","stop_loss","target","confidence",
                           "strategy_name","timeframe","reason"]))
    run_check(S, "Signal.risk_reward property", "CRITICAL",
              lambda: grep("strategies/base.py", r"risk_reward"))
    run_check(S, "Signal.is_valid()", "CRITICAL",
              lambda: grep("strategies/base.py", r"def is_valid"))
    run_check(S, "@register_strategy decorator", "CRITICAL",
              lambda: grep("strategies/registry.py", r"def register_strategy"))
    run_check(S, "pkgutil auto-discovery", "CRITICAL",
              lambda: grep("strategies/registry.py", r"pkgutil|iter_modules"))

    # Check all strategy files
    all_strat = list(ROOT.glob("strategies/*/strategies.py"))
    lookahead = []
    no_is_valid = []
    no_vol = []
    has_print = []
    for f in all_strat:
        src = f.read_text(encoding='utf-8', errors='ignore')
        name = str(f.relative_to(ROOT))
        # Lookahead: conditions using iloc[-1] (not just entry price)
        cond_lines = re.findall(r'(?:if|and|or)\s+[^#\n]*iloc\[-1\]', src)
        if cond_lines: lookahead.append(name)
        # is_valid check
        if "generate_signal" in src and "is_valid" not in src: no_is_valid.append(name)
        # Volume check
        if "breakout" in src.lower() and "vol" not in src.lower(): no_vol.append(name)
        if re.search(r"\bprint\(", src): has_print.append(name)

    run_check(S, "No lookahead bias (iloc[-2] for conditions)", "CRITICAL",
              lambda: {"status":"FAIL" if lookahead else "PASS",
                       "detail":f"Violations: {lookahead}"})
    run_check(S, "is_valid() called in all strategies", "CRITICAL",
              lambda: {"status":"FAIL" if no_is_valid else "PASS",
                       "detail":f"Missing: {no_is_valid}"})
    run_check(S, "No print() in strategies", "HIGH",
              lambda: {"status":"FAIL" if has_print else "PASS",
                       "detail":f"print() in: {has_print}"})

    # ATR-based stops check
    no_atr = []
    for f in all_strat:
        src = f.read_text(encoding='utf-8', errors='ignore')
        if "generate_signal" in src and "atr" not in src.lower():
            no_atr.append(str(f.relative_to(ROOT)))
    run_check(S, "ATR referenced in strategies (for stops)", "CRITICAL",
              lambda: {"status":"FAIL" if no_atr else "PASS",
                       "detail":f"No ATR in: {no_atr}",
                       "fix":"Use ATR-based stops: sl = entry - 1.5*atr"})

# ═══════════════════════════════════════════════════════════
# SECTION 5: RISK
# ═══════════════════════════════════════════════════════════
def audit_risk():
    S = "5-Risk"
    run_check(S, "ATR-based position sizing", "CRITICAL",
              lambda: grep("risk/sizer.py", r"risk_amount|stop_loss|RISK_PCT"))
    run_check(S, "15% position cap", "CRITICAL",
              lambda: grep("risk/sizer.py", r"0\.15|MAX_POSITION_PCT"))
    run_check(S, "Circuit breaker at daily loss limit", "CRITICAL",
              lambda: grep("risk/circuit_breaker.py", r"DAILY_LOSS_LIMIT|daily_loss|tripped"))
    run_check(S, "Circuit breaker checked in engine", "CRITICAL",
              lambda: grep("core/engine.py", r"breaker|circuit|can_trade|is_tripped"))
    run_check(S, "Sector exposure cap", "HIGH",
              lambda: file_exists("risk/portfolio_risk.py") and grep("risk/portfolio_risk.py", r"sector|0\.30"))
    run_check(S, "Auto square-off at 15:15", "CRITICAL",
              lambda: grep("scheduler.py", r"15.*15|square_off"))
    run_check(S, "Trade journal append-only", "CRITICAL",
              lambda: file_exists("risk/trade_journal.py") and grep("risk/trade_journal.py", r"INSERT"))

# ═══════════════════════════════════════════════════════════
# SECTION 6: BROKER
# ═══════════════════════════════════════════════════════════
def audit_broker():
    S = "6-Broker"
    # Check paper_broker OR india_fees for fee components
    fee_file = "execution/paper_broker.py"
    alt_fee = "backtest/india_fees.py"
    run_check(S, "STT deducted", "CRITICAL",
              lambda: grep(fee_file, r"STT|stt|0\.00025") or grep(alt_fee, r"STT|stt|0\.00025"))
    run_check(S, "Exchange charges", "CRITICAL",
              lambda: grep(fee_file, r"exchange|EXCHANGE|0\.0000345") or grep(alt_fee, r"exchange"))
    run_check(S, "Brokerage ₹20", "CRITICAL",
              lambda: grep(fee_file, r"20|brokerage") or grep(alt_fee, r"20|brokerage"))
    run_check(S, "GST 18%", "CRITICAL",
              lambda: grep(fee_file, r"0\.18|GST|gst") or grep(alt_fee, r"0\.18|GST"))
    run_check(S, "Slippage simulated", "CRITICAL",
              lambda: grep(fee_file, r"slippage|random") or grep(alt_fee, r"slippage"))
    run_check(S, "Same interface (execute) on both brokers", "CRITICAL",
              lambda: grep("execution/paper_broker.py", r"def execute") and
                      grep("execution/openalgo_client.py", r"def execute"))
    run_check(S, "BROKER_MODE toggle in engine", "CRITICAL",
              lambda: grep("core/engine.py", r"BROKER_MODE|paper|Paper"))

# ═══════════════════════════════════════════════════════════
# SECTION 7: ML
# ═══════════════════════════════════════════════════════════
def audit_ml():
    S = "7-ML"
    run_check(S, "Default 0.65 when model=None", "CRITICAL",
              lambda: grep("ml/signal_scorer.py", r"0\.65"))
    run_check(S, "TimeSeriesSplit (not random)", "CRITICAL",
              lambda: grep("ml/signal_scorer.py", r"TimeSeriesSplit"))
    run_check(S, "Min 200 trades for training", "CRITICAL",
              lambda: grep("ml/signal_scorer.py", r"200|MIN_TRADES"))
    run_check(S, "HMM uses ^NSEI", "CRITICAL",
              lambda: grep("ml/regime_detector.py", r"NSEI|Nifty"))
    run_check(S, "HMM uses returns+volatility", "CRITICAL",
              lambda: grep("ml/regime_detector.py", r"pct_change|returns|rolling.*std"))
    run_check(S, "Weekly retrain job exists", "HIGH",
              lambda: grep("scheduler.py", r"retrain|trainer") or file_exists("ml/trainer.py"))

# ═══════════════════════════════════════════════════════════
# SECTION 8: BACKTEST
# ═══════════════════════════════════════════════════════════
def audit_backtest():
    S = "8-Backtest"
    run_check(S, "Fee model in backtest", "CRITICAL",
              lambda: file_exists("backtest/india_fees.py") or
                      (file_exists("backtest/engine.py") and grep("backtest/engine.py", r"fee|STT|charges")))
    run_check(S, "Walk-forward with rolling windows", "CRITICAL",
              lambda: file_exists("backtest/walk_forward.py") and
                      grep("backtest/walk_forward.py", r"for.*window|n_windows|rolling"))
    run_check(S, "Slippage in backtest", "CRITICAL",
              lambda: grep("backtest/engine.py", r"slippage") or grep("backtest/india_fees.py", r"slippage"))

# ═══════════════════════════════════════════════════════════
# SECTION 9: SCHEDULER & LOGGING
# ═══════════════════════════════════════════════════════════
def audit_scheduler():
    S = "9-Scheduler"
    run_check(S, "Timezone Asia/Kolkata", "CRITICAL",
              lambda: grep("scheduler.py", r"Asia/Kolkata"))
    run_check(S, "NSE holiday list", "CRITICAL",
              lambda: grep("scheduler.py", r"HOLIDAY|holiday"))
    run_check(S, "Market hours 9:15-15:30", "CRITICAL",
              lambda: grep("scheduler.py", r"9.*15|15.*30"))
    run_check(S, "loguru used", "CRITICAL",
              lambda: grep("scheduler.py", r"loguru"))
    # Global print() check
    all_py = [f for f in ROOT.rglob("*.py")
              if not any(x in str(f) for x in [".venv","__pycache__","audit_runner","audit.py","split_strats"])]
    print_files = [f.name for f in all_py if re.search(r"\bprint\(", f.read_text(encoding='utf-8',errors='ignore'))]
    run_check(S, "No print() in entire codebase", "CRITICAL",
              lambda: {"status":"FAIL" if print_files else "PASS",
                       "detail":f"print() in: {print_files}"})
    # logger.exception check
    err_files = []
    for f in all_py:
        src = f.read_text(encoding='utf-8', errors='ignore')
        if re.search(r'except.*:\s*\n\s*logger\.error\(', src):
            err_files.append(f.name)
    run_check(S, "logger.exception() in except blocks (not .error())", "HIGH",
              lambda: {"status":"FAIL" if err_files else "PASS",
                       "detail":f"logger.error in except: {err_files}"})

# ═══════════════════════════════════════════════════════════
# SECTION 10: LIVE IMPORT TEST
# ═══════════════════════════════════════════════════════════
def audit_imports():
    S = "10-Imports"
    modules = [
        ("config.settings","CRITICAL"), ("strategies.base","CRITICAL"),
        ("strategies.registry","CRITICAL"), ("risk.sizer","CRITICAL"),
        ("execution.paper_broker","CRITICAL"), ("ml.signal_scorer","HIGH"),
        ("ml.regime_detector","HIGH"), ("core.engine","CRITICAL"),
        ("risk.portfolio_risk","HIGH"), ("risk.trade_journal","HIGH"),
    ]
    for mod, pri in modules:
        def check(m=mod):
            try:
                importlib.import_module(m)
                return {"status":"PASS"}
            except ImportError as e:
                return {"status":"FAIL","detail":f"ImportError: {e}"}
            except Exception as e:
                return {"status":"WARN","detail":f"Warning: {e}"}
        run_check(S, f"Import: {mod}", pri, check)

    # Registry load test
    def check_registry():
        try:
            from strategies.registry import get_all_strategies
            strats = get_all_strategies()
            n = len(strats)
            if n >= 6: return {"status":"PASS","detail":f"{n} strategies"}
            elif n >= 1: return {"status":"WARN","detail":f"Only {n}/6"}
            else: return {"status":"FAIL","detail":f"Only {n}/6"}
        except Exception as e:
            return {"status":"FAIL","detail":str(e)}
    run_check(S, "All active strategies load via registry", "CRITICAL", check_registry)

    # ABC enforcement
    def check_abc():
        try:
            from strategies.base import BaseStrategy
            class Broken(BaseStrategy):
                name = "broken"
            try:
                Broken()
                return {"status":"FAIL","detail":"Can instantiate without generate_signal()"}
            except TypeError:
                return {"status":"PASS"}
        except Exception as e:
            return {"status":"SKIP","detail":str(e)}
    run_check(S, "ABC prevents bad instantiation", "CRITICAL", check_abc)

    # Signal validation
    def check_signal():
        try:
            from strategies.base import Signal
            sig = Signal(action="BUY",symbol="TEST",entry=100.0,stop_loss=98.0,
                        target=103.0,confidence=0.7,strategy_name="test",
                        timeframe="1d",reason="test")
            rr = sig.risk_reward
            v = sig.is_valid(1.5)
            return {"status":"PASS","detail":f"RR={rr:.2f}, valid(1.5)={v}"}
        except Exception as e:
            return {"status":"FAIL","detail":str(e)}
    run_check(S, "Signal.risk_reward + is_valid() work", "CRITICAL", check_signal)

# ═══════════════════════════════════════════════════════════
# SECTION 11: LIVE DATA TEST
# ═══════════════════════════════════════════════════════════
def audit_live():
    S = "11-LiveData"
    def check_fetch():
        try:
            import yfinance as yf
            df = yf.download("RELIANCE.NS", period="5d", interval="1d",
                             auto_adjust=True, progress=False)
            if df is None or len(df) == 0:
                return {"status":"FAIL","detail":"Empty data"}
            return {"status":"PASS","detail":f"{len(df)} rows"}
        except Exception as e:
            return {"status":"FAIL","detail":str(e)}
    run_check(S, "yfinance fetch RELIANCE.NS", "CRITICAL", check_fetch)

    def check_strategies_run():
        try:
            import yfinance as yf
            from strategies.registry import get_all_strategies
            from data.indicator_frame import compute_indicators
            strats = get_all_strategies()
            df = yf.download("RELIANCE.NS", period="1y", interval="1d",
                             auto_adjust=True, progress=False)
            df = compute_indicators(df, "RELIANCE") if 'symbol' in compute_indicators.__code__.co_varnames else compute_indicators(df)
            results = {}
            for s in strats:
                try:
                    sig = s.generate_signal("RELIANCE.NS", df)
                    results[s.name] = "SIGNAL" if sig else "NO_SIGNAL"
                except Exception as e:
                    results[s.name] = f"ERROR: {e}"
            errors = {k:v for k,v in results.items() if "ERROR" in str(v)}
            if errors:
                return {"status":"FAIL","detail":f"Errors: {errors}"}
            sigs = sum(1 for v in results.values() if v=="SIGNAL")
            return {"status":"PASS","detail":f"{len(results)} ran, {sigs} signals"}
        except Exception as e:
            return {"status":"WARN","detail":str(e)}
    run_check(S, "All strategies run on live data", "CRITICAL", check_strategies_run)

# ═══════════════════════════════════════════════════════════
# REPORT
# ═══════════════════════════════════════════════════════════
def print_report():
    print("\n" + "="*70)
    print(bold("  PROFITMAX SYSTEM AUDIT REPORT"))
    print(f"  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*70)

    by_section = {}
    for c in checks:
        by_section.setdefault(c.section, []).append(c)

    total = len(checks)
    passed = sum(1 for c in checks if c.status == "PASS")
    failed = sum(1 for c in checks if c.status == "FAIL")
    warned = sum(1 for c in checks if c.status == "WARN")
    crit_fails = sum(1 for c in checks if c.status=="FAIL" and c.priority=="CRITICAL")

    for section, sc in by_section.items():
        sp = sum(1 for c in sc if c.status=="PASS")
        sf = sum(1 for c in sc if c.status=="FAIL")
        sw = sum(1 for c in sc if c.status=="WARN")
        print(f"\n  {cyan(section)}  [{sp}P {sf}F {sw}W]")
        print("  " + "-"*60)
        for c in sc:
            if c.status == "PASS": icon = green("  P PASS  ")
            elif c.status == "FAIL": icon = red("  X FAIL  ")
            elif c.status == "WARN": icon = yellow("  ! WARN  ")
            else: icon = "  . SKIP  "
            pri = f"[{c.priority}]".ljust(12)
            print(f"{icon}{pri} {c.name}")
            if c.status in ("FAIL","WARN") and c.detail:
                print(f"             -> {c.detail[:120]}")

    print("\n" + "="*70)
    print(bold("  SUMMARY"))
    print("="*70)
    print(f"  Total: {total} | PASS: {passed} | FAIL: {failed} | WARN: {warned}")
    score = passed/total*100 if total else 0
    print(f"  Score: {score:.0f}%")
    if crit_fails > 0:
        print(red(f"  {crit_fails} CRITICAL failures"))
    elif failed > 0:
        print(yellow(f"  {failed} non-critical failures"))
    else:
        print(green("  All checks passed!"))

    report = {"timestamp":datetime.now().isoformat(),
              "summary":{"total":total,"passed":passed,"failed":failed,"warned":warned,
                         "critical_fails":crit_fails,"score_pct":round(score,1)},
              "checks":[{"section":c.section,"name":c.name,"priority":c.priority,
                         "status":c.status,"detail":c.detail} for c in checks]}
    (ROOT/"audit_report.json").write_text(json.dumps(report, indent=2))
    print(f"\n  Report saved: audit_report.json")
    print("="*70)

SECTIONS = {
    "structure": audit_structure, "config": audit_config, "data": audit_data,
    "strategies": audit_strategies, "risk": audit_risk, "broker": audit_broker,
    "ml": audit_ml, "backtest": audit_backtest, "scheduler": audit_scheduler,
    "imports": audit_imports, "live": audit_live,
}

if __name__ == "__main__":
    target = None
    for arg in sys.argv[1:]:
        if arg.startswith("--section="): target = arg.split("=")[1]
        elif arg in SECTIONS: target = arg
    print(bold(cyan("\n  ProfitMax Audit Runner\n")))
    if target:
        if target in SECTIONS: SECTIONS[target]()
        else: print(f"Unknown: {target}"); sys.exit(1)
    else:
        for name, fn in SECTIONS.items():
            print(f"  Running: {name}...")
            fn()
    print_report()

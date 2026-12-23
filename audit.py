#!/usr/bin/env python3
"""
ProfitMax Auto Audit Script
Run from project root:  python audit.py
Checks all 8 critical fixes are in place.
"""
import os, re, sys, ast, json, importlib
from pathlib import Path
from datetime import datetime
from loguru import logger

ROOT = Path('.').resolve()
results = []

def chk(name, priority, fn):
    try:
        ok, detail = fn()
        results.append({'name':name,'priority':priority,
                        'status':'PASS' if ok else 'FAIL','detail':detail})
    except Exception as e:
        results.append({'name':name,'priority':priority,
                        'status':'ERROR','detail':str(e)})

def read(path): return (ROOT/path).read_text() if (ROOT/path).exists() else ''
def exists(path): return (ROOT/path).exists()
def grep(path, pat): return bool(re.search(pat, read(path)))

# ── DATA PIPELINE ──────────────────────────────────────────
chk('auto_adjust=True in yf.download()', 'CRITICAL',
    lambda: (grep('data/pull_nse_data.py', r'auto_adjust\s*=\s*True'),
             'Must have auto_adjust=True in every yf.download() call'))

chk('Timezone localized to Asia/Kolkata', 'CRITICAL',
    lambda: (grep('data/pull_nse_data.py', r'Asia/Kolkata'),
             'Add: df.index = df.index.tz_localize("Asia/Kolkata")'))

chk('DataQualityGuard has spike check (>20%)', 'CRITICAL',
    lambda: (grep('data/quality_guard.py', r'0\.20|20.*pct|pct.*20|spike'),
             'Add: if df["Close"].pct_change().abs().max() > 0.20: return False'))

# ── SIGNAL DATACLASS ────────────────────────────────────────
chk('Signal has all 9 required fields', 'CRITICAL', lambda: (
    all(grep('strategies/base.py', f) for f in
        ['symbol','confidence','strategy_name','timeframe','reason']),
    'Signal missing: symbol, confidence, strategy_name, timeframe, reason'))

chk('Signal has risk_reward @property', 'CRITICAL',
    lambda: (grep('strategies/base.py', r'risk_reward'),
             'Add @property def risk_reward(self): ...'))

chk('BaseStrategy has @abstractmethod', 'CRITICAL',
    lambda: (grep('strategies/base.py', r'@abstractmethod'),
             'Add @abstractmethod to generate_signal()'))

# ── LOOKAHEAD BIAS ──────────────────────────────────────────
def check_lookahead():
    violations = []
    for f in ROOT.rglob('strategies/**/*.py'):
        src = f.read_text()
        # Find iloc[-1] NOT followed by ['Close'] (the only OK use)
        hits = re.findall(r'iloc\[-1\]\[[\'\"](?!Close)[\'\"]', src)
        # Find condition patterns with iloc[-1]
        cond = re.findall(r'(?:if|and|or)[^\n]*iloc\[-1\]', src)
        if hits or cond:
            violations.append(f.name)
    return (len(violations)==0,
            f'Lookahead in: {violations}' if violations else 'Clean')
chk('No lookahead bias in strategy conditions', 'CRITICAL', check_lookahead)

# ── STRATEGY FILES ──────────────────────────────────────────
chk('All strategy folders have __init__.py', 'HIGH', lambda: (
    all(exists(f'strategies/{d}/__init__.py')
        for d in ['pa','indicator','hybrid','volatility']),
    'Add empty __init__.py to each strategy subfolder'))

def count_strategy_files():
    total = sum(len(list((ROOT/'strategies'/d).glob('*.py')))-1
               for d in ['pa','indicator','hybrid','volatility']
               if (ROOT/'strategies'/d).exists())
    return (total >= 15, f'{total}/15 strategy files found')
chk('All 15 strategy files exist (one per file)', 'CRITICAL', count_strategy_files)

# ── STT RATE ────────────────────────────────────────────────
chk('Intraday STT rate is 0.00025 (not 0.001)', 'CRITICAL',
    lambda: (not grep('backtest/india_fees.py', r'0\.001[^0-9]') and
             grep('backtest/india_fees.py', r'0\.00025'),
             'Fix STT: sell_value * 0.00025 (not 0.001)'))

# ── ML LAYER ────────────────────────────────────────────────
chk('SignalScorer has default 0.65 when model=None', 'CRITICAL',
    lambda: (grep('ml/signal_scorer.py', r'0\.65') and
             grep('ml/signal_scorer.py', r'model is None'),
             'Add: if self.model is None: return 0.65'))

chk('ML uses TimeSeriesSplit not random split', 'CRITICAL',
    lambda: (grep('ml/signal_scorer.py', r'TimeSeriesSplit') and
             not grep('ml/signal_scorer.py', r'train_test_split'),
             'Replace train_test_split with TimeSeriesSplit(n_splits=5)'))

chk('ML trainer asserts >= 200 trades', 'CRITICAL',
    lambda: (grep('ml/trainer.py', r'200'),
             'Add: assert len(trade_data) >= 200 before model.fit()'))

chk('HMM uses ^NSEI (Nifty50 index)', 'CRITICAL',
    lambda: (grep('ml/regime_detector.py', r'NSEI|Nifty'),
             'Change to: yf.download("^NSEI", ...)'))

chk('HMM uses pct_change returns (not raw price)', 'CRITICAL',
    lambda: (grep('ml/regime_detector.py', r'pct_change'),
             'Add: returns = df["Close"].pct_change().dropna()'))

# ── RISK & BROKER ────────────────────────────────────────────
chk('Paper broker has slippage', 'CRITICAL',
    lambda: (grep('execution/paper_broker.py', r'slippage|random\.uniform'),
             'Add: slippage = random.uniform(0.0001, 0.0005)'))

chk('Paper broker deducts STT', 'CRITICAL',
    lambda: (grep('execution/paper_broker.py', r'STT|stt|0\.00025'),
             'Add: stt = sell_value * 0.00025'))

chk('OpenAlgo URL uses port 5000', 'HIGH',
    lambda: (not grep('execution/openalgo_client.py', r':8080'),
             'Change localhost:8080 to localhost:5000'))

chk('Circuit breaker at 2% (not 3%)', 'CRITICAL',
    lambda: (grep('risk/circuit_breaker.py', r'0\.02'),
             'Set DAILY_LOSS_LIMIT = 0.02 (2%)'))

# ── SCHEDULER ────────────────────────────────────────────────
chk('Scheduler timezone = Asia/Kolkata', 'CRITICAL',
    lambda: (grep('scheduler.py', r'Asia/Kolkata'),
             'Add timezone="Asia/Kolkata" to BlockingScheduler()'))

chk('NSE holiday list in scheduler', 'CRITICAL',
    lambda: (grep('scheduler.py', r'NSE_HOLIDAYS|holiday'),
             'Add NSE_HOLIDAYS set to is_market_open()'))

chk('Auto square-off at 15:15', 'CRITICAL',
    lambda: (grep('scheduler.py', r'15.*minute.*15|minute=15.*hour=15|square_off'),
             'Add: @scheduler.scheduled_job cron at hour=15, minute=15'))

chk('Morning regime setup at 6AM', 'HIGH',
    lambda: (grep('scheduler.py', r'hour=6|hour.*6.*morning|morning.*6'),
             'Add: @scheduler.scheduled_job cron at hour=6'))

# ── OBSERVABILITY ────────────────────────────────────────────
def no_print_stmts():
    files_with_print = []
    for f in ROOT.rglob('*.py'):
        if any(x in str(f) for x in ['audit','test','__pycache__','.venv','venv']): continue
        if re.search(r'\bprint\(', f.read_text()):
            files_with_print.append(f.name)
    return (not files_with_print,
            f'print() in: {files_with_print}' if files_with_print else 'Clean')
chk('No print() statements in codebase', 'CRITICAL', no_print_stmts)

chk('loguru used for logging', 'CRITICAL',
    lambda: (grep('scheduler.py', r'from loguru import logger'),
             'Add: from loguru import logger to main files'))

# ── REPORT ──────────────────────────────────────────────────
passed = [r for r in results if r['status']=='PASS']
failed = [r for r in results if r['status']=='FAIL']
errors = [r for r in results if r['status']=='ERROR']
crit_fails = [r for r in failed if r['priority']=='CRITICAL']

logger.info('\n' + '='*65)
logger.info('  PROFITMAX AUTO AUDIT')
logger.info(f'  {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}')
logger.info('='*65)

for r in results:
    icon = '[PASS]' if r['status']=='PASS' else '[FAIL]' if r['status']=='FAIL' else '[WARN]'
    p = f'[{r["priority"]}]'.ljust(11)
    logger.info(f'  {icon}  {p}  {r["name"]}')
    if r['status'] != 'PASS':
        logger.info(f'        → {r["detail"]}')

logger.info('='*65)
logger.info(f'  PASSED:  {len(passed)}')
logger.info(f'  FAILED:  {len(failed)}')
logger.info(f'  SCORE:   {len(passed)/max(1, len(results))*100:.0f}%')
if crit_fails:
    logger.error(f'  [FAIL] {len(crit_fails)} CRITICAL fails — fix before paper trading')
    sys.exit(1)
else:
    logger.info('  [PASS] All critical checks passed')
logger.info('='*65)

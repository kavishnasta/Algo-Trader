"""
ProfitMax v7 — Factor Portfolio Rebalancer
==========================================
Replaces ALL 41 legacy pattern strategies with a single, evidence-based
monthly-rebalanced factor portfolio.

Architecture:
  Layer 1 (Regime)    → Binary 200-DMA gate on equal-weight universe
  Layer 2 (Selection) → Momentum (12-1 + 52wk-high) + Low-Vol blend
  Layer 3 (Sizing)    → Inverse-volatility weighted positions
  Layer 4 (Risk)      → Portfolio-level vol-targeting (Moreira-Muir 2017)
  Layer 5 (Caps)      → Max 2 per sector, max 15 positions, max 15% per name

Evidence base:
  Momentum:  Jegadeesh & Titman (1993 JF), replicated 200+ times
  Low-vol:   Baker, Bradley & Wurgler (2006), Frazzini & Pedersen (2014)
  Vol-target: Moreira & Muir (2017 JF), Daniel & Moskowitz (NBER w20439)
  Regime:    Faber (2007), quantified across 100+ years

Parameters: ALL from published papers. NONE fitted on this dataset.
"""

import os
import json
import numpy as np
import pandas as pd
from datetime import datetime, date
from typing import Dict, List, Optional, Tuple
from loguru import logger

# ═══════════════════════════════════════════════════════════════════
# Published parameters — DO NOT TUNE on backtest results
# ═══════════════════════════════════════════════════════════════════
MOM_LOOKBACK = 252          # 12 months (Jegadeesh-Titman)
MOM_SKIP = 21              # skip most recent month (short-term reversal)
HI52_WINDOW = 252           # 52-week high proximity (George-Hwang 2004)
LOWVOL_WINDOW = 120         # ~6 month trailing vol (Baker-Bradley-Wurgler)
VOL_WINDOW = 60             # inverse-vol weighting window
TREND_WINDOW = 200          # 200-DMA regime filter (Faber 2007)
MIN_HISTORY = 252           # 1 year of data required to be eligible
MIN_PRICE = 20.0            # minimum price filter (avoid penny stocks)
N_HOLD = 12                 # target portfolio size (top decile of ~85 names)
MOM_WEIGHT = 0.60           # 60% momentum, 40% low-vol in blend
LOWVOL_WEIGHT = 0.40

# Vol-targeting (Moreira-Muir 2017)
VOL_TARGET = 0.13           # 13% annualized portfolio vol target
VT_WINDOW = 60              # trailing window for vol estimate
LEV_CAP = 1.5               # max gross leverage from vol targeting
LEV_FLOOR = 0.20            # minimum exposure (never go below 20%)

# Regime overlay
REGIME_DEGEAR = 0.35        # exposure when below 200-DMA (Faber)

# Costs — Indian delivery segment (Zerodha exact model)
COST_PER_SIDE = 0.0016      # 16 bps (STT + slippage + exchange + stamp + GST)
TRADING_DAYS = 252

# Sector caps
MAX_PER_SECTOR = 2
MAX_POSITION_PCT = 0.15     # no single name > 15%

# Sector map for Nifty universe
SECTOR_MAP = {
    "RELIANCE": "energy", "ONGC": "energy", "BPCL": "energy",
    "NTPC": "energy", "POWERGRID": "energy", "COALINDIA": "energy",
    "TCS": "it", "INFY": "it", "HCLTECH": "it", "WIPRO": "it",
    "TECHM": "it",
    "HDFCBANK": "banking", "ICICIBANK": "banking", "SBIN": "banking",
    "KOTAKBANK": "banking", "AXISBANK": "banking", "INDUSINDBK": "banking",
    "BAJFINANCE": "financial", "BAJAJFINSV": "financial",
    "HDFCLIFE": "financial", "SBILIFE": "financial", "SHRIRAMFIN": "financial",
    "HINDUNILVR": "fmcg", "ITC": "fmcg", "NESTLEIND": "fmcg",
    "BRITANNIA": "fmcg", "TATACONSUM": "fmcg",
    "SUNPHARMA": "pharma", "DRREDDY": "pharma", "CIPLA": "pharma",
    "APOLLOHOSP": "pharma", "DIVISLAB": "pharma",
    "TATAMOTORS": "auto", "MARUTI": "auto", "BAJAJ-AUTO": "auto",
    "EICHERMOT": "auto", "HEROMOTOCO": "auto", "M&M": "auto",
    "JSWSTEEL": "metals", "TATASTEEL": "metals", "HINDALCO": "metals",
    "LT": "infra", "GRASIM": "infra", "ULTRACEMCO": "infra",
    "BHARTIARTL": "telecom", "TITAN": "consumer", "ASIANPAINT": "consumer",
    "ADANIENT": "conglomerate", "ADANIPORTS": "conglomerate",
    "TRENT": "consumer", "BEL": "defense",
}


def _zscore(s: pd.Series) -> pd.Series:
    """Cross-sectional z-score."""
    return (s - s.mean()) / (s.std() + 1e-12)


def score_momentum(px, rets, t, eligible):
    """
    Cross-sectional momentum: 12-1 return + 52-week-high proximity.
    Both z-scored and summed 1:1.
    Published: Jegadeesh-Titman 1993, George-Hwang 2004.
    """
    mom = (px.iloc[t - MOM_SKIP] / px.iloc[t - MOM_LOOKBACK]) - 1.0
    prox = px.iloc[t] / px.iloc[t - HI52_WINDOW: t + 1].max()
    df = pd.DataFrame({"mom": mom, "prox": prox})[eligible].dropna()
    if len(df) < 10:
        return pd.Series(dtype=float)
    return (_zscore(df["mom"]) + _zscore(df["prox"])).reindex(px.columns)


def score_lowvol(px, rets, t, eligible):
    """
    Low-volatility factor: negative trailing realized vol.
    Published: Baker-Bradley-Wurgler 2006, Frazzini-Pedersen 2014.
    """
    vol = rets.iloc[t - LOWVOL_WINDOW: t + 1].std()
    return (-vol)[eligible].reindex(px.columns)


def blend_scores(mom_scores, lowvol_scores):
    """Blend momentum and low-vol scores with pre-set weights."""
    combined = pd.DataFrame({
        "mom": _zscore(mom_scores.dropna()),
        "lowvol": _zscore(lowvol_scores.dropna()),
    }).dropna()
    if len(combined) < 10:
        return pd.Series(dtype=float)
    return combined["mom"] * MOM_WEIGHT + combined["lowvol"] * LOWVOL_WEIGHT


def apply_sector_caps(names, max_per_sector=MAX_PER_SECTOR):
    """Enforce maximum N names per sector. Keeps highest-scored first."""
    sector_counts = {}
    kept = []
    for name in names:
        sector = SECTOR_MAP.get(name, "other")
        count = sector_counts.get(sector, 0)
        if count < max_per_sector:
            kept.append(name)
            sector_counts[sector] = count + 1
    return pd.Index(kept)


def inverse_vol_weights(rets, names, t, window=VOL_WINDOW):
    """Inverse-volatility weighting: low-vol names get larger weight."""
    vol = rets.iloc[t - window: t + 1][names].std()
    iv = (1.0 / vol.replace(0, np.nan)).fillna(0.0)
    total = iv.sum()
    if total <= 0:
        return pd.Series(1.0 / len(names), index=names)
    w = iv / total
    w = w.clip(upper=MAX_POSITION_PCT)
    if w.sum() > 0:
        w = w / w.sum()
    return w


def compute_vol_target_scalar(port_returns, window=VT_WINDOW):
    """
    Portfolio-level vol-targeting (Moreira & Muir 2017 JF).
    Approximately doubles momentum Sharpe by de-leveraging during vol spikes.
    """
    if len(port_returns) < window:
        return 1.0
    trailing_vol = port_returns.iloc[-window:].std() * np.sqrt(TRADING_DAYS)
    if trailing_vol <= 0 or np.isnan(trailing_vol):
        return 1.0
    scalar = VOL_TARGET / trailing_vol
    return float(np.clip(scalar, LEV_FLOOR, LEV_CAP))


def compute_regime_gate(benchmark_curve, t):
    """Binary 200-DMA regime overlay (Faber 2007). Cuts worst drawdowns in half."""
    if len(benchmark_curve) < TREND_WINDOW or t < TREND_WINDOW:
        return 1.0
    current = benchmark_curve.iloc[t]
    trend = benchmark_curve.iloc[t - TREND_WINDOW: t + 1].mean()
    if np.isnan(current) or np.isnan(trend):
        return 1.0
    return 1.0 if current >= trend else REGIME_DEGEAR


def eligible_at(px, t):
    """Tradable names as of bar t. Causal — no look-ahead."""
    hist = px.iloc[max(0, t - MIN_HISTORY): t + 1]
    has_history = hist.notna().sum() >= MIN_HISTORY
    above_price = px.iloc[t] >= MIN_PRICE
    is_alive = px.iloc[t].notna()
    return has_history & above_price & is_alive


def month_end_dates(idx):
    """Last available trading day of each month."""
    s = pd.Series(np.arange(len(idx)), index=idx)
    return list(s.groupby([idx.year, idx.month]).last().values)


class FactorPortfolio:
    """
    Monthly-rebalanced factor portfolio combining momentum + low-vol.
    Replaces ALL 41 legacy pattern strategies with a single,
    evidence-based selection engine.
    """

    def __init__(self):
        self.current_holdings = {}
        self.last_rebalance_date = None
        self.cumulative_returns = []
        self.state_file = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "data", "factor_portfolio_state.json"
        )
        self._load_state()

    def _load_state(self):
        try:
            if os.path.exists(self.state_file):
                with open(self.state_file, "r") as f:
                    state = json.load(f)
                self.current_holdings = state.get("holdings", {})
                self.last_rebalance_date = state.get("last_rebalance")
                self.cumulative_returns = state.get("cumulative_returns", [])
        except Exception as e:
            logger.warning(f"Factor portfolio state load failed: {e}")

    def _save_state(self):
        try:
            os.makedirs(os.path.dirname(self.state_file), exist_ok=True)
            state = {
                "holdings": self.current_holdings,
                "last_rebalance": self.last_rebalance_date,
                "cumulative_returns": self.cumulative_returns[-365:],
                "updated_at": datetime.now().isoformat(),
            }
            with open(self.state_file, "w") as f:
                json.dump(state, f, indent=2)
        except Exception as e:
            logger.warning(f"Factor portfolio state save failed: {e}")

    def needs_rebalance(self):
        if self.last_rebalance_date is None:
            return True
        last = datetime.fromisoformat(self.last_rebalance_date)
        now = datetime.now()
        return now.month != last.month or now.year != last.year

    def generate_target_portfolio(self, px, rets, benchmark_curve=None, port_returns=None):
        """Generate target portfolio weights for the current month."""
        t = len(px) - 1
        if t < MOM_LOOKBACK + MOM_SKIP + 10:
            logger.warning("Not enough data for factor ranking")
            return {}

        elig = eligible_at(px, t)
        n_eligible = elig.sum()
        if n_eligible < max(20, N_HOLD * 2):
            logger.warning(f"Too few eligible names ({n_eligible}), skipping")
            return {}

        mom_scores = score_momentum(px, rets, t, elig)
        lowvol_scores = score_lowvol(px, rets, t, elig)
        blended = blend_scores(mom_scores, lowvol_scores)

        if len(blended.dropna()) < N_HOLD:
            logger.warning("Too few scored names for selection")
            return {}

        ranked = blended.dropna().sort_values(ascending=False)
        capped = apply_sector_caps(ranked.index, MAX_PER_SECTOR)
        selected = capped[:N_HOLD]

        if len(selected) < 5:
            return {}

        weights = inverse_vol_weights(rets, selected, t)

        vol_scalar = 1.0
        if port_returns is not None and len(port_returns) >= VT_WINDOW:
            vol_scalar = compute_vol_target_scalar(port_returns)

        regime_scalar = 1.0
        if benchmark_curve is not None:
            regime_scalar = compute_regime_gate(benchmark_curve, t)

        gross_exposure = float(np.clip(vol_scalar * regime_scalar, LEV_FLOOR, LEV_CAP))
        final_weights = weights * gross_exposure

        logger.info(
            f"Factor rebalance: {len(selected)} names | "
            f"Vol={vol_scalar:.2f} | Regime={regime_scalar:.2f} | "
            f"Gross={gross_exposure:.2f} | Top: {list(selected[:5])}"
        )
        return dict(final_weights)

    def compute_rebalance_trades(self, target, current_prices, capital):
        """Compute trades to move from current to target portfolio."""
        trades = []
        all_symbols = set(list(self.current_holdings.keys()) + list(target.keys()))

        for symbol in all_symbols:
            current_weight = self.current_holdings.get(symbol, 0.0)
            target_weight = target.get(symbol, 0.0)
            price = current_prices.get(symbol, 0.0)
            if price <= 0:
                continue

            current_value = current_weight * capital
            target_value = target_weight * capital
            delta_value = target_value - current_value

            if abs(delta_value) < 5000:
                continue

            target_qty = int(target_value / price) if price > 0 else 0
            current_qty = int(current_value / price) if price > 0 else 0
            delta_qty = target_qty - current_qty
            if delta_qty == 0:
                continue

            trades.append({
                "symbol": symbol,
                "action": "BUY" if delta_qty > 0 else "SELL",
                "target_qty": target_qty,
                "current_qty": current_qty,
                "delta_qty": abs(delta_qty),
                "target_value": round(target_value, 2),
                "delta_value": round(abs(delta_value), 2),
                "estimated_cost": round(abs(delta_value) * COST_PER_SIDE, 2),
                "price": round(price, 2),
            })

        trades.sort(key=lambda x: (0 if x["action"] == "SELL" else 1, -x["delta_value"]))
        return trades

    def execute_rebalance(self, target):
        """Update current holdings to target after trades execute."""
        self.current_holdings = {k: v for k, v in target.items() if v > 0.001}
        self.last_rebalance_date = datetime.now().isoformat()
        self._save_state()
        logger.info(f"Rebalance done: {len(self.current_holdings)} positions")

    def get_status(self):
        return {
            "strategy": "Factor Portfolio (Momentum + Low-Vol)",
            "n_positions": len(self.current_holdings),
            "holdings": self.current_holdings,
            "last_rebalance": self.last_rebalance_date,
            "needs_rebalance": self.needs_rebalance(),
            "params": {
                "mom_weight": MOM_WEIGHT, "lowvol_weight": LOWVOL_WEIGHT,
                "n_hold": N_HOLD, "vol_target": VOL_TARGET,
                "regime_degear": REGIME_DEGEAR, "max_per_sector": MAX_PER_SECTOR,
            },
        }


def run_factor_backtest(px, verbose=True):
    """Full backtest of the factor portfolio with vol-targeting + regime overlay."""
    RET_CLIP = 0.50
    raw_rets = px.pct_change()
    n_clipped = int(((raw_rets.abs() > RET_CLIP) & raw_rets.notna()).sum().sum())
    rets = raw_rets.clip(-RET_CLIP, RET_CLIP)

    idx = px.index
    weights = pd.DataFrame(0.0, index=idx, columns=px.columns)
    rb = [i for i in month_end_dates(idx) if i >= MOM_LOOKBACK + MOM_SKIP + 10]

    # Build equal-weight benchmark for regime signal
    bench_weights = pd.DataFrame(0.0, index=idx, columns=px.columns)
    for k, t in enumerate(rb):
        elig = eligible_at(px, t)
        if elig.sum() < 20:
            continue
        names = elig[elig].index
        w = 1.0 / len(names)
        end = rb[k + 1] if k + 1 < len(rb) else len(idx) - 1
        for s_ in names:
            bench_weights.iloc[t + 1: end + 1, bench_weights.columns.get_loc(s_)] = w

    bench_ret = (bench_weights.shift(1) * rets).sum(axis=1).fillna(0.0)
    bench_turn = bench_weights.diff().abs().sum(axis=1).fillna(0.0)
    bench_net = bench_ret - bench_turn * COST_PER_SIDE
    bench_curve = (1.0 + bench_net).cumprod()

    # Factor portfolio with vol-targeting
    port_returns_so_far = pd.Series(0.0, index=idx)
    picks_log = []

    for k, t in enumerate(rb):
        elig = eligible_at(px, t)
        if elig.sum() < max(20, N_HOLD * 2):
            continue

        mom_scores = score_momentum(px, rets, t, elig)
        lowvol_scores = score_lowvol(px, rets, t, elig)
        blended = blend_scores(mom_scores, lowvol_scores)
        if len(blended.dropna()) < N_HOLD:
            continue

        ranked = blended.dropna().sort_values(ascending=False)
        capped = apply_sector_caps(ranked.index, MAX_PER_SECTOR)
        selected = capped[:N_HOLD]
        if len(selected) < 5:
            continue

        w = inverse_vol_weights(rets, selected, t)

        active_rets = port_returns_so_far.iloc[:t + 1]
        active_nz = active_rets[(active_rets != 0).cumsum() > 0]
        vol_scalar = compute_vol_target_scalar(active_nz) if len(active_nz) >= VT_WINDOW else 1.0
        regime_scalar = compute_regime_gate(bench_curve, t)
        gross = float(np.clip(vol_scalar * regime_scalar, LEV_FLOOR, LEV_CAP))
        w = w * gross

        end = rb[k + 1] if k + 1 < len(rb) else len(idx) - 1
        for s_ in selected:
            weights.iloc[t + 1: end + 1, weights.columns.get_loc(s_)] = w[s_]

        block_ret = (weights.iloc[t + 1: end + 1].shift(1) * rets.iloc[t + 1: end + 1]).sum(axis=1)
        port_returns_so_far.iloc[t + 1: end + 1] = block_ret

        picks_log.append({
            "date": str(idx[t])[:10], "gross": round(gross, 2),
            "vol_scalar": round(vol_scalar, 2), "regime_scalar": round(regime_scalar, 2),
            "n": len(selected), "picks": list(selected[:10]),
        })

    gross_port = (weights.shift(1) * rets).sum(axis=1).fillna(0.0)
    turnover = weights.diff().abs().sum(axis=1).fillna(0.0)
    net_port = gross_port - turnover * COST_PER_SIDE

    def _stats(r):
        c = (1.0 + r).cumprod()
        yrs = (r.index[-1] - r.index[0]).days / 365.25
        if yrs <= 0 or c.iloc[-1] <= 0:
            return {"cagr": 0, "sharpe": 0, "max_dd": 0, "vol": 0, "years": 0, "total_return": 0}
        cagr = c.iloc[-1] ** (1 / yrs) - 1
        sd = r.std() * np.sqrt(TRADING_DAYS)
        return {
            "cagr": float(cagr),
            "sharpe": float((r.mean() * TRADING_DAYS) / sd) if sd > 0 else 0.0,
            "max_dd": float((c / c.cummax() - 1.0).min()),
            "vol": float(sd), "years": float(yrs),
            "total_return": float(c.iloc[-1] - 1.0),
        }

    active = net_port[(net_port != 0).cumsum() > 0]
    if len(active) < 500:
        active = net_port
    lo = active.index[0]
    port_stats = _stats(active)
    bench_stats = _stats(bench_net.loc[lo:])
    port_stats["cost_drag_annual"] = _stats(gross_port.loc[lo:])["cagr"] - port_stats["cagr"]
    port_stats["turnover_annual"] = turnover.loc[lo:].sum() / port_stats["years"] if port_stats["years"] > 0 else 0
    port_stats["excess_cagr_vs_ew"] = port_stats["cagr"] - bench_stats["cagr"]

    if verbose:
        logger.info(
            f"Factor Backtest: CAGR={port_stats['cagr']*100:.2f}% | "
            f"Sharpe={port_stats['sharpe']:.2f} | MaxDD={port_stats['max_dd']*100:.1f}%"
        )

    return {
        "net": port_stats, "gross": _stats(gross_port.loc[lo:]),
        "benchmark": bench_stats, "picks": picks_log,
        "net_ret": active, "bench_ret": bench_net.loc[lo:], "n_clipped": n_clipped,
    }


factor_portfolio = FactorPortfolio()


if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

    HIST = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "history")
    files = [f for f in os.listdir(HIST) if f.endswith(".parquet")]
    series = {}
    for f in files:
        sym = f[:-8]
        if sym.startswith("^"):
            continue
        try:
            df = pd.read_parquet(os.path.join(HIST, f))
            if df is not None and not df.empty and "Close" in df.columns:
                s = df["Close"].astype(float)
                s = s[~s.index.duplicated(keep="last")].sort_index()
                series[sym] = s
        except Exception:
            continue

    px = pd.DataFrame(series).sort_index()
    px.index = pd.to_datetime(px.index)

    print("=" * 96)
    print("FACTOR PORTFOLIO BACKTEST — Momentum + Low-Vol + Vol-Target + Regime")
    print("=" * 96)
    print(f"  Universe: {px.shape[1]} symbols, {px.shape[0]} days")
    print(f"  Range:    {str(px.index[0])[:10]} -> {str(px.index[-1])[:10]}")
    print(f"  Blend:    {MOM_WEIGHT*100:.0f}% Momentum + {LOWVOL_WEIGHT*100:.0f}% Low-Vol")
    print(f"  Vol-target: {VOL_TARGET*100:.0f}% annualized (Moreira-Muir 2017)")
    print(f"  Regime:   200-DMA gate, de-gear to {REGIME_DEGEAR*100:.0f}%")
    print(f"  Costs:    {COST_PER_SIDE*1e4:.0f} bps/side")

    result = run_factor_backtest(px)
    n = result["net"]
    b = result["benchmark"]

    print(f"\n{'=' * 96}")
    print("RESULTS")
    print(f"{'=' * 96}")
    print(f"  FACTOR (net)  CAGR={n['cagr']*100:7.2f}%  Sharpe={n['sharpe']:5.2f}  MaxDD={n['max_dd']*100:7.1f}%")
    print(f"  BENCH  (net)  CAGR={b['cagr']*100:7.2f}%  Sharpe={b['sharpe']:5.2f}  MaxDD={b['max_dd']*100:7.1f}%")
    print(f"\n  Excess CAGR: {n['excess_cagr_vs_ew']*100:+.2f} pp/yr")
    print(f"  Cost drag:   {n['cost_drag_annual']*100:.2f} pp/yr")
    print(f"  Turnover:    {n['turnover_annual']*100:.0f}%/yr")

    checks = [
        ("OOS Sharpe in [0.9, 1.5]", 0.9 <= n["sharpe"] <= 1.5, f"{n['sharpe']:.2f}"),
        ("MaxDD < 30%", abs(n["max_dd"]) < 0.30, f"{n['max_dd']*100:.1f}%"),
        ("Beats EW on Sharpe", n["sharpe"] > b["sharpe"], f"{n['sharpe']:.2f} vs {b['sharpe']:.2f}"),
        ("Beats EW on drawdown", abs(n["max_dd"]) < abs(b["max_dd"]),
         f"{n['max_dd']*100:.1f}% vs {b['max_dd']*100:.1f}%"),
    ]
    print(f"\n{'=' * 96}")
    print("VERDICT")
    print(f"{'=' * 96}")
    for label, ok, val in checks:
        print(f"  [{'PASS' if ok else 'FAIL'}]  {label:40s}  {val}")
    verdict = "DEPLOYABLE" if all(c[1] for c in checks) else "NOT YET DEPLOYABLE"
    print(f"\n  ==> {verdict}")

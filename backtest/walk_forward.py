"""
ProfitMax v6 — Walk-Forward Analysis Engine
=============================================
Splits historical data into rolling train/test windows.
Reports ONLY out-of-sample performance to reveal true strategy robustness.

How it works:
  Window 1: Train 2019-2021 → Test Jan-Jun 2022
  Window 2: Train 2019-Jun2022 → Test Jul-Dec 2022
  Window 3: Train 2019-2022 → Test Jan-Jun 2023
  ... and so on

Walk-Forward Efficiency (WFE) = OOS performance / IS performance
  WFE > 0.50 = likely robust
  WFE 0.30-0.50 = needs monitoring
  WFE < 0.30 = likely overfitted → KILL
"""
import numpy as np
import pandas as pd
from dataclasses import dataclass, field
from typing import List, Dict, Callable, Optional, Tuple
from loguru import logger
from backtest.engine import run_backtest, BacktestResult


@dataclass
class WFAWindow:
    """Results from a single walk-forward window."""
    window_id: int
    train_start: str
    train_end: str
    test_start: str
    test_end: str
    is_cagr: float = 0.0
    oos_cagr: float = 0.0
    is_sharpe: float = 0.0
    oos_sharpe: float = 0.0
    is_max_dd: float = 0.0
    oos_max_dd: float = 0.0
    is_win_rate: float = 0.0
    oos_win_rate: float = 0.0
    is_profit_factor: float = 0.0
    oos_profit_factor: float = 0.0
    oos_trades: int = 0
    is_trades: int = 0


@dataclass
class WFAResult:
    """Aggregated walk-forward analysis result for a strategy."""
    strategy_name: str
    strategy_code: str
    symbol: str
    n_windows: int = 0
    windows: List[WFAWindow] = field(default_factory=list)

    # Aggregated OOS metrics (what matters)
    oos_cagr_mean: float = 0.0
    oos_cagr_std: float = 0.0
    oos_sharpe_mean: float = 0.0
    oos_max_dd_mean: float = 0.0
    oos_win_rate_mean: float = 0.0
    oos_profit_factor_mean: float = 0.0
    oos_total_trades: int = 0

    # Walk-Forward Efficiency
    wfe_cagr: float = 0.0       # OOS CAGR / IS CAGR
    wfe_sharpe: float = 0.0     # OOS Sharpe / IS Sharpe

    # Verdict
    verdict: str = "UNKNOWN"    # KEEP, MONITOR, or KILL
    verdict_reason: str = ""


def _compute_metrics(result: BacktestResult, years: float) -> dict:
    """Extract core metrics from a backtest result."""
    trades = result.trades
    if not trades or years <= 0:
        return {
            "cagr": 0.0, "sharpe": 0.0, "max_dd": 0.0,
            "win_rate": 0.0, "profit_factor": 0.0, "n_trades": 0,
        }

    wins = [t for t in trades if t.pnl > 0]
    losses = [t for t in trades if t.pnl <= 0]
    gross_wins = sum(t.pnl for t in wins) if wins else 0
    gross_losses = abs(sum(t.pnl for t in losses)) if losses else 0.001

    # CAGR from equity curve
    if result.equity_curve is not None and len(result.equity_curve) > 1:
        start_eq = result.equity_curve.iloc[0]
        end_eq = result.equity_curve.iloc[-1]
        if start_eq > 0 and end_eq > 0:
            cagr = (end_eq / start_eq) ** (1 / max(years, 0.1)) - 1
        else:
            cagr = 0.0
    else:
        cagr = 0.0

    # Sharpe from the EQUITY CURVE (daily returns) — NOT per-trade pnl_pct.
    # The old per-trade formula divided mean by the std of trade returns; when
    # SL/TP make most trades exit at the same fixed % the std collapses to ~0 and
    # the ratio explodes to millions (observed: 1.1e7). engine.calculate_metrics
    # already computes the correct annualized daily-return Sharpe on this exact
    # equity curve, so reuse it rather than recomputing a degenerate statistic.
    sharpe = float(result.metrics.get("sharpe", 0.0)) if result.metrics else 0.0

    # Max drawdown
    if result.equity_curve is not None and len(result.equity_curve) > 1:
        eq = result.equity_curve.values
        peak = np.maximum.accumulate(eq)
        dd = (eq - peak) / np.where(peak > 0, peak, 1)
        max_dd = float(dd.min()) * 100
    else:
        max_dd = 0.0

    return {
        "cagr": round(cagr * 100, 2),
        "sharpe": round(sharpe, 2),
        "max_dd": round(max_dd, 2),
        "win_rate": round(len(wins) / len(trades) * 100, 1) if trades else 0,
        "profit_factor": round(gross_wins / gross_losses, 2) if gross_losses > 0 else 0,
        "n_trades": len(trades),
    }


def run_walk_forward(
    df: pd.DataFrame,
    generate_signals_fn: Callable,
    strategy_name: str = "",
    strategy_code: str = "",
    symbol: str = "",
    direction: str = "long",
    sl_pct: float = 0.02,
    tp_pct: float = 0.04,
    initial_capital: float = 100000.0,
    train_months: int = 24,
    test_months: int = 6,
    step_months: int = 3,
    fee_segment: str = "intraday",
) -> WFAResult:
    """
    Run walk-forward analysis on a single strategy/symbol combination.

    Args:
        df: Full historical DataFrame with OHLC data (DatetimeIndex).
        generate_signals_fn: Callable(df) -> (entries: Series, exits: Series)
        strategy_name: Strategy name for reporting.
        strategy_code: Strategy code.
        symbol: Stock symbol.
        direction: 'long' or 'short'.
        sl_pct: Stop loss percentage.
        tp_pct: Take profit percentage.
        initial_capital: Starting capital.
        train_months: Minimum training window in months.
        test_months: Out-of-sample test window in months.
        step_months: How far to slide each iteration.
        fee_segment: 'intraday' or 'delivery'.

    Returns:
        WFAResult with per-window and aggregated metrics.
    """
    if len(df) < 100:
        logger.warning(f"WFA: Insufficient data for {strategy_name} on {symbol} ({len(df)} bars)")
        return WFAResult(
            strategy_name=strategy_name,
            strategy_code=strategy_code,
            symbol=symbol,
            verdict="SKIP",
            verdict_reason="Insufficient data (< 100 bars)",
        )

    # Ensure DatetimeIndex
    if not isinstance(df.index, pd.DatetimeIndex):
        df.index = pd.to_datetime(df.index)

    data_start = df.index[0]
    data_end = df.index[-1]
    total_months = (data_end.year - data_start.year) * 12 + (data_end.month - data_start.month)

    if total_months < train_months + test_months:
        logger.warning(f"WFA: Not enough history for {strategy_name} ({total_months}mo < {train_months + test_months}mo needed)")
        return WFAResult(
            strategy_name=strategy_name,
            strategy_code=strategy_code,
            symbol=symbol,
            verdict="SKIP",
            verdict_reason=f"Need {train_months + test_months}mo, have {total_months}mo",
        )

    windows = []
    window_id = 0

    # Slide through data
    train_start = data_start
    current_offset = train_months

    while True:
        train_end_date = data_start + pd.DateOffset(months=current_offset)
        test_start_date = train_end_date
        test_end_date = test_start_date + pd.DateOffset(months=test_months)

        if test_end_date > data_end:
            test_end_date = data_end
            if (test_end_date - test_start_date).days < 30:
                break

        # Slice data
        train_df = df[train_start:train_end_date].copy()
        test_df = df[test_start_date:test_end_date].copy()

        if len(train_df) < 50 or len(test_df) < 10:
            current_offset += step_months
            continue

        try:
            # Generate signals on TRAIN and TEST data independently
            train_entries, train_exits = generate_signals_fn(train_df)
            test_entries, test_exits = generate_signals_fn(test_df)

            # Run backtest on train (IS)
            is_result = run_backtest(
                train_df, train_entries, train_exits,
                strategy_name=strategy_name, symbol=symbol,
                direction=direction, sl_pct=sl_pct, tp_pct=tp_pct,
                initial_capital=initial_capital, fee_segment=fee_segment,
            )

            # Run backtest on test (OOS)
            oos_result = run_backtest(
                test_df, test_entries, test_exits,
                strategy_name=strategy_name, symbol=symbol,
                direction=direction, sl_pct=sl_pct, tp_pct=tp_pct,
                initial_capital=initial_capital, fee_segment=fee_segment,
            )

            train_years = len(train_df) / 252
            test_years = len(test_df) / 252

            is_metrics = _compute_metrics(is_result, train_years)
            oos_metrics = _compute_metrics(oos_result, test_years)

            window = WFAWindow(
                window_id=window_id,
                train_start=str(train_start.date()),
                train_end=str(train_end_date.date()),
                test_start=str(test_start_date.date()),
                test_end=str(test_end_date.date()),
                is_cagr=is_metrics["cagr"],
                oos_cagr=oos_metrics["cagr"],
                is_sharpe=is_metrics["sharpe"],
                oos_sharpe=oos_metrics["sharpe"],
                is_max_dd=is_metrics["max_dd"],
                oos_max_dd=oos_metrics["max_dd"],
                is_win_rate=is_metrics["win_rate"],
                oos_win_rate=oos_metrics["win_rate"],
                is_profit_factor=is_metrics["profit_factor"],
                oos_profit_factor=oos_metrics["profit_factor"],
                is_trades=is_metrics["n_trades"],
                oos_trades=oos_metrics["n_trades"],
            )
            windows.append(window)
            window_id += 1

            logger.info(
                f"WFA Window {window_id}: {strategy_name} on {symbol} | "
                f"IS CAGR: {is_metrics['cagr']:.1f}% -> OOS CAGR: {oos_metrics['cagr']:.1f}% | "
                f"OOS trades: {oos_metrics['n_trades']}"
            )

        except Exception as e:
            logger.warning(f"WFA Window {window_id} failed for {strategy_name}/{symbol}: {e}")

        current_offset += step_months
        if current_offset + test_months > total_months + step_months:
            break

    # Aggregate results
    result = WFAResult(
        strategy_name=strategy_name,
        strategy_code=strategy_code,
        symbol=symbol,
        n_windows=len(windows),
        windows=windows,
    )

    if windows:
        oos_cagrs = [w.oos_cagr for w in windows]
        is_cagrs = [w.is_cagr for w in windows]
        oos_sharpes = [w.oos_sharpe for w in windows]
        is_sharpes = [w.is_sharpe for w in windows]

        result.oos_cagr_mean = round(np.mean(oos_cagrs), 2)
        result.oos_cagr_std = round(np.std(oos_cagrs), 2)
        result.oos_sharpe_mean = round(np.mean(oos_sharpes), 2)
        result.oos_max_dd_mean = round(np.mean([w.oos_max_dd for w in windows]), 2)
        result.oos_win_rate_mean = round(np.mean([w.oos_win_rate for w in windows]), 1)
        result.oos_profit_factor_mean = round(np.mean([w.oos_profit_factor for w in windows]), 2)
        result.oos_total_trades = sum(w.oos_trades for w in windows)

        # Walk-Forward Efficiency
        is_cagr_mean = np.mean(is_cagrs) if is_cagrs else 0.001
        is_sharpe_mean = np.mean(is_sharpes) if is_sharpes else 0.001
        result.wfe_cagr = round(result.oos_cagr_mean / is_cagr_mean, 2) if abs(is_cagr_mean) > 0.01 else 0
        result.wfe_sharpe = round(result.oos_sharpe_mean / is_sharpe_mean, 2) if abs(is_sharpe_mean) > 0.01 else 0

        # Verdict based on OOS metrics
        result.verdict, result.verdict_reason = _compute_verdict(result)

    else:
        result.verdict = "SKIP"
        result.verdict_reason = "No valid walk-forward windows generated"

    return result


def _compute_verdict(result: WFAResult) -> Tuple[str, str]:
    """
    Determine strategy verdict based on OOS walk-forward metrics.

    KEEP:    OOS CAGR > 8% AND WFE > 0.40 AND OOS Sharpe > 0.5
    MONITOR: Mixed signals — some metrics pass, others borderline
    KILL:    OOS CAGR < 5% OR WFE < 0.25 OR OOS trades < 20
    """
    reasons = []

    # Minimum trade count
    if result.oos_total_trades < 20:
        return "KILL", f"Insufficient OOS trades ({result.oos_total_trades} < 20 minimum)"

    # CAGR check
    if result.oos_cagr_mean > 8:
        reasons.append(f"OOS CAGR {result.oos_cagr_mean:.1f}% pass")
    elif result.oos_cagr_mean > 5:
        reasons.append(f"OOS CAGR {result.oos_cagr_mean:.1f}% borderline")
    else:
        return "KILL", f"OOS CAGR too low ({result.oos_cagr_mean:.1f}% < 5%)"

    # WFE check
    if result.wfe_cagr > 0.40:
        reasons.append(f"WFE {result.wfe_cagr:.2f} pass")
    elif result.wfe_cagr > 0.25:
        reasons.append(f"WFE {result.wfe_cagr:.2f} borderline")
    else:
        return "KILL", f"Walk-Forward Efficiency too low ({result.wfe_cagr:.2f} < 0.25 -- likely overfitted)"

    # Sharpe check
    if result.oos_sharpe_mean > 0.5:
        reasons.append(f"OOS Sharpe {result.oos_sharpe_mean:.2f} pass")
    else:
        reasons.append(f"OOS Sharpe {result.oos_sharpe_mean:.2f} borderline")

    # Drawdown check
    if result.oos_max_dd_mean < -20:
        reasons.append(f"OOS DD {result.oos_max_dd_mean:.1f}% warning")

    # CAGR stability check
    if result.oos_cagr_std > abs(result.oos_cagr_mean):
        return "KILL", f"OOS CAGR unstable (std {result.oos_cagr_std:.1f}% > mean {result.oos_cagr_mean:.1f}%)"

    # Count passes
    passes = sum(1 for r in reasons if "pass" in r)

    if passes >= 2 and result.oos_cagr_mean > 8:
        return "KEEP", " | ".join(reasons)
    elif passes >= 1:
        return "MONITOR", " | ".join(reasons)
    else:
        return "KILL", " | ".join(reasons)


def run_wfa_all_strategies(
    data_dict: Dict[str, pd.DataFrame],
    strategies: list,
    initial_capital: float = 100000.0,
    train_months: int = 24,
    test_months: int = 6,
    step_months: int = 3,
) -> Dict[str, WFAResult]:
    """
    Run walk-forward analysis on all strategies across all symbols.

    Args:
        data_dict: {symbol: DataFrame} with OHLC data.
        strategies: List of strategy instances (must have generate_signals method).
        initial_capital: Starting capital per strategy.
        train_months: Training window.
        test_months: Test window.
        step_months: Step size.

    Returns:
        {strategy_code: WFAResult} aggregated across all symbols.
    """
    results = {}

    for strat in strategies:
        strat_code = getattr(strat, 'code', strat.name)
        all_windows = []

        for symbol, df in data_dict.items():
            if len(df) < 100:
                continue

            try:
                wfa_result = run_walk_forward(
                    df=df,
                    generate_signals_fn=strat.generate_signals,
                    strategy_name=strat.name,
                    strategy_code=strat_code,
                    symbol=symbol,
                    direction=getattr(strat, 'direction', 'long'),
                    sl_pct=getattr(strat, 'sl_pct', 0.02),
                    tp_pct=getattr(strat, 'tp_pct', 0.04),
                    initial_capital=initial_capital,
                    train_months=train_months,
                    test_months=test_months,
                    step_months=step_months,
                )
                all_windows.extend(wfa_result.windows)
            except Exception as e:
                logger.warning(f"WFA failed for {strat.name} on {symbol}: {e}")

        # Aggregate across symbols
        if all_windows:
            agg = WFAResult(
                strategy_name=strat.name,
                strategy_code=strat_code,
                symbol="ALL",
                n_windows=len(all_windows),
                windows=all_windows,
                oos_cagr_mean=round(np.mean([w.oos_cagr for w in all_windows]), 2),
                oos_cagr_std=round(np.std([w.oos_cagr for w in all_windows]), 2),
                oos_sharpe_mean=round(np.mean([w.oos_sharpe for w in all_windows]), 2),
                oos_max_dd_mean=round(np.mean([w.oos_max_dd for w in all_windows]), 2),
                oos_win_rate_mean=round(np.mean([w.oos_win_rate for w in all_windows]), 1),
                oos_profit_factor_mean=round(np.mean([w.oos_profit_factor for w in all_windows]), 2),
                oos_total_trades=sum(w.oos_trades for w in all_windows),
            )

            is_cagr_mean = np.mean([w.is_cagr for w in all_windows])
            is_sharpe_mean = np.mean([w.is_sharpe for w in all_windows])
            agg.wfe_cagr = round(agg.oos_cagr_mean / is_cagr_mean, 2) if abs(is_cagr_mean) > 0.01 else 0
            agg.wfe_sharpe = round(agg.oos_sharpe_mean / is_sharpe_mean, 2) if abs(is_sharpe_mean) > 0.01 else 0

            agg.verdict, agg.verdict_reason = _compute_verdict(agg)
            results[strat_code] = agg

            logger.info(
                f"WFA Complete: {strat.name} ({strat_code}) | "
                f"OOS CAGR: {agg.oos_cagr_mean:.1f}% +/- {agg.oos_cagr_std:.1f}% | "
                f"WFE: {agg.wfe_cagr:.2f} | "
                f"Verdict: {agg.verdict} -- {agg.verdict_reason}"
            )
        else:
            results[strat_code] = WFAResult(
                strategy_name=strat.name,
                strategy_code=strat_code,
                symbol="ALL",
                verdict="SKIP",
                verdict_reason="No valid walk-forward data",
            )

    return results

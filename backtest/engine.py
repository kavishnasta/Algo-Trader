"""
ProfitMax Research — Backtest Engine
Custom vectorized backtester. No external backtest library needed.
Supports: SL/TP, Zerodha fees, trade logging, all standard metrics.
"""
import pandas as pd
import numpy as np
from dataclasses import dataclass, field
from backtest.india_fees import calculate_total_fees, get_slippage


@dataclass
class Trade:
    entry_date: pd.Timestamp
    exit_date: pd.Timestamp
    entry_price: float
    exit_price: float
    direction: str  # 'long' or 'short'
    exit_reason: str  # 'signal', 'sl', 'tp'
    pnl: float = 0.0
    pnl_pct: float = 0.0
    fees: float = 0.0
    bars_held: int = 0


@dataclass
class BacktestResult:
    strategy_name: str
    symbol: str
    trades: list = field(default_factory=list)
    equity_curve: pd.Series = None
    metrics: dict = field(default_factory=dict)


def run_backtest(
    df: pd.DataFrame,
    entries: pd.Series,
    exits: pd.Series,
    strategy_name: str = "",
    symbol: str = "",
    direction: str = "long",
    sl_pct: float = 0.02,
    tp_pct: float = 0.04,
    initial_capital: float = 100000.0,
    position_size_pct: float = 1.0,
    fee_segment: str = "intraday"
) -> BacktestResult:
    """
    Runs a complete backtest on a single stock.

    Args:
        df: DataFrame with OHLC data.
        entries: Boolean Series — True where entry signal fires.
        exits: Boolean Series — True where exit signal fires.
        strategy_name: Name for reporting.
        symbol: Stock symbol.
        direction: 'long' or 'short'.
        sl_pct: Stop-loss percentage (e.g., 0.02 = 2%).
        tp_pct: Take-profit percentage (e.g., 0.04 = 4%).
        initial_capital: Starting capital.
        position_size_pct: Fraction of capital per trade.
        fee_segment: 'intraday' or 'delivery'.

    Returns:
        BacktestResult with trades, equity curve, and metrics.
    """
    close = df["Close"].values
    high = df["High"].values
    low = df["Low"].values
    dates = df.index
    entries_arr = entries.values.astype(bool)
    exits_arr = exits.values.astype(bool)

    trades = []
    capital = initial_capital
    equity = np.full(len(close), initial_capital, dtype=float)
    position = None

    for i in range(1, len(close)):
        equity[i] = capital

        if position is not None:
            entry_px = position["entry_price"]

            # When sl_pct/tp_pct = 0, strategy manages its own exits
            # Engine only applies SL/TP when they are explicitly set > 0
            hit_sl = False
            hit_tp = False

            if sl_pct > 0:
                if direction == "long":
                    sl_price = entry_px * (1 - sl_pct)
                    hit_sl = low[i] <= sl_price
                else:
                    sl_price = entry_px * (1 + sl_pct)
                    hit_sl = high[i] >= sl_price

            if tp_pct > 0:
                if direction == "long":
                    tp_price = entry_px * (1 + tp_pct)
                    hit_tp = high[i] >= tp_price
                else:
                    tp_price = entry_px * (1 - tp_pct)
                    hit_tp = low[i] <= tp_price

            exit_reason = None
            exit_price = 0.0

            if hit_sl:
                # Realistic gap fill: if price gapped past SL, fill at actual low/high
                # (not the theoretical SL level which may never have been touched)
                if direction == "long":
                    exit_price = min(sl_price, low[i])   # Gapped below SL → worse fill
                else:
                    exit_price = max(sl_price, high[i])   # Gapped above SL → worse fill
                exit_reason = "sl"
            elif hit_tp:
                # TP fills capped at realistic bar extremes
                if direction == "long":
                    exit_price = min(tp_price, high[i])   # Can't fill above actual high
                else:
                    exit_price = max(tp_price, low[i])     # Can't fill below actual low
                exit_reason = "tp"
            elif exits_arr[i]:
                exit_price = close[i]
                exit_reason = "signal"
            elif i == len(close) - 1:
                exit_price = close[i]
                exit_reason = "end"

            if exit_reason:
                qty = position["qty"]
                
                # Apply slippage on exit
                exit_value = exit_price * qty
                slip_pct = get_slippage(symbol, exit_value)
                slip = exit_price * slip_pct
                exit_price = exit_price - slip if direction == 'long' else exit_price + slip

                if direction == "long":
                    gross_pnl = (exit_price - entry_px) * qty
                else:
                    gross_pnl = (entry_px - exit_price) * qty

                fees = calculate_total_fees(entry_px, exit_price, qty, fee_segment)
                net_pnl = gross_pnl - fees

                trade = Trade(
                    entry_date=position["entry_date"],
                    exit_date=dates[i],
                    entry_price=entry_px,
                    exit_price=exit_price,
                    direction=direction,
                    exit_reason=exit_reason,
                    pnl=net_pnl,
                    pnl_pct=net_pnl / (entry_px * qty) * 100,
                    fees=fees,
                    bars_held=i - position["entry_bar"]
                )
                trades.append(trade)
                capital += net_pnl
                equity[i] = capital
                position = None

        elif entries_arr[i] and position is None:
            trade_capital = capital * position_size_pct
            qty = int(trade_capital / close[i])
            if qty > 0:
                # Apply slippage to entry price
                slip_pct = get_slippage(symbol, trade_capital)
                slip = close[i] * slip_pct
                entry_px = close[i] + slip if direction == 'long' else close[i] - slip
                position = {
                    "entry_price": entry_px,
                    "entry_date": dates[i],
                    "entry_bar": i,
                    "qty": qty
                }

    equity_series = pd.Series(equity, index=dates)
    result = BacktestResult(
        strategy_name=strategy_name,
        symbol=symbol,
        trades=trades,
        equity_curve=equity_series,
        metrics=calculate_metrics(trades, equity_series, initial_capital)
    )
    return result


def calculate_metrics(trades: list, equity: pd.Series, initial_capital: float) -> dict:
    """Calculates all performance metrics from trade list — professional grade."""
    empty_metrics = {
        "total_trades": 0, "win_rate": 0, "avg_pnl": 0,
        "sharpe": 0, "sortino": 0, "calmar": 0, "cagr": 0,
        "max_drawdown": 0, "profit_factor": 0,
        "avg_win": 0, "avg_loss": 0, "payoff_ratio": 0,
        "total_return_pct": 0, "avg_bars_held": 0,
        "max_consecutive_losses": 0, "max_consecutive_wins": 0,
        "recovery_factor": 0, "expectancy": 0,
        "sl_exits": 0, "tp_exits": 0, "signal_exits": 0,
        "total_fees": 0, "monthly_returns": {},
    }
    if not trades:
        return empty_metrics

    pnls = [t.pnl for t in trades]
    pnl_pcts = [t.pnl_pct for t in trades]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p <= 0]

    win_rate = len(wins) / len(pnls) * 100 if pnls else 0
    loss_rate = 100 - win_rate
    avg_win = np.mean(wins) if wins else 0
    avg_loss = abs(np.mean(losses)) if losses else 0.001
    payoff = avg_win / avg_loss if avg_loss > 0 else 0

    # ── Sharpe ratio (annualized from daily returns) ──
    returns = equity.pct_change().dropna()
    sharpe = (returns.mean() / returns.std()) * np.sqrt(252) if returns.std() > 0 else 0

    # ── Sortino ratio (only penalizes downside volatility) ──
    downside = returns[returns < 0]
    downside_std = downside.std() if len(downside) > 0 else 0
    sortino = (returns.mean() / downside_std) * np.sqrt(252) if downside_std > 0 else 0

    # ── Max drawdown ──
    peak = equity.expanding().max()
    dd = (equity - peak) / peak
    max_dd = dd.min() * 100
    max_dd_abs = abs(max_dd)

    # ── CAGR (Compound Annual Growth Rate) ──
    trading_days = len(equity)
    final_equity = equity.iloc[-1]
    total_return = (final_equity - initial_capital) / initial_capital * 100
    cagr = 0.0
    if trading_days > 0 and final_equity > 0:
        years = trading_days / 252
        if years > 0:
            cagr = ((final_equity / initial_capital) ** (1 / years) - 1) * 100

    # ── Calmar ratio (CAGR / Max Drawdown) ──
    calmar = abs(cagr / max_dd) if max_dd != 0 else 0

    # ── Profit factor ──
    gross_profit = sum(wins) if wins else 0
    gross_loss = abs(sum(losses)) if losses else 0
    profit_factor = gross_profit / gross_loss if gross_loss > 0 else (99.9 if gross_profit > 0 else 0)

    # ── Expectancy (expected ₹ per trade) ──
    expectancy = (win_rate / 100 * avg_win) - (loss_rate / 100 * avg_loss)

    # ── Recovery factor (net profit / max drawdown) ──
    net_profit = final_equity - initial_capital
    max_dd_value = abs(dd.min() * peak.max()) if peak.max() > 0 else 1
    recovery_factor = net_profit / max_dd_value if max_dd_value > 0 else 0

    # ── Max consecutive wins/losses ──
    max_consec_wins = 0
    max_consec_losses = 0
    current_wins = 0
    current_losses = 0
    for p in pnls:
        if p > 0:
            current_wins += 1
            current_losses = 0
            max_consec_wins = max(max_consec_wins, current_wins)
        else:
            current_losses += 1
            current_wins = 0
            max_consec_losses = max(max_consec_losses, current_losses)

    # ── Monthly returns breakdown ──
    monthly_returns = {}
    if isinstance(equity.index, pd.DatetimeIndex) and len(equity) > 1:
        monthly_eq = equity.resample('ME').last()
        monthly_ret = monthly_eq.pct_change().dropna()
        for date, ret in monthly_ret.items():
            key = date.strftime("%Y-%m")
            monthly_returns[key] = round(ret * 100, 2)

    return {
        "total_trades": len(trades),
        "win_rate": round(win_rate, 2),
        "avg_pnl": round(np.mean(pnls), 2),
        "avg_win": round(avg_win, 2),
        "avg_loss": round(avg_loss, 2),
        "payoff_ratio": round(payoff, 2),
        "sharpe": round(sharpe, 2),
        "sortino": round(sortino, 2),
        "calmar": round(calmar, 2),
        "cagr": round(cagr, 2),
        "max_drawdown": round(max_dd, 2),
        "profit_factor": round(profit_factor, 2),
        "total_return_pct": round(total_return, 2),
        "expectancy": round(expectancy, 2),
        "recovery_factor": round(recovery_factor, 2),
        "max_consecutive_wins": max_consec_wins,
        "max_consecutive_losses": max_consec_losses,
        "avg_bars_held": round(np.mean([t.bars_held for t in trades]), 1),
        "total_fees": round(sum(t.fees for t in trades), 2),
        "sl_exits": sum(1 for t in trades if t.exit_reason == "sl"),
        "tp_exits": sum(1 for t in trades if t.exit_reason == "tp"),
        "signal_exits": sum(1 for t in trades if t.exit_reason == "signal"),
        "monthly_returns": monthly_returns,
    }

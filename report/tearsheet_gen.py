"""
ProfitMax Research — Report Generator
Generates self-contained HTML tearsheets with embedded charts.
No external dependencies beyond matplotlib.
"""
import os
import io
import base64
from loguru import logger
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates


def fig_to_base64(fig):
    """Converts matplotlib figure to base64 string for HTML embedding."""
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=100, bbox_inches="tight", facecolor="#1a1a2e")
    buf.seek(0)
    b64 = base64.b64encode(buf.read()).decode("utf-8")
    plt.close(fig)
    return b64


def generate_equity_chart(equity: pd.Series, title: str) -> str:
    """Generates an equity curve chart."""
    fig, ax = plt.subplots(figsize=(10, 4))
    fig.patch.set_facecolor("#1a1a2e")
    ax.set_facecolor("#1a1a2e")
    ax.plot(equity.index, equity.values, color="#00d4ff", linewidth=1.5)
    ax.fill_between(equity.index, equity.values, equity.values[0],
                     where=equity.values >= equity.values[0], alpha=0.15, color="#00d4ff")
    ax.fill_between(equity.index, equity.values, equity.values[0],
                     where=equity.values < equity.values[0], alpha=0.15, color="#ff4757")
    ax.set_title(title, color="white", fontsize=12, pad=10)
    ax.tick_params(colors="white")
    ax.spines["bottom"].set_color("#333")
    ax.spines["left"].set_color("#333")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda x, p: f"₹{x:,.0f}"))
    ax.grid(True, alpha=0.1, color="white")
    return fig_to_base64(fig)


def generate_drawdown_chart(equity: pd.Series) -> str:
    """Generates a drawdown chart."""
    peak = equity.expanding().max()
    dd = (equity - peak) / peak * 100
    fig, ax = plt.subplots(figsize=(10, 3))
    fig.patch.set_facecolor("#1a1a2e")
    ax.set_facecolor("#1a1a2e")
    ax.fill_between(dd.index, dd.values, 0, alpha=0.5, color="#ff4757")
    ax.plot(dd.index, dd.values, color="#ff4757", linewidth=0.8)
    ax.set_title("Drawdown", color="white", fontsize=12, pad=10)
    ax.tick_params(colors="white")
    ax.spines["bottom"].set_color("#333")
    ax.spines["left"].set_color("#333")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.set_ylabel("%", color="white")
    ax.grid(True, alpha=0.1, color="white")
    return fig_to_base64(fig)


def generate_trade_pnl_chart(trades: list) -> str:
    """Generates trade PnL distribution histogram."""
    pnls = [t.pnl for t in trades] if trades else [0]
    fig, ax = plt.subplots(figsize=(8, 3))
    fig.patch.set_facecolor("#1a1a2e")
    ax.set_facecolor("#1a1a2e")
    colors = ["#2ed573" if p > 0 else "#ff4757" for p in sorted(pnls)]
    ax.hist(pnls, bins=30, color="#00d4ff", alpha=0.7, edgecolor="#333")
    ax.axvline(0, color="white", linestyle="--", alpha=0.5)
    ax.set_title("Trade P&L Distribution", color="white", fontsize=12, pad=10)
    ax.tick_params(colors="white")
    ax.spines["bottom"].set_color("#333")
    ax.spines["left"].set_color("#333")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(True, alpha=0.1, color="white")
    return fig_to_base64(fig)


def generate_tearsheet_html(strat_result: dict, mc_result: dict = None, wf_result: dict = None) -> str:
    """Generates a full HTML tearsheet for one strategy."""
    name = f"{strat_result['strategy_code']}: {strat_result['strategy_name']}"
    m = strat_result

    # Generate charts from per-stock results
    equity_chart = ""
    dd_chart = ""
    pnl_chart = ""
    per_stock = m.get("per_stock_results", [])
    if per_stock:
        # Use first stock with trades for charts
        for r in per_stock:
            if r.trades and r.equity_curve is not None:
                equity_chart = generate_equity_chart(r.equity_curve, f"{name} — {r.symbol}")
                dd_chart = generate_drawdown_chart(r.equity_curve)
                break
    all_trades = m.get("all_trades", [])
    if all_trades:
        pnl_chart = generate_trade_pnl_chart(all_trades)

    # Monte Carlo section
    mc_html = ""
    if mc_result and "error" not in mc_result:
        mc_html = f"""
        <div class="section">
            <h2>Monte Carlo Simulation ({mc_result.get('n_simulations', 500)} permutations)</h2>
            <table>
                <tr><td>P(Profitable)</td><td class="{'green' if mc_result.get('prob_profitable',0) > 50 else 'red'}">{mc_result.get('prob_profitable',0)}%</td></tr>
                <tr><td>Median Final Equity</td><td>₹{mc_result.get('final_equity_p50',0):,.0f}</td></tr>
                <tr><td>5th Percentile</td><td>₹{mc_result.get('final_equity_p5',0):,.0f}</td></tr>
                <tr><td>95th Percentile</td><td>₹{mc_result.get('final_equity_p95',0):,.0f}</td></tr>
                <tr><td>Worst-case Max DD (95%ile)</td><td>{mc_result.get('max_dd_p95',0):.1f}%</td></tr>
            </table>
        </div>"""

    # Walk-forward section
    wf_html = ""
    if wf_result:
        status = "✓ PASS" if wf_result.get("passed") else "✗ FAIL"
        wf_html = f"""
        <div class="section">
            <h2>Walk-Forward Validation</h2>
            <table>
                <tr><td>WFE (Sharpe)</td><td class="{'green' if wf_result.get('passed') else 'red'}">{wf_result.get('avg_wfe', 0):.3f} {status}</td></tr>
                <tr><td>IS Avg Sharpe</td><td>{wf_result.get('avg_is_sharpe',0):.3f}</td></tr>
                <tr><td>OOS Avg Sharpe</td><td>{wf_result.get('avg_oos_sharpe',0):.3f}</td></tr>
                <tr><td>IS Avg Win Rate</td><td>{wf_result.get('avg_is_win_rate',0):.1f}%</td></tr>
                <tr><td>OOS Avg Win Rate</td><td>{wf_result.get('avg_oos_win_rate',0):.1f}%</td></tr>
                <tr><td>Valid Windows</td><td>{wf_result.get('stocks_tested',0)}</td></tr>
            </table>
        </div>"""

    html = f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8">
<title>{name} — ProfitMax Tearsheet</title>
<style>
    * {{ margin:0; padding:0; box-sizing:border-box; }}
    body {{ font-family:'Segoe UI',sans-serif; background:#0f0f23; color:#e0e0e0; padding:30px; }}
    .header {{ background:linear-gradient(135deg,#1a1a3e,#2d1b69); padding:30px; border-radius:12px; margin-bottom:20px; }}
    .header h1 {{ font-size:24px; color:#00d4ff; }}
    .header .cat {{ color:#888; font-size:14px; margin-top:5px; }}
    .metrics {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:12px; margin-bottom:20px; }}
    .metric {{ background:#1a1a2e; padding:16px; border-radius:8px; border-left:3px solid #00d4ff; }}
    .metric .label {{ font-size:11px; color:#888; text-transform:uppercase; }}
    .metric .value {{ font-size:22px; font-weight:700; margin-top:4px; }}
    .green {{ color:#2ed573; }} .red {{ color:#ff4757; }} .blue {{ color:#00d4ff; }}
    .section {{ background:#1a1a2e; padding:20px; border-radius:8px; margin-bottom:16px; }}
    .section h2 {{ font-size:16px; color:#00d4ff; margin-bottom:12px; }}
    .section img {{ width:100%%; border-radius:6px; }}
    table {{ width:100%%; border-collapse:collapse; }}
    td {{ padding:8px 12px; border-bottom:1px solid #333; }}
    td:first-child {{ color:#888; }} td:last-child {{ text-align:right; font-weight:600; }}
</style></head><body>
<div class="header">
    <h1>{name}</h1>
    <div class="cat">Category: {m.get('category','').upper()} | SL: {m.get('sl_pct',0.02)*100 if isinstance(m.get('sl_pct'), float) else 2}% | TP: {m.get('tp_pct',0.04)*100 if isinstance(m.get('tp_pct'), float) else 4}%</div>
</div>
<div class="metrics">
    <div class="metric"><div class="label">Total Trades</div><div class="value blue">{m.get('total_trades',0)}</div></div>
    <div class="metric"><div class="label">Win Rate</div><div class="value {'green' if m.get('win_rate',0) >= 50 else 'red'}">{m.get('win_rate',0):.1f}%</div></div>
    <div class="metric"><div class="label">Sharpe Ratio</div><div class="value {'green' if m.get('avg_sharpe',0) > 1 else 'red'}">{m.get('avg_sharpe',0):.2f}</div></div>
    <div class="metric"><div class="label">Profit Factor</div><div class="value {'green' if m.get('avg_profit_factor',0) > 1 else 'red'}">{m.get('avg_profit_factor',0):.2f}</div></div>
    <div class="metric"><div class="label">Max Drawdown</div><div class="value red">{m.get('avg_max_dd',0):.2f}%</div></div>
    <div class="metric"><div class="label">Avg Return</div><div class="value {'green' if m.get('avg_return_pct',0) > 0 else 'red'}">{m.get('avg_return_pct',0):.2f}%</div></div>
    <div class="metric"><div class="label">Total Fees</div><div class="value">₹{m.get('total_fees',0):,.0f}</div></div>
    <div class="metric"><div class="label">SL / TP / Signal Exits</div><div class="value">{m.get('sl_exits',0)} / {m.get('tp_exits',0)} / {m.get('signal_exits',0)}</div></div>
</div>
{'<div class="section"><h2>Equity Curve</h2><img src="data:image/png;base64,'+equity_chart+'"></div>' if equity_chart else ''}
{'<div class="section"><h2>Drawdown</h2><img src="data:image/png;base64,'+dd_chart+'"></div>' if dd_chart else ''}
{'<div class="section"><h2>Trade P&L Distribution</h2><img src="data:image/png;base64,'+pnl_chart+'"></div>' if pnl_chart else ''}
{mc_html}
{wf_html}
</body></html>"""
    return html


def generate_all_tearsheets(batch_results, mc_results, wf_results, output_dir):
    """Generates HTML tearsheet for each strategy."""
    os.makedirs(output_dir, exist_ok=True)
    for strat_result in batch_results:
        code = strat_result["strategy_code"]
        mc = mc_results.get(code, {})
        wf = wf_results.get(code, {})
        html = generate_tearsheet_html(strat_result, mc, wf)
        path = os.path.join(output_dir, f"{code}_tearsheet.html")
        with open(path, "w", encoding="utf-8") as f:
            f.write(html)
    logger.info(f'Generated {len(batch_results)} tearsheets in {output_dir}')

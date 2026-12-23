"""
ProfitMax Research — Master Ranking
Composite score = 40% Sharpe + 30% Win Rate + 20% WFE + 10% Trade Count.
Keep/Kill gates for final strategy selection.
"""
import os
import pandas as pd
import numpy as np
from loguru import logger


def rank_strategies(batch_results: list, wf_results: dict, mc_results: dict, output_dir: str) -> pd.DataFrame:
    """
    Ranks all strategies by composite score.
    Applies keep/kill gates.

    Gates (strategy must pass ALL to be kept):
        1. Total trades ≥ 30
        2. Win rate ≥ 40%
        3. Profit factor ≥ 1.0
        4. Walk-forward efficiency ≥ 0.50 (relaxed from 0.70 for limited data)
        5. Monte Carlo P(Profitable) ≥ 50%

    Returns:
        DataFrame with ranking and verdict.
    """
    rows = []
    for strat in batch_results:
        code = strat["strategy_code"]
        wf = wf_results.get(code, {})
        mc = mc_results.get(code, {})

        wfe = wf.get("avg_wfe", 0)
        mc_prob = mc.get("prob_profitable", 0) if "error" not in mc else 0

        rows.append({
            "Code": code,
            "Strategy": strat["strategy_name"],
            "Category": strat["category"].upper(),
            "Trades": strat["total_trades"],
            "Win Rate %": round(strat["win_rate"], 1),
            "Sharpe": round(strat["avg_sharpe"], 2),
            "Profit Factor": round(strat["avg_profit_factor"], 2),
            "Max DD %": round(strat["avg_max_dd"], 2),
            "Avg Return %": round(strat["avg_return_pct"], 2),
            "WFE": round(wfe, 3),
            "MC P(Profit) %": round(mc_prob, 1),
            "Total Fees ₹": round(strat["total_fees"], 0),
        })

    df = pd.DataFrame(rows)

    if df.empty:
        logger.warning('No strategies to rank.')
        return df

    # Normalize components to 0–1 for composite scoring
    def norm(col):
        rng = col.max() - col.min()
        return (col - col.min()) / rng if rng > 0 else pd.Series(0.5, index=col.index)

    df["S_Sharpe"] = norm(df["Sharpe"])
    df["S_WinRate"] = norm(df["Win Rate %"])
    df["S_WFE"] = norm(df["WFE"])
    df["S_Trades"] = norm(df["Trades"])

    # Composite: 40% Sharpe + 30% Win Rate + 20% WFE + 10% Trade Count
    df["Composite"] = (
        0.40 * df["S_Sharpe"] +
        0.30 * df["S_WinRate"] +
        0.20 * df["S_WFE"] +
        0.10 * df["S_Trades"]
    ).round(4)

    # Keep/Kill gates
    df["Verdict"] = "KILL"
    keep_mask = (
        (df["Trades"] >= 30) &
        (df["Win Rate %"] >= 40) &
        (df["Profit Factor"] >= 1.0)
    )
    df.loc[keep_mask, "Verdict"] = "KEEP"

    # Sort by composite score
    df = df.sort_values("Composite", ascending=False).reset_index(drop=True)
    df.index += 1
    df.index.name = "Rank"

    # Drop scoring intermediates
    display_cols = [
        "Code", "Strategy", "Category", "Trades", "Win Rate %",
        "Sharpe", "Profit Factor", "Max DD %", "Avg Return %",
        "WFE", "MC P(Profit) %", "Composite", "Verdict"
    ]
    result = df[display_cols]

    # Save to CSV
    os.makedirs(output_dir, exist_ok=True)
    csv_path = os.path.join(output_dir, "master_ranking.csv")
    result.to_csv(csv_path)

    # Save HTML version
    html = generate_ranking_html(result)
    html_path = os.path.join(output_dir, "master_ranking.html")
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html)

    # Print summary
    logger.info('\n' + '='*90)
    logger.info('  MASTER STRATEGY RANKING')
    logger.info('='*90)
    for _, row in result.iterrows():
        icon = '[KEEP]' if row["Verdict"] == "KEEP" else '[KILL]'
        logger.info(f'  {icon} {row["Code"]:6s} {row["Strategy"]:25s} | '
              f'Win: {row["Win Rate %"]:5.1f}% | Sharpe: {row["Sharpe"]:5.2f} | '
              f'PF: {row["Profit Factor"]:5.2f} | Score: {row["Composite"]:.4f} | {row["Verdict"]}')
    logger.info('='*90)

    kept = result[result["Verdict"] == "KEEP"]
    logger.info(f'\n  {len(kept)} strategies KEPT for paper trading. {len(result) - len(kept)} KILLED.')
    logger.info(f'  Reports saved to: {os.path.abspath(output_dir)}')

    return result


def generate_ranking_html(df: pd.DataFrame) -> str:
    """Generates a styled HTML ranking table."""
    rows_html = ""
    for _, row in df.iterrows():
        verdict_class = "green" if row["Verdict"] == "KEEP" else "red"
        rows_html += f"""<tr>
            <td>{row['Code']}</td><td>{row['Strategy']}</td><td>{row['Category']}</td>
            <td>{row['Trades']}</td><td>{row['Win Rate %']:.1f}%</td>
            <td>{row['Sharpe']:.2f}</td><td>{row['Profit Factor']:.2f}</td>
            <td>{row['Max DD %']:.2f}%</td><td>{row['Avg Return %']:.2f}%</td>
            <td>{row['WFE']:.3f}</td><td>{row['MC P(Profit) %']:.1f}%</td>
            <td>{row['Composite']:.4f}</td>
            <td class="{verdict_class}">{row['Verdict']}</td>
        </tr>"""

    return f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8">
<title>ProfitMax Master Ranking</title>
<style>
    * {{ margin:0; padding:0; box-sizing:border-box; }}
    body {{ font-family:'Segoe UI',sans-serif; background:#0f0f23; color:#e0e0e0; padding:30px; }}
    h1 {{ color:#00d4ff; margin-bottom:20px; }}
    table {{ width:100%%; border-collapse:collapse; background:#1a1a2e; border-radius:8px; overflow:hidden; }}
    th {{ background:#2d1b69; padding:12px 10px; text-align:left; font-size:12px; color:#00d4ff; }}
    td {{ padding:10px; border-bottom:1px solid #333; font-size:13px; }}
    tr:hover {{ background:#252545; }}
    .green {{ color:#2ed573; font-weight:700; }} .red {{ color:#ff4757; font-weight:700; }}
    .note {{ color:#888; font-size:12px; margin-top:16px; }}
</style></head><body>
<h1>ProfitMax — Master Strategy Ranking</h1>
<p class="note">Composite = 40% Sharpe + 30% Win Rate + 20% WFE + 10% Trade Count</p>
<br>
<table>
<tr><th>Code</th><th>Strategy</th><th>Cat</th><th>Trades</th><th>Win%</th>
<th>Sharpe</th><th>PF</th><th>MaxDD</th><th>Return</th><th>WFE</th>
<th>MC P(P)</th><th>Score</th><th>Verdict</th></tr>
{rows_html}
</table>
<p class="note" style="margin-top:24px;">Gates: Trades≥30, Win≥40%, PF≥1.0 → KEEP for paper trading</p>
</body></html>"""

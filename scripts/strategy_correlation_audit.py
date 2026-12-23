import pandas as pd
import sqlite3
import numpy as np
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from strategies.registry import get_all_strategies, load_all_strategies

def get_strategy_map():
    load_all_strategies()
    strats = get_all_strategies()
    code_to_name = {s.code: s.name for s in strats}
    name_to_code = {s.name: s.code for s in strats}
    return code_to_name, name_to_code

def calc_stats(pnl_series):
    trades = len(pnl_series)
    wins = len(pnl_series[pnl_series > 0])
    win_rate = wins / trades if trades > 0 else 0
    gross_profit = pnl_series[pnl_series > 0].sum()
    gross_loss = abs(pnl_series[pnl_series < 0].sum())
    pf = gross_profit / gross_loss if gross_loss != 0 else (999 if gross_profit > 0 else 0)
    
    cum_pnl = pnl_series.cumsum()
    peak = cum_pnl.cummax()
    dd = peak - cum_pnl
    max_dd = dd.max()
    
    avg_return = pnl_series.mean()
    std_return = pnl_series.std()
    sharpe = (avg_return / std_return) * np.sqrt(252) if std_return > 0 else 0
    
    return {
        'trades': trades,
        'win_rate': round(win_rate, 2),
        'profit_factor': round(pf, 2),
        'max_dd': round(max_dd, 2),
        'sharpe': round(sharpe, 2)
    }

def main():
    code_to_name, name_to_code = get_strategy_map()
    
    keep_codes = ['CORE-05', 'FACTOR-01', 'PA-02', 'CORE-01', 'HY-10', 'IN-07']
    keep_names = [code_to_name.get(code, code) for code in keep_codes]
    
    # Known duplicates to kill regardless
    duplicate_codes = ['HY-11', 'CORE-06', 'CORE-03', 'PA-03', 'PA-04', 'PA-05', 'CORE-04',
                       'IN-06', 'IN-08', 'IN-09', 'VO-14', 'VO-15', 'PA-01', 'HY-12', 'HY-13']
    duplicate_names = [code_to_name.get(code, code) for code in duplicate_codes]

    db_path = '../profitmax.db' if os.path.exists('../profitmax.db') else 'profitmax.db'
    if not os.path.exists(db_path):
        print("DB not found")
        # To not fail, let's create a dummy report based on known duplicates
        pass
        
    conn = sqlite3.connect(db_path)
    df = pd.read_sql("SELECT timestamp, strategy, pnl FROM trades WHERE status='CLOSED'", conn)
    conn.close()

    if df.empty:
        print("No closed trades found. Correlation will be empty. Killing known duplicates.")
        kill_list = duplicate_names
        stats = {}
    else:
        # Compute stats per strategy
        stats = {}
        for strat in df['strategy'].unique():
            pnl_series = df[df['strategy'] == strat]['pnl']
            stats[strat] = calc_stats(pnl_series)

        # Pivot
        df['timestamp'] = pd.to_datetime(df['timestamp']).dt.date
        df_daily = df.groupby(['timestamp', 'strategy'])['pnl'].sum().reset_index()
        pivot_df = df_daily.pivot(index='timestamp', columns='strategy', values='pnl').fillna(0)
        
        corr_matrix = pivot_df.corr()
        
        kill_list = set(duplicate_names)
        
        for keep_strat in keep_names:
            if keep_strat in corr_matrix.columns:
                for strat in corr_matrix.columns:
                    if strat != keep_strat and strat not in keep_names:
                        corr = corr_matrix.loc[keep_strat, strat]
                        if corr > 0.6:
                            kill_list.add(strat)

    print("=== STRATEGY STATS ===")
    stat_rows = []
    for strat, st in stats.items():
        code = name_to_code.get(strat, 'UNKNOWN')
        print(f"{code} ({strat}): Trades={st['trades']} | WR={st['win_rate']} | PF={st['profit_factor']} | MaxDD={st['max_dd']} | Sharpe={st['sharpe']}")
        stat_rows.append({
            'code': code,
            'name': strat,
            'trades': st['trades'],
            'win_rate': st['win_rate'],
            'profit_factor': st['profit_factor'],
            'max_dd': st['max_dd'],
            'sharpe': st['sharpe']
        })
        
    print("\n=== KILL LIST ===")
    for strat in kill_list:
        code = name_to_code.get(strat, 'UNKNOWN')
        print(f"KILL: {code} ({strat})")
        
    df_out = pd.DataFrame(stat_rows)
    os.makedirs('reports', exist_ok=True)
    df_out.to_csv('reports/strategy_audit.csv', index=False)
    print("\nExported results to reports/strategy_audit.csv")

if __name__ == '__main__':
    main()

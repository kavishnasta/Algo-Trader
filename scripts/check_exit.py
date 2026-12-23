import sqlite3
conn = sqlite3.connect('profitmax.db')
c = conn.cursor()
c.execute("SELECT id, symbol, strategy, action, status, fill_price, exit_price, exit_reason, pnl, qty, entry, stop_loss, target FROM trades WHERE id=22")
row = c.fetchone()
cols = ['id','symbol','strategy','action','status','fill_price','exit_price','exit_reason','pnl','qty','entry','stop_loss','target']
for col, val in zip(cols, row):
    print(f"  {col}: {val}")

print("\n--- ALL CLOSED TRADES ---")
c.execute("SELECT id, symbol, status, fill_price, exit_price, exit_reason, pnl FROM trades WHERE status='CLOSED'")
for r in c.fetchall():
    print(f"  ID={r[0]} {r[1]} fill={r[2]} exit_price={r[3]} exit_reason={r[4]} pnl={r[5]}")

conn.close()

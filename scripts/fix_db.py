"""Fix corrupted trade data in profitmax.db.
- Trades 20-22 had exit_price = target (fake), recalculate with fill_price as exit (flat P&L)
- Trades 1-19 (historical_sync) are legacy duplicates, mark them correctly
"""
import sqlite3
from datetime import datetime

conn = sqlite3.connect('profitmax.db')
c = conn.cursor()

print("=== FIXING CORRUPTED TRADE DATA ===")

# Fix trades 20-22: These were square_off_1515 but exit_price was set to target
# Since we don't know the actual market price at that time, use fill_price (flat exit = 0 P&L)
c.execute("SELECT id, symbol, fill_price, exit_price, target, pnl, qty, action, exit_reason FROM trades WHERE id IN (20,21,22)")
for row in c.fetchall():
    trade_id, symbol, fill_price, exit_price, target, old_pnl, qty, action, exit_reason = row
    # The exit_price was incorrectly set to target price
    if abs(exit_price - target) < 1.0:  # exit_price matches target = fake
        # Use fill_price as exit (we don't know the real price)
        real_exit = fill_price  # Flat exit since we can't recover the real price
        if action == 'BUY':
            new_pnl = (real_exit - fill_price) * qty
        else:
            new_pnl = (fill_price - real_exit) * qty
        
        c.execute("UPDATE trades SET exit_price=?, pnl=? WHERE id=?", (round(real_exit, 2), round(new_pnl, 2), trade_id))
        print(f"  Fixed trade {trade_id} ({symbol}): exit {exit_price} -> {real_exit:.2f}, PnL {old_pnl:.2f} -> {new_pnl:.2f}")

# Delete legacy historical_sync duplicates (trades 1-19) - they were bulk-created incorrectly
c.execute("DELETE FROM trades WHERE exit_reason='historical_sync'")
deleted = c.rowcount
print(f"  Removed {deleted} legacy historical_sync duplicate trades")

# Verify final state
c.execute("SELECT id, symbol, strategy, status, fill_price, exit_price, pnl, exit_reason FROM trades ORDER BY id")
print("\n=== CLEAN DATABASE STATE ===")
for row in c.fetchall():
    print(f"  ID={row[0]} {row[1]} [{row[2]}] {row[3]} fill={row[4]} exit={row[5]} pnl={row[6]} reason={row[7]}")

c.execute("SELECT status, COUNT(*) FROM trades GROUP BY status")
print("\n--- STATUS COUNTS ---")
for r in c.fetchall():
    print(f"  {r[0]}: {r[1]}")

conn.commit()
conn.close()
print("\nDatabase cleaned successfully.")

import sqlite3

conn = sqlite3.connect('profitmax.db')
c = conn.cursor()

print("=" * 100)
print("PROFITMAX DATABASE FULL AUDIT")
print("=" * 100)

# 1. Status Counts
c.execute("SELECT status, COUNT(*) FROM trades GROUP BY status")
print("\n--- STATUS COUNTS ---")
for r in c.fetchall():
    print(f"  {r[0]}: {r[1]}")

# 2. Open positions by symbol
c.execute("SELECT symbol, COUNT(*) as cnt FROM trades WHERE status='OPEN' GROUP BY symbol ORDER BY cnt DESC")
print("\n--- OPEN POSITIONS BY SYMBOL ---")
for r in c.fetchall():
    print(f"  {r[0]}: {r[1]} open trades")

# 3. Open positions by strategy
c.execute("SELECT strategy, COUNT(*) as cnt FROM trades WHERE status='OPEN' GROUP BY strategy ORDER BY cnt DESC")
print("\n--- OPEN POSITIONS BY STRATEGY ---")
for r in c.fetchall():
    print(f"  {r[0]}: {r[1]}")

# 4. Latest 20 trades
c.execute("SELECT id, symbol, strategy, action, status, fill_price, qty, exit_reason, pnl FROM trades ORDER BY id DESC LIMIT 20")
print("\n--- LAST 20 TRADES ---")
print(f"{'ID':>4} | {'SYMBOL':<15} | {'STRATEGY':<30} | {'ACT':>4} | {'STATUS':>6} | {'FILL':>10} | {'QTY':>4} | {'EXIT':>15} | {'PNL':>10}")
print("-" * 130)
for r in c.fetchall():
    print(f"{r[0]:>4} | {str(r[1]):<15} | {str(r[2]):<30} | {str(r[3]):>4} | {str(r[4]):>6} | {str(r[5]):>10} | {str(r[6]):>4} | {str(r[7] or ''):>15} | {str(r[8] or ''):>10}")

# 5. Duplicate check
c.execute("""
    SELECT symbol, strategy, COUNT(*) as cnt 
    FROM trades WHERE status='OPEN' 
    GROUP BY symbol, strategy 
    HAVING cnt > 1
    ORDER BY cnt DESC
""")
dupes = c.fetchall()
if dupes:
    print("\n🚨 DUPLICATE OPEN POSITIONS DETECTED:")
    for r in dupes:
        print(f"  {r[0]} + {r[1]}: {r[2]} duplicates")
else:
    print("\n✅ No duplicate open positions")

# 6. Closed trades with PnL
c.execute("SELECT COUNT(*), SUM(pnl) FROM trades WHERE status='CLOSED'")
row = c.fetchone()
print(f"\n--- CLOSED TRADES SUMMARY ---")
print(f"  Total closed: {row[0]}")
print(f"  Total PnL: {row[1]}")

# 7. Distinct symbols traded
c.execute("SELECT DISTINCT symbol FROM trades")
syms = [r[0] for r in c.fetchall()]
print(f"\n--- DISTINCT SYMBOLS TRADED ({len(syms)}) ---")
print(f"  {', '.join(syms)}")

conn.close()

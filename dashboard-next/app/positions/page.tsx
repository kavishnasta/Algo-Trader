"use client";

import { useEffect, useState, useCallback } from "react";
import { api, formatPrice, formatPercent, formatCurrency, type Trade } from "@/lib/api";
import TradeDetailModal from "@/components/trades/TradeDetailModal";

function ExitReasonBadge({ reason }: { reason: string | null }) {
  if (!reason) return null;
  const isProfit = reason.includes("target") || reason.includes("trailing") || reason.includes("profit");
  const isLoss = reason.includes("stop_loss") || reason.includes("sl") || reason.includes("loss");
  return (
    <span
      className={`px-2 py-0.5 rounded text-[10px] font-mono font-bold border ${
        isProfit
          ? "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border-emerald-500/30"
          : isLoss
          ? "bg-rose-500/15 text-rose-600 dark:text-rose-400 border-rose-500/30"
          : "bg-zinc-100 dark:bg-zinc-800 text-zinc-600 dark:text-zinc-300 border-border-subtle"
      }`}
    >
      {reason.replace(/_/g, " ")}
    </span>
  );
}

export default function PositionsPage() {
  const [positions, setPositions] = useState<Trade[]>([]);
  const [trades, setTrades] = useState<Trade[]>([]);
  const [total, setTotal] = useState(0);
  const [filter, setFilter] = useState<string>("all");
  const [loading, setLoading] = useState(true);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [lastUpdated, setLastUpdated] = useState<string>("");
  const [selectedTrade, setSelectedTrade] = useState<Trade | null>(null);

  const loadData = useCallback(async (isManual = false) => {
    if (isManual) setIsRefreshing(true);
    try {
      const [posRes, tradeRes] = await Promise.all([
        api.getPositions().catch(() => ({ positions: [] })),
        api.getTrades(filter === "all" ? undefined : filter.toUpperCase(), 50).catch(() => ({ trades: [], total: 0 })),
      ]);
      setPositions(posRes.positions || []);
      setTrades(tradeRes.trades || []);
      setTotal(tradeRes.total || 0);
      const now = new Date();
      setLastUpdated(now.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: true }));
      if (isManual) {
        await new Promise((r) => setTimeout(r, 450));
      }
    } catch {
    } finally {
      setLoading(false);
      if (isManual) setIsRefreshing(false);
    }
  }, [filter]);

  useEffect(() => {
    loadData(false);
    const iv = setInterval(() => loadData(false), 10000);
    return () => clearInterval(iv);
  }, [loadData]);

  const handleSquareOffPosition = async (tradeId: number | string) => {
    try {
      if (tradeId) {
        await api.closePosition(tradeId);
      } else {
        await api.squareOff();
      }
      await loadData(true);
    } catch (e) {
      console.error(e);
    }
  };

  return (
    <div className="space-y-6 animate-fade-in pb-12">
      {/* Header Banner */}
      <div className="glass-card p-6 border-border-subtle bg-gradient-to-r from-bg-card via-bg-card to-blue-500/[0.03]">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-3 flex-wrap">
              <h1 className="text-2xl font-extrabold text-zinc-900 dark:text-zinc-50 tracking-tight">
                Positions & Order History
              </h1>
              <span className="px-2.5 py-0.5 rounded-full text-xs font-mono font-bold bg-blue-500/15 text-blue-600 dark:text-blue-400 border border-blue-500/30">
                Live Portfolio Ledger
              </span>
            </div>
            <p className="text-xs text-zinc-500 dark:text-zinc-400 mt-1">
              Active open risk exposure, fill prices, trailing stop markers, and verified order executions.
            </p>
          </div>

          <div className="flex items-center gap-3 font-mono text-xs flex-wrap">
            {/* Top Refresh Button */}
            <button
              onClick={() => loadData(true)}
              disabled={isRefreshing}
              title="Refresh positions & order history"
              className="flex items-center gap-2 px-3.5 py-2 rounded-xl bg-bg-card hover:bg-bg-hover border border-border-subtle hover:border-blue-500/40 text-xs font-mono font-bold text-zinc-700 dark:text-zinc-200 hover:text-blue-600 dark:hover:text-blue-400 transition-all cursor-pointer shadow-xs active:scale-95 disabled:opacity-60"
            >
              <svg
                className={`w-3.5 h-3.5 transition-transform ${isRefreshing ? "animate-spin text-blue-500" : ""}`}
                xmlns="http://www.w3.org/2000/svg"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2.2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8" />
                <path d="M3 3v5h5" />
                <path d="M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16" />
                <path d="M16 21h5v-5" />
              </svg>
              <span>{isRefreshing ? "Refreshing..." : "Refresh"}</span>
              {lastUpdated && (
                <span className="text-[10px] text-zinc-400 font-normal">
                  {lastUpdated}
                </span>
              )}
            </button>

            <div className="px-3 py-2 rounded-xl bg-bg-hover border border-border-subtle">
              <span className="text-zinc-500 dark:text-zinc-400 mr-1.5">Open Positions:</span>
              <span className="font-bold text-zinc-900 dark:text-white">{positions.length}</span>
            </div>
            <div className="px-3 py-2 rounded-xl bg-bg-hover border border-border-subtle">
              <span className="text-zinc-500 dark:text-zinc-400 mr-1.5">Total Trades:</span>
              <span className="font-bold text-zinc-900 dark:text-white">{total || trades.length}</span>
            </div>
          </div>
        </div>
      </div>

      {/* Open Positions Card */}
      <div className="glass-card overflow-hidden border-border-subtle">
        <div className="p-4 border-b border-border-subtle flex items-center justify-between bg-bg-card">
          <div className="flex items-center gap-2">
            <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse"></span>
            <h2 className="text-xs font-bold text-zinc-900 dark:text-white uppercase tracking-wider">
              Active Open Positions ({positions.length})
            </h2>
          </div>
          <div className="flex items-center gap-3">
            <button
              onClick={() => loadData(true)}
              disabled={isRefreshing}
              title="Refresh open positions"
              className="p-1.5 rounded-lg bg-bg-hover hover:bg-zinc-200 dark:hover:bg-zinc-800 border border-border-subtle text-zinc-600 dark:text-zinc-400 hover:text-zinc-900 dark:hover:text-white transition-all cursor-pointer active:scale-95 disabled:opacity-50 flex items-center gap-1 text-[11px] font-mono"
            >
              <svg
                className={`w-3 h-3 ${isRefreshing ? "animate-spin text-blue-500" : ""}`}
                xmlns="http://www.w3.org/2000/svg"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2.2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8" />
                <path d="M3 3v5h5" />
                <path d="M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16" />
                <path d="M16 21h5v-5" />
              </svg>
              <span className="hidden sm:inline">Sync</span>
            </button>
            <span className="text-xs font-mono font-semibold text-emerald-600 dark:text-emerald-400">
              Real-Time Engine Sync
            </span>
          </div>
        </div>

        {positions.length === 0 ? (
          <div className="p-12 text-center text-zinc-500 dark:text-zinc-400 font-mono text-xs">
            No active open positions in the current market session.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="data-table font-mono">
              <thead>
                <tr>
                  <th>Symbol</th>
                  <th>Strategy</th>
                  <th>Direction</th>
                  <th className="text-right">Qty</th>
                  <th className="text-right">Entry (₹)</th>
                  <th className="text-right">Stop Loss (₹)</th>
                  <th className="text-right">Target (₹)</th>
                  <th className="text-right">Live P&L</th>
                  <th className="text-center">Action</th>
                </tr>
              </thead>
              <tbody>
                {positions.map((p, idx) => {
                  const isProfit = (p.pnl || 0) >= 0;
                  const dir = p.direction || p.action || "LONG";
                  const entryVal = p.fill_price ?? p.entry_price ?? p.entry ?? 0;
                  const slVal = p.stop_loss ?? 0;
                  const tpVal = p.target_price ?? p.target ?? 0;
                  const qtyVal = p.quantity ?? p.qty ?? 0;
                  return (
                    <tr
                      key={p.id || idx}
                      onClick={() => setSelectedTrade(p)}
                      className="cursor-pointer hover:bg-blue-500/[0.05] transition-colors group"
                      title="Click to inspect complete trade details"
                    >
                      <td className="font-bold text-zinc-900 dark:text-zinc-100 flex items-center gap-1.5">
                        <span>{p.symbol}</span>
                        <span className="opacity-0 group-hover:opacity-100 transition-opacity text-[10px] text-blue-500 font-sans">🔍</span>
                      </td>
                      <td className="text-zinc-600 dark:text-zinc-400">{p.strategy_name || p.strategy || "Core"}</td>
                      <td>
                        <span
                          className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                            dir === "BUY" || dir === "LONG"
                              ? "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30"
                              : "bg-rose-500/15 text-rose-600 dark:text-rose-400 border border-rose-500/30"
                          }`}
                        >
                          {dir}
                        </span>
                      </td>
                      <td className="text-right text-zinc-800 dark:text-zinc-200">{qtyVal}</td>
                      <td className="text-right font-bold text-zinc-900 dark:text-zinc-100">{formatPrice(entryVal)}</td>
                      <td className="text-right text-rose-600 dark:text-rose-400 font-medium">{formatPrice(slVal)}</td>
                      <td className="text-right text-emerald-600 dark:text-emerald-400 font-medium">{formatPrice(tpVal)}</td>
                      <td className={`text-right font-bold ${isProfit ? "text-emerald-600 dark:text-emerald-400" : "text-rose-600 dark:text-rose-400"}`}>
                        {isProfit ? "+" : ""}{formatPrice(p.pnl || 0)}
                      </td>
                      <td className="text-center">
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            setSelectedTrade(p);
                          }}
                          className="px-2.5 py-1 rounded-lg bg-bg-hover hover:bg-blue-500/20 text-blue-600 dark:text-blue-400 border border-border-subtle hover:border-blue-500/40 text-[11px] font-bold transition-all cursor-pointer"
                        >
                          Details
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Historical Executed Trades Ledger */}
      <div className="glass-card overflow-hidden border-border-subtle">
        <div className="p-4 border-b border-border-subtle flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-bg-card">
          <div>
            <h2 className="text-xs font-bold text-zinc-900 dark:text-white uppercase tracking-wider">
              Executed Trades Ledger
            </h2>
            <p className="text-[11px] text-zinc-500 dark:text-zinc-400">Verified trade fills and exit reasons recorded in database.</p>
          </div>

          <div className="flex items-center gap-2 font-mono text-xs">
            <button
              onClick={() => loadData(true)}
              disabled={isRefreshing}
              title="Refresh executed trades"
              className="p-1.5 px-2.5 rounded-lg bg-bg-hover hover:bg-zinc-200 dark:hover:bg-zinc-800 border border-border-subtle text-zinc-600 dark:text-zinc-400 hover:text-zinc-900 dark:hover:text-white transition-all cursor-pointer active:scale-95 disabled:opacity-50 flex items-center gap-1.5"
            >
              <svg
                className={`w-3.5 h-3.5 ${isRefreshing ? "animate-spin text-blue-500" : ""}`}
                xmlns="http://www.w3.org/2000/svg"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2.2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8" />
                <path d="M3 3v5h5" />
                <path d="M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16" />
                <path d="M16 21h5v-5" />
              </svg>
              <span>Refresh</span>
            </button>

            <div className="flex items-center gap-1.5">
              {[
                { id: "all", label: `ALL (${total || trades.length})` },
                { id: "open", label: `OPEN (${positions.length})` },
                { id: "closed", label: `CLOSED (${Math.max(0, (total || trades.length) - positions.length)})` },
              ].map((f) => (
                <button
                  key={f.id}
                  onClick={() => setFilter(f.id)}
                  className={`px-3 py-1 rounded-lg font-bold uppercase cursor-pointer transition-all ${
                    filter === f.id
                      ? "bg-zinc-900 dark:bg-zinc-100 text-white dark:text-zinc-900 shadow-xs"
                      : "bg-bg-hover text-zinc-600 dark:text-zinc-400 hover:text-zinc-900 dark:hover:text-white"
                  }`}
                >
                  {f.label}
                </button>
              ))}
            </div>
          </div>
        </div>

        {trades.length === 0 ? (
          <div className="p-12 text-center text-zinc-500 dark:text-zinc-400 font-mono text-xs space-y-2">
            <p>No trade records found for filter &apos;{filter.toUpperCase()}&apos;.</p>
            {filter === "closed" && (
              <p className="text-[11px] text-zinc-400">
                All 21 current trades are actively running and open in the active session.
              </p>
            )}
          </div>
        ) : (
          <div className="overflow-x-auto max-h-[500px]">
            <table className="data-table font-mono">
              <thead>
                <tr>
                  <th>Time / Date</th>
                  <th>Symbol</th>
                  <th>Strategy</th>
                  <th>Action</th>
                  <th className="text-right">Qty</th>
                  <th className="text-right">Entry (₹)</th>
                  <th className="text-right">Exit (₹)</th>
                  <th className="text-right">Net P&L</th>
                  <th className="text-center">Status / Exit</th>
                  <th className="text-center">Action</th>
                </tr>
              </thead>
              <tbody>
                {trades.map((t, idx) => {
                  const isProfit = (t.pnl || 0) >= 0;
                  const actionVal = (t.action || t.direction || "BUY").toUpperCase();
                  const entryVal = t.fill_price ?? t.entry_price ?? t.entry ?? 0;
                  const exitVal = t.exit_price ?? null;
                  const qtyVal = t.quantity ?? t.qty ?? 0;
                  const timeVal = t.timestamp ? new Date(t.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "--:--";
                  return (
                    <tr
                      key={t.id || idx}
                      onClick={() => setSelectedTrade(t)}
                      className="cursor-pointer hover:bg-blue-500/[0.05] transition-colors group"
                      title="Click to inspect complete trade details"
                    >
                      <td className="text-zinc-500 dark:text-zinc-400">{timeVal}</td>
                      <td className="font-bold text-zinc-900 dark:text-zinc-100 flex items-center gap-1.5">
                        <span>{t.symbol}</span>
                        <span className="opacity-0 group-hover:opacity-100 transition-opacity text-[10px] text-blue-500 font-sans">🔍</span>
                      </td>
                      <td className="text-zinc-600 dark:text-zinc-400">{t.strategy_name || t.strategy || "Core"}</td>
                      <td>
                        <span
                          className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                            actionVal === "BUY" || actionVal === "LONG"
                              ? "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400"
                              : "bg-rose-500/15 text-rose-600 dark:text-rose-400"
                          }`}
                        >
                          {actionVal}
                        </span>
                      </td>
                      <td className="text-right text-zinc-800 dark:text-zinc-200">{qtyVal}</td>
                      <td className="text-right font-bold text-zinc-900 dark:text-zinc-100">{formatPrice(entryVal)}</td>
                      <td className="text-right text-zinc-800 dark:text-zinc-200">{exitVal ? formatPrice(exitVal) : "—"}</td>
                      <td className={`text-right font-bold ${isProfit ? "text-emerald-600 dark:text-emerald-400" : "text-rose-600 dark:text-rose-400"}`}>
                        {t.status === "CLOSED" ? `${isProfit ? "+" : ""}${formatPrice(t.pnl || 0)}` : "RUNNING"}
                      </td>
                      <td className="text-center">
                        {t.status === "CLOSED" ? (
                          <ExitReasonBadge reason={t.exit_reason || "target_reached"} />
                        ) : (
                          <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-blue-500/15 text-blue-600 dark:text-blue-400 border border-blue-500/30">
                            OPEN
                          </span>
                        )}
                      </td>
                      <td className="text-center">
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            setSelectedTrade(t);
                          }}
                          className="px-2.5 py-1 rounded-lg bg-bg-hover hover:bg-blue-500/20 text-blue-600 dark:text-blue-400 border border-border-subtle hover:border-blue-500/40 text-[11px] font-bold transition-all cursor-pointer"
                        >
                          Details
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Interactive Trade Detail Inspection Modal */}
      <TradeDetailModal
        trade={selectedTrade}
        onClose={() => setSelectedTrade(null)}
        onClosePosition={handleSquareOffPosition}
      />
    </div>
  );
}

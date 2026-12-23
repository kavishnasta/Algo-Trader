"use client";

import { useState, useEffect } from "react";
import {
  api,
  formatCurrency,
  formatPercent,
  type StrategyReport,
  type StrategyResult,
} from "@/lib/api";

// ── Metric Badge ──
function Badge({ label, color }: { label: string; color: "green" | "red" | "blue" | "yellow" | "gray" }) {
  const colorMap: Record<string, string> = {
    green: "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border-emerald-500/30",
    red: "bg-rose-500/15 text-rose-600 dark:text-rose-400 border-rose-500/30",
    blue: "bg-blue-500/15 text-blue-600 dark:text-blue-400 border-blue-500/30",
    yellow: "bg-amber-500/15 text-amber-600 dark:text-amber-400 border-amber-500/30",
    gray: "bg-zinc-200 dark:bg-zinc-800 text-zinc-600 dark:text-zinc-400 border-border-subtle",
  };
  return (
    <span className={`px-2 py-0.5 rounded-md text-[10px] font-mono font-bold border ${colorMap[color] || colorMap.gray}`}>
      {label}
    </span>
  );
}

export default function ReportsPage() {
  const [report, setReport] = useState<StrategyReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedStrategy, setSelectedStrategy] = useState<StrategyResult | null>(null);
  const [activeTab, setActiveTab] = useState<"ALL" | "KEEP" | "KILL">("KEEP");
  const [categoryFilter, setCategoryFilter] = useState<string>("ALL");
  const [searchQuery, setSearchQuery] = useState("");
  const [sortBy, setSortBy] = useState<"pnl" | "wr" | "pf" | "trades">("pnl");

  useEffect(() => {
    api
      .getStrategyReport()
      .then((data) => {
        if (data && data.strategies) {
          setReport(data);
        } else {
          setError("No strategy backtest report found on server.");
        }
      })
      .catch((err) => {
        setError("Failed to load strategy report. Ensure FastAPI backend is running.");
      })
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return (
      <div className="space-y-6 pb-12">
        <div className="h-10 w-64 shimmer rounded-xl" />
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {[...Array(4)].map((_, i) => (
            <div key={i} className="h-32 shimmer rounded-2xl" />
          ))}
        </div>
        <div className="h-96 shimmer rounded-2xl" />
      </div>
    );
  }

  if (error || !report) {
    return (
      <div className="glass-card p-10 text-center space-y-4 my-10 border-border-subtle">
        <span className="text-4xl">⚠️</span>
        <h2 className="text-xl font-bold text-zinc-900 dark:text-white">Report Service Unavailable</h2>
        <p className="text-sm text-zinc-500 dark:text-zinc-400 font-mono">{error || "Could not retrieve strategy audit results."}</p>
        <button
          onClick={() => window.location.reload()}
          className="px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold transition-all"
        >
          🔄 Retry Loading
        </button>
      </div>
    );
  }

  const allStrategies = report.strategies || [];
  const keepStrategies = allStrategies.filter((s) => s.verdict === "KEEP");
  const killStrategies = allStrategies.filter((s) => s.verdict === "KILL");

  // Summary Metrics
  const totalKeepPnL = keepStrategies.reduce((sum, s) => sum + (s.metrics?.total_pnl || 0), 0);
  const totalKillPnL = killStrategies.reduce((sum, s) => sum + (s.metrics?.total_pnl || 0), 0);
  const bestStrategy = [...allStrategies].sort((a, b) => (b.metrics?.total_pnl || 0) - (a.metrics?.total_pnl || 0))[0];

  // Filtering
  const filteredStrategies = allStrategies.filter((s) => {
    if (activeTab === "KEEP" && s.verdict !== "KEEP") return false;
    if (activeTab === "KILL" && s.verdict !== "KILL") return false;
    if (categoryFilter !== "ALL" && s.category?.toUpperCase() !== categoryFilter) return false;
    if (searchQuery) {
      const q = searchQuery.toLowerCase();
      const matchName = s.name?.toLowerCase().includes(q);
      const matchCode = s.code?.toLowerCase().includes(q);
      if (!matchName && !matchCode) return false;
    }
    return true;
  });

  // Sorting
  const sortedStrategies = [...filteredStrategies].sort((a, b) => {
    if (sortBy === "pnl") return (b.metrics?.total_pnl || 0) - (a.metrics?.total_pnl || 0);
    if (sortBy === "wr") return (b.metrics?.win_rate || 0) - (a.metrics?.win_rate || 0);
    if (sortBy === "pf") return (b.metrics?.profit_factor || 0) - (a.metrics?.profit_factor || 0);
    if (sortBy === "trades") return (b.metrics?.total_trades || 0) - (a.metrics?.total_trades || 0);
    return 0;
  });

  return (
    <div className="space-y-6 animate-fade-in pb-12">
      {/* Header Strip */}
      <div className="glass-card p-6 border-border-subtle">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-3 flex-wrap">
              <h1 className="text-2xl font-extrabold text-zinc-900 dark:text-white tracking-tight">
                Strategy Research Tearsheet
              </h1>
              <span className="px-2.5 py-0.5 rounded-full text-xs font-mono font-bold bg-blue-500/15 text-blue-600 dark:text-blue-400 border border-blue-500/30">
                {allStrategies.length} Algorithms Evaluated
              </span>
            </div>
            <p className="text-xs text-zinc-500 dark:text-zinc-400 mt-1">
              Multi-regime statistical audit factoring Zerodha STT, GST, exchange turnover, and 5 bps slippage.
            </p>
          </div>

          <div className="flex items-center gap-3 font-mono text-xs">
            <span className="text-zinc-500 dark:text-zinc-400 font-semibold">Backtest Simulated P&L (₹1L/strat):</span>
            <span className="text-lg font-bold text-emerald-600 dark:text-emerald-400">
              +{formatCurrency(totalKeepPnL)}
            </span>
          </div>
        </div>
      </div>

      {/* 4 Summary Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="glass-card p-5">
          <span className="text-xs font-semibold uppercase tracking-wider text-zinc-500 dark:text-zinc-400 block mb-1">
            KEEP Strategies
          </span>
          <div className="stat-number text-3xl font-bold text-emerald-600 dark:text-emerald-400">
            {keepStrategies.length}
          </div>
          <div className="text-[11px] text-zinc-500 dark:text-zinc-400 mt-1 font-mono">
            Passed Win Rate, Expectancy & Regime tests
          </div>
        </div>

        <div className="glass-card p-5">
          <span className="text-xs font-semibold uppercase tracking-wider text-zinc-500 dark:text-zinc-400 block mb-1">
            Killed Strategies
          </span>
          <div className="stat-number text-3xl font-bold text-rose-600 dark:text-rose-400">
            {killStrategies.length}
          </div>
          <div className="text-[11px] text-zinc-500 dark:text-zinc-400 mt-1 font-mono">
            Eliminated due to negative expectancy / decay
          </div>
        </div>

        <div className="glass-card p-5">
          <span className="text-xs font-semibold uppercase tracking-wider text-zinc-500 dark:text-zinc-400 block mb-1">
            Best Strategy
          </span>
          <div className="stat-number text-lg font-bold text-blue-600 dark:text-blue-400 truncate">
            {bestStrategy?.name || "N/A"}
          </div>
          <div className="text-[11px] text-emerald-600 dark:text-emerald-400 mt-1 font-mono font-bold">
            +{formatCurrency(bestStrategy?.metrics?.total_pnl || 0)} P&L
          </div>
        </div>

        <div className="glass-card p-5">
          <span className="text-xs font-semibold uppercase tracking-wider text-zinc-500 dark:text-zinc-400 block mb-1">
            Benchmark Return (Nifty 50)
          </span>
          <div className="stat-number text-2xl font-bold text-zinc-900 dark:text-white">
            +{report.benchmark?.total_return_pct ? `${report.benchmark.total_return_pct.toFixed(1)}%` : "444.5%"}
          </div>
          <div className="text-[11px] text-zinc-500 dark:text-zinc-400 mt-1 font-mono">
            CAGR: ~{report.benchmark?.cagr?.toFixed(1) || "9.7"}% · Max DD: {report.benchmark?.max_drawdown?.toFixed(1) || "-59.9"}%
          </div>
        </div>
      </div>

      {/* Filter Tabs & Search Bar */}
      <div className="glass-card p-4 flex flex-col md:flex-row items-stretch md:items-center justify-between gap-4">
        {/* KEEP / ALL / KILL Tabs */}
        <div className="flex items-center gap-1.5 p-1 rounded-xl bg-zinc-100 dark:bg-zinc-900 border border-border-subtle font-mono text-xs">
          {(["KEEP", "ALL", "KILL"] as const).map((tab) => (
            <button
              key={tab}
              onClick={() => setActiveTab(tab)}
              className={`px-3 py-1.5 rounded-lg font-bold transition-all cursor-pointer ${
                activeTab === tab
                  ? tab === "KEEP"
                    ? "bg-emerald-500 text-black shadow-md shadow-emerald-500/20"
                    : tab === "KILL"
                    ? "bg-rose-500 text-white shadow-md shadow-rose-500/20"
                    : "bg-blue-600 text-white shadow-md shadow-blue-500/20"
                  : "text-zinc-600 dark:text-zinc-400 hover:text-zinc-900 dark:hover:text-white"
              }`}
            >
              {tab === "KEEP" ? `🟢 KEEP (${keepStrategies.length})` : tab === "KILL" ? `🔴 KILL (${killStrategies.length})` : `ALL (${allStrategies.length})`}
            </button>
          ))}
        </div>

        {/* Search & Sort */}
        <div className="flex flex-wrap items-center gap-3">
          <input
            type="text"
            placeholder="Search strategy..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="px-3.5 py-1.5 rounded-xl bg-zinc-100 dark:bg-zinc-900 border border-border-subtle text-xs text-zinc-900 dark:text-white placeholder-zinc-400 dark:placeholder-zinc-500 focus:outline-none focus:border-blue-500 w-48 font-mono"
          />

          <select
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as any)}
            className="px-3.5 py-1.5 rounded-xl bg-zinc-100 dark:bg-zinc-900 border border-border-subtle text-xs text-zinc-900 dark:text-white focus:outline-none focus:border-blue-500 font-mono"
          >
            <option value="pnl">Sort: Net P&L</option>
            <option value="wr">Sort: Win Rate</option>
            <option value="pf">Sort: Profit Factor</option>
            <option value="trades">Sort: Trade Count</option>
          </select>
        </div>
      </div>

      {/* Strategies Table */}
      <div className="glass-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs font-mono">
            <thead className="bg-zinc-100 dark:bg-zinc-900 border-b border-border-subtle text-zinc-500 dark:text-zinc-400 uppercase tracking-wider">
              <tr>
                <th className="p-3.5">Strategy</th>
                <th className="p-3.5">Verdict</th>
                <th className="p-3.5 text-right">Net P&L</th>
                <th className="p-3.5 text-right">Win Rate</th>
                <th className="p-3.5 text-right">Profit Factor</th>
                <th className="p-3.5 text-right">Trades</th>
                <th className="p-3.5 text-right">Total Fees</th>
                <th className="p-3.5 text-center">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border-subtle">
              {sortedStrategies.map((s) => {
                const isKeep = s.verdict === "KEEP";
                const pnl = s.metrics?.total_pnl || 0;
                const isProfit = pnl >= 0;
                const winRate = s.metrics?.win_rate != null ? `${s.metrics.win_rate.toFixed(1)}%` : "—";
                const pf = s.metrics?.profit_factor != null ? s.metrics.profit_factor.toFixed(2) : "—";
                const trades = s.metrics?.total_trades != null ? s.metrics.total_trades.toLocaleString() : "0";
                const fees = s.metrics?.total_fees != null ? formatCurrency(s.metrics.total_fees) : "₹0";

                return (
                  <tr key={s.code} className="hover:bg-zinc-100/50 dark:hover:bg-white/[0.02] transition-colors">
                    <td className="p-3.5 font-sans">
                      <div className="font-bold text-zinc-900 dark:text-white text-xs">{s.name}</div>
                      <div className="text-[11px] text-zinc-500 dark:text-zinc-400 font-mono">
                        {s.code} · <span className="capitalize">{s.direction}</span> · {s.timeframe}
                      </div>
                    </td>
                    <td className="p-3.5">
                      <Badge label={s.verdict} color={isKeep ? "green" : "red"} />
                    </td>
                    <td className={`p-3.5 text-right font-bold ${isProfit ? "text-emerald-600 dark:text-emerald-400" : "text-rose-600 dark:text-rose-400"}`}>
                      {isProfit ? "+" : ""}{formatCurrency(pnl)}
                    </td>
                    <td className="p-3.5 text-right text-zinc-900 dark:text-white">
                      {winRate}
                    </td>
                    <td className="p-3.5 text-right font-bold text-zinc-900 dark:text-white">
                      {pf}
                    </td>
                    <td className="p-3.5 text-right text-zinc-600 dark:text-zinc-300">
                      {trades}
                    </td>
                    <td className="p-3.5 text-right text-zinc-500 dark:text-zinc-400 text-[11px]">
                      {fees}
                    </td>
                    <td className="p-3.5 text-center">
                      <button
                        onClick={() => setSelectedStrategy(s)}
                        className="px-2.5 py-1 rounded-lg bg-blue-500/10 hover:bg-blue-500/20 text-blue-600 dark:text-blue-400 text-[11px] font-bold border border-blue-500/25 transition-all cursor-pointer"
                      >
                        Inspect →
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Strategy Detail Modal */}
      {selectedStrategy && (
        <div className="fixed inset-0 bg-black/70 z-50 flex items-center justify-center p-4 overflow-y-auto">
          <div className="glass-card bg-white dark:bg-zinc-950 border border-border-subtle rounded-2xl w-full max-w-4xl p-6 shadow-2xl space-y-5 animate-fade-in max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between border-b border-border-subtle pb-4">
              <div>
                <h2 className="text-xl font-bold text-zinc-900 dark:text-white">{selectedStrategy.name}</h2>
                <span className="text-xs text-zinc-500 dark:text-zinc-400 font-mono">
                  {selectedStrategy.code} · Direction: {selectedStrategy.direction} · SL: {(selectedStrategy.sl_pct || 0) * 100}% · TP: {(selectedStrategy.tp_pct || 0) * 100}%
                </span>
              </div>
              <button
                onClick={() => setSelectedStrategy(null)}
                className="px-3 py-1.5 rounded-lg bg-zinc-100 dark:bg-zinc-800 hover:bg-zinc-200 dark:hover:bg-zinc-700 text-zinc-900 dark:text-white text-xs font-bold transition-all cursor-pointer"
              >
                ✕ Close
              </button>
            </div>

            {/* Metrics Breakdown */}
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 font-mono">
              <div className="p-3 rounded-xl bg-zinc-100 dark:bg-zinc-900 border border-border-subtle">
                <span className="text-[10px] text-zinc-500 dark:text-zinc-400 block">Total Net P&L</span>
                <span className={`text-base font-bold ${(selectedStrategy.metrics?.total_pnl || 0) >= 0 ? "text-emerald-600 dark:text-emerald-400" : "text-rose-600 dark:text-rose-400"}`}>
                  {formatCurrency(selectedStrategy.metrics?.total_pnl || 0)}
                </span>
              </div>
              <div className="p-3 rounded-xl bg-zinc-100 dark:bg-zinc-900 border border-border-subtle">
                <span className="text-[10px] text-zinc-500 dark:text-zinc-400 block">Win Rate</span>
                <span className="text-base font-bold text-zinc-900 dark:text-white">
                  {selectedStrategy.metrics?.win_rate != null ? `${selectedStrategy.metrics.win_rate.toFixed(1)}%` : "—"}
                </span>
              </div>
              <div className="p-3 rounded-xl bg-zinc-100 dark:bg-zinc-900 border border-border-subtle">
                <span className="text-[10px] text-zinc-500 dark:text-zinc-400 block">Profit Factor</span>
                <span className="text-base font-bold text-zinc-900 dark:text-white">
                  {selectedStrategy.metrics?.profit_factor != null ? selectedStrategy.metrics.profit_factor.toFixed(2) : "—"}
                </span>
              </div>
              <div className="p-3 rounded-xl bg-zinc-100 dark:bg-zinc-900 border border-border-subtle">
                <span className="text-[10px] text-zinc-500 dark:text-zinc-400 block">Total Trades</span>
                <span className="text-base font-bold text-zinc-900 dark:text-white">
                  {selectedStrategy.metrics?.total_trades != null ? selectedStrategy.metrics.total_trades.toLocaleString() : "0"}
                </span>
              </div>
            </div>

            {/* Best / Worst Stock */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs font-mono">
              <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/20">
                <span className="text-zinc-500 dark:text-zinc-400 block">Best Constituent Stock</span>
                <span className="font-bold text-emerald-600 dark:text-emerald-400 text-sm">
                  {selectedStrategy.metrics?.best_stock?.symbol || "N/A"} ({formatCurrency(selectedStrategy.metrics?.best_stock?.pnl || 0)})
                </span>
              </div>
              <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/20">
                <span className="text-zinc-500 dark:text-zinc-400 block">Worst Constituent Stock</span>
                <span className="font-bold text-rose-600 dark:text-rose-400 text-sm">
                  {selectedStrategy.metrics?.worst_stock?.symbol || "N/A"} ({formatCurrency(selectedStrategy.metrics?.worst_stock?.pnl || 0)})
                </span>
              </div>
            </div>

            {/* Trades Preview */}
            <div>
              <h3 className="text-xs font-bold uppercase tracking-wider text-zinc-500 dark:text-zinc-400 mb-2">
                Recent Sample Trades ({selectedStrategy.trades?.length || 0} Total)
              </h3>
              <div className="max-h-60 overflow-y-auto border border-border-subtle rounded-xl">
                <table className="w-full text-left text-[11px] font-mono">
                  <thead className="bg-zinc-100 dark:bg-zinc-900 text-zinc-500 dark:text-zinc-400 sticky top-0">
                    <tr>
                      <th className="p-2">Symbol</th>
                      <th className="p-2">Exit Date</th>
                      <th className="p-2">Reason</th>
                      <th className="p-2 text-right">P&L (₹)</th>
                      <th className="p-2 text-right">Return</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border-subtle">
                    {(selectedStrategy.trades || []).slice(-15).map((t, idx) => (
                      <tr key={idx}>
                        <td className="p-2 font-bold text-zinc-900 dark:text-white">{t.symbol}</td>
                        <td className="p-2 text-zinc-500 dark:text-zinc-400">{t.exit_date?.split(" ")[0]}</td>
                        <td className="p-2 uppercase">{t.exit_reason}</td>
                        <td className={`p-2 text-right font-bold ${t.pnl >= 0 ? "text-emerald-600 dark:text-emerald-400" : "text-rose-600 dark:text-rose-400"}`}>
                          {t.pnl >= 0 ? "+" : ""}{formatCurrency(t.pnl)}
                        </td>
                        <td className={`p-2 text-right ${t.pnl_pct >= 0 ? "text-emerald-600 dark:text-emerald-400" : "text-rose-600 dark:text-rose-400"}`}>
                          {t.pnl_pct >= 0 ? "+" : ""}{t.pnl_pct.toFixed(2)}%
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

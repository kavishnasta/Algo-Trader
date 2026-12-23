"use client";

import { useState, useEffect, useMemo, useCallback } from "react";
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
} from "recharts";
import {
  api,
  formatCurrency,
  formatPercent,
  pnlColor,
  type BacktestResults,
  type Strategy,
  type StrategyBreakdown,
  type RegimeBreakdown,
} from "@/lib/api";

const CATEGORY_COLORS: Record<string, string> = {
  core: "bg-blue-500/15 text-blue-600 dark:text-blue-400 border-blue-500/30",
  pa: "bg-purple-500/15 text-purple-600 dark:text-purple-400 border-purple-500/30",
  indicator: "bg-cyan-500/15 text-cyan-600 dark:text-cyan-400 border-cyan-500/30",
  hybrid: "bg-pink-500/15 text-pink-600 dark:text-pink-400 border-pink-500/30",
  volatility: "bg-amber-500/15 text-amber-600 dark:text-amber-400 border-amber-500/30",
  factor: "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border-emerald-500/30",
  options: "bg-rose-500/15 text-rose-600 dark:text-rose-400 border-rose-500/30",
};

// ── Metric Card ──
function MetricCard({
  label,
  value,
  subtitle,
  isPositive,
}: {
  label: string;
  value: string;
  subtitle?: string;
  isPositive?: boolean;
}) {
  return (
    <div className="glass-card p-4 border-border-subtle flex flex-col justify-between">
      <span className="text-[10px] font-bold text-zinc-500 dark:text-zinc-400 uppercase tracking-wider">
        {label}
      </span>
      <div
        className={`stat-number text-xl lg:text-2xl font-bold mt-1 ${
          isPositive === true
            ? "text-emerald-600 dark:text-emerald-400"
            : isPositive === false
            ? "text-rose-600 dark:text-rose-400"
            : "text-zinc-900 dark:text-zinc-100"
        }`}
      >
        {value}
      </div>
      {subtitle && (
        <span className="text-[11px] text-zinc-500 dark:text-zinc-400 font-mono mt-1">
          {subtitle}
        </span>
      )}
    </div>
  );
}

// ── Monthly Returns Heatmap ──
function MonthlyHeatmap({ data }: { data: Record<string, number> }) {
  if (!data || Object.keys(data).length === 0) return null;

  const months = [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
  ];
  const entries = Object.entries(data).sort();
  const years = [...new Set(entries.map(([k]) => k.split("-")[0]))];

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-xs font-mono">
        <thead>
          <tr className="text-zinc-500 dark:text-zinc-400 border-b border-border-subtle">
            <th className="px-3 py-2 text-left">Year</th>
            {months.map((m) => (
              <th key={m} className="px-2 py-2 text-center">
                {m}
              </th>
            ))}
            <th className="px-3 py-2 text-right">Total</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-border-subtle/40">
          {years.map((year) => {
            const yearEntries = entries.filter(([k]) => k.startsWith(year));
            const yearTotal = yearEntries.reduce((sum, [, v]) => sum + v, 0);
            return (
              <tr key={year} className="hover:bg-bg-hover/50">
                <td className="px-3 py-2 font-bold text-zinc-900 dark:text-zinc-100">
                  {year}
                </td>
                {months.map((_, mi) => {
                  const key = `${year}-${String(mi + 1).padStart(2, "0")}`;
                  const val = data[key];
                  const bg =
                    val === undefined
                      ? ""
                      : val > 3
                      ? "bg-emerald-500/25 text-emerald-700 dark:text-emerald-300 font-bold"
                      : val > 0
                      ? "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400"
                      : val > -3
                      ? "bg-rose-500/10 text-rose-600 dark:text-rose-400"
                      : "bg-rose-500/25 text-rose-700 dark:text-rose-300 font-bold";
                  return (
                    <td key={mi} className={`px-2 py-2 text-center rounded m-0.5 ${bg}`}>
                      {val !== undefined ? `${val > 0 ? "+" : ""}${val.toFixed(1)}%` : "–"}
                    </td>
                  );
                })}
                <td
                  className={`px-3 py-2 text-right font-bold ${
                    yearTotal >= 0
                      ? "text-emerald-600 dark:text-emerald-400"
                      : "text-rose-600 dark:text-rose-400"
                  }`}
                >
                  {yearTotal > 0 ? "+" : ""}
                  {yearTotal.toFixed(1)}%
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export default function BacktestPage() {
  const [period, setPeriod] = useState("1y");
  const [capital, setCapital] = useState(1000000);
  const [maxPositions, setMaxPositions] = useState(5);
  const [riskPerTrade, setRiskPerTrade] = useState(0.01);
  const [regimeFilter, setRegimeFilter] = useState(true);
  const [stocksLimit, setStocksLimit] = useState(50);
  const [feeSegment, setFeeSegment] = useState("intraday");

  // Strategy list & manual selection
  const [allStrategies, setAllStrategies] = useState<Strategy[]>([]);
  const [selectedCodes, setSelectedCodes] = useState<string[]>([]);
  const [strategySearch, setStrategySearch] = useState("");
  const [strategyCategory, setStrategyCategory] = useState("all");
  const [isStrategySelectorOpen, setIsStrategySelectorOpen] = useState(false);

  // Run & Status state
  const [running, setRunning] = useState(false);
  const [progress, setProgress] = useState("");
  const [results, setResults] = useState<BacktestResults | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Tabs & filters
  const [activeTab, setActiveTab] = useState<"overview" | "trades" | "strategies" | "monthly">("overview");
  const [tradeSort, setTradeSort] = useState<{ col: string; asc: boolean }>({ col: "pnl", asc: false });
  const [tradeFilter, setTradeFilter] = useState("");
  const [pageNumber, setPageNumber] = useState(1);
  const pageSize = 50;

  // Load available strategies
  useEffect(() => {
    api
      .getStrategies()
      .then((res) => {
        if (res?.strategies) {
          setAllStrategies(res.strategies);
          // Default select all KEEP strategies, or all if none marked
          const keepCodes = res.strategies
            .filter((s) => s.verdict === "KEEP")
            .map((s) => s.code);
          setSelectedCodes(keepCodes.length > 0 ? keepCodes : res.strategies.map((s) => s.code));
        }
      })
      .catch(() => {});
  }, []);

  // Load existing results on initial mount
  useEffect(() => {
    api
      .getBacktestResults()
      .then((res: any) => {
        if (res && !res.error && res.metrics) {
          setResults(res);
        }
      })
      .catch(() => {});
  }, []);

  // Poll status when running
  useEffect(() => {
    if (!running) return;
    const interval = setInterval(async () => {
      try {
        const status = await api.getBacktestStatus();
        if (status.progress) {
          setProgress(status.progress);
        }
        if (!status.running) {
          setRunning(false);
          const res: any = await api.getBacktestResults();
          if (res && !res.error && res.metrics) {
            setResults(res);
            setErrorMsg(null);
          } else if (res?.error) {
            setErrorMsg(res.error);
          }
        }
      } catch (e: any) {
        console.error(e);
      }
    }, 1500);
    return () => clearInterval(interval);
  }, [running]);

  const handleRun = async () => {
    setRunning(true);
    setProgress("Initializing portfolio backtester engine...");
    setErrorMsg(null);
    try {
      await api.runBacktest({
        period,
        capital,
        max_positions: maxPositions,
        risk_per_trade: riskPerTrade,
        regime_filter: regimeFilter,
        stocks_limit: stocksLimit,
        fee_segment: feeSegment,
        strategy_codes: selectedCodes.length > 0 ? selectedCodes : undefined,
      });
    } catch (err: any) {
      setRunning(false);
      setErrorMsg(err?.message || "Failed to start backtest run.");
    }
  };

  // Strategy selection helpers
  const handleSelectAll = () => {
    setSelectedCodes(allStrategies.map((s) => s.code));
  };

  const handleSelectKeepOnly = () => {
    const keep = allStrategies.filter((s) => s.verdict === "KEEP").map((s) => s.code);
    setSelectedCodes(keep.length > 0 ? keep : allStrategies.map((s) => s.code));
  };

  const handleDeselectAll = () => {
    setSelectedCodes([]);
  };

  const toggleStrategyCode = (code: string) => {
    setSelectedCodes((prev) =>
      prev.includes(code) ? prev.filter((c) => c !== code) : [...prev, code]
    );
  };

  const filteredStrategies = useMemo(() => {
    return allStrategies.filter((s) => {
      if (strategySearch && !s.name.toLowerCase().includes(strategySearch.toLowerCase()) && !s.code.toLowerCase().includes(strategySearch.toLowerCase())) {
        return false;
      }
      if (strategyCategory !== "all" && s.category?.toLowerCase() !== strategyCategory.toLowerCase()) {
        return false;
      }
      return true;
    });
  }, [allStrategies, strategySearch, strategyCategory]);

  const m = results?.metrics;
  const bm = results?.benchmark_metrics;

  // Filtered & sorted trade log
  const sortedTrades = useMemo(() => {
    if (!results?.trades) return [];
    return [...results.trades]
      .filter((t) => {
        if (!tradeFilter) return true;
        const q = tradeFilter.toLowerCase();
        return (
          t.symbol.toLowerCase().includes(q) ||
          t.strategy.toLowerCase().includes(q) ||
          t.strategy_code?.toLowerCase().includes(q)
        );
      })
      .sort((a, b) => {
        const va = (a as unknown as Record<string, unknown>)[tradeSort.col];
        const vb = (b as unknown as Record<string, unknown>)[tradeSort.col];
        if (typeof va === "number" && typeof vb === "number") {
          return tradeSort.asc ? va - vb : vb - va;
        }
        if (typeof va === "string" && typeof vb === "string") {
          return tradeSort.asc ? va.localeCompare(vb) : vb.localeCompare(va);
        }
        return 0;
      });
  }, [results?.trades, tradeFilter, tradeSort]);

  const totalPages = Math.ceil(sortedTrades.length / pageSize) || 1;
  const paginatedTrades = useMemo(() => {
    const start = (pageNumber - 1) * pageSize;
    return sortedTrades.slice(start, start + pageSize);
  }, [sortedTrades, pageNumber, pageSize]);

  return (
    <div className="space-y-6 animate-fade-in pb-12">
      {/* ── Header Strip ── */}
      <div className="glass-card p-6 border-border-subtle bg-gradient-to-r from-bg-card via-bg-card to-blue-500/[0.03]">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-3 flex-wrap">
              <h1 className="text-2xl font-extrabold text-zinc-900 dark:text-zinc-50 tracking-tight">
                Backtest & Research Lab
              </h1>
              <span className="px-2.5 py-0.5 rounded-full text-xs font-mono font-bold bg-blue-500/15 text-blue-600 dark:text-blue-400 border border-blue-500/30">
                Institutional Simulator
              </span>
            </div>
            <p className="text-xs text-zinc-500 dark:text-zinc-400 mt-1">
              Simulates live execution pipeline with multi-strategy deduplication, ATR risk sizing, NSE charges, and regime gating.
            </p>
          </div>

          <div className="flex items-center gap-3">
            {results?.timestamp && (
              <span className="text-xs font-mono text-zinc-500 dark:text-zinc-400">
                Last Run: {new Date(results.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
              </span>
            )}
            <button
              onClick={handleRun}
              disabled={running || selectedCodes.length === 0}
              className="btn-primary px-5 py-2.5 text-xs font-bold shadow-lg shadow-emerald-500/20 active:scale-95 cursor-pointer disabled:opacity-50"
            >
              {running ? "⏳ Simulating..." : "▶ Run Portfolio Backtest"}
            </button>
          </div>
        </div>
      </div>

      {/* ── Configuration Card ── */}
      <div className="glass-card p-6 border-border-subtle space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-xs font-bold text-zinc-900 dark:text-white uppercase tracking-wider">
            Simulation Parameters & Strategy Pool
          </h2>
          <span className="text-xs font-mono text-blue-600 dark:text-blue-400 font-bold">
            {selectedCodes.length} of {allStrategies.length} Strategies Selected
          </span>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
          {/* Period */}
          <div>
            <label className="text-[10px] font-bold text-zinc-500 dark:text-zinc-400 uppercase block mb-1">
              Historical Window
            </label>
            <div className="flex gap-1">
              {["6mo", "1y", "2y", "5y"].map((p) => (
                <button
                  key={p}
                  onClick={() => setPeriod(p)}
                  className={`flex-1 py-1.5 rounded-lg text-xs font-mono font-bold transition-all cursor-pointer ${
                    period === p
                      ? "bg-blue-600 text-white shadow-xs"
                      : "bg-bg-hover text-zinc-600 dark:text-zinc-400 hover:text-zinc-900 dark:hover:text-white"
                  }`}
                >
                  {p}
                </button>
              ))}
            </div>
          </div>

          {/* Capital */}
          <div>
            <label className="text-[10px] font-bold text-zinc-500 dark:text-zinc-400 uppercase block mb-1">
              Starting Capital (₹)
            </label>
            <input
              type="number"
              value={capital}
              onChange={(e) => setCapital(Number(e.target.value))}
              className="w-full px-3 py-1.5 rounded-lg bg-bg-hover border border-border-subtle text-xs font-mono text-zinc-900 dark:text-white focus:outline-none focus:border-blue-500"
            />
          </div>

          {/* Max Positions */}
          <div>
            <label className="text-[10px] font-bold text-zinc-500 dark:text-zinc-400 uppercase block mb-1">
              Max Open Positions
            </label>
            <input
              type="number"
              min={1}
              max={20}
              value={maxPositions}
              onChange={(e) => setMaxPositions(Number(e.target.value))}
              className="w-full px-3 py-1.5 rounded-lg bg-bg-hover border border-border-subtle text-xs font-mono text-zinc-900 dark:text-white focus:outline-none focus:border-blue-500"
            />
          </div>

          {/* Stock Universe */}
          <div>
            <label className="text-[10px] font-bold text-zinc-500 dark:text-zinc-400 uppercase block mb-1">
              Stock Universe
            </label>
            <select
              value={stocksLimit}
              onChange={(e) => setStocksLimit(Number(e.target.value))}
              className="w-full px-3 py-1.5 rounded-lg bg-bg-hover border border-border-subtle text-xs font-mono text-zinc-900 dark:text-white focus:outline-none focus:border-blue-500 cursor-pointer"
            >
              <option value={10}>Top 10 Nifty (Fast)</option>
              <option value={25}>Top 25 Nifty (Standard)</option>
              <option value={50}>Full Nifty 50 Universe</option>
            </select>
          </div>

          {/* Regime Filter */}
          <div>
            <label className="text-[10px] font-bold text-zinc-500 dark:text-zinc-400 uppercase block mb-1">
              Market Regime Filter
            </label>
            <button
              onClick={() => setRegimeFilter(!regimeFilter)}
              className={`w-full py-1.5 rounded-lg text-xs font-mono font-bold transition-all cursor-pointer border ${
                regimeFilter
                  ? "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border-emerald-500/30"
                  : "bg-rose-500/15 text-rose-600 dark:text-rose-400 border-rose-500/30"
              }`}
            >
              {regimeFilter ? "✓ Regime Gated" : "✕ Unrestricted"}
            </button>
          </div>

          {/* Fee Model */}
          <div>
            <label className="text-[10px] font-bold text-zinc-500 dark:text-zinc-400 uppercase block mb-1">
              Fee Segment
            </label>
            <select
              value={feeSegment}
              onChange={(e) => setFeeSegment(e.target.value)}
              className="w-full px-3 py-1.5 rounded-lg bg-bg-hover border border-border-subtle text-xs font-mono text-zinc-900 dark:text-white focus:outline-none focus:border-blue-500 cursor-pointer"
            >
              <option value="intraday">NSE Intraday (₹15 / order)</option>
              <option value="delivery">NSE Delivery (0 brokerage)</option>
            </select>
          </div>
        </div>

        {/* ── Strategy Picker Accordion / Selector ── */}
        <div className="pt-2 border-t border-border-subtle">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <button
              onClick={() => setIsStrategySelectorOpen(!isStrategySelectorOpen)}
              className="flex items-center gap-2 text-xs font-bold text-zinc-800 dark:text-zinc-200 hover:text-blue-500 transition-colors cursor-pointer"
            >
              <span>{isStrategySelectorOpen ? "▼" : "▶"}</span>
              <span>Select Strategies to Include ({selectedCodes.length}/{allStrategies.length})</span>
            </button>

            <div className="flex items-center gap-2">
              <button
                onClick={handleSelectKeepOnly}
                className="px-2.5 py-1 rounded-lg text-[10px] font-mono font-bold bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 hover:bg-emerald-500/25 border border-emerald-500/25 cursor-pointer transition-all"
              >
                KEEP Only
              </button>
              <button
                onClick={handleSelectAll}
                className="px-2.5 py-1 rounded-lg text-[10px] font-mono font-bold bg-bg-hover text-zinc-700 dark:text-zinc-300 hover:bg-bg-card border border-border-subtle cursor-pointer transition-all"
              >
                Select All
              </button>
              <button
                onClick={handleDeselectAll}
                className="px-2.5 py-1 rounded-lg text-[10px] font-mono font-bold bg-rose-500/15 text-rose-600 dark:text-rose-400 hover:bg-rose-500/25 border border-rose-500/25 cursor-pointer transition-all"
              >
                Clear
              </button>
            </div>
          </div>

          {isStrategySelectorOpen && (
            <div className="mt-3 p-4 rounded-xl bg-bg-hover/40 border border-border-subtle space-y-3 animate-fade-in">
              <div className="flex flex-col sm:flex-row items-center gap-3">
                <input
                  type="text"
                  placeholder="Search algorithms..."
                  value={strategySearch}
                  onChange={(e) => setStrategySearch(e.target.value)}
                  className="w-full sm:w-64 px-3 py-1.5 rounded-lg bg-bg-card border border-border-subtle text-xs font-mono text-zinc-900 dark:text-white placeholder-zinc-400 focus:outline-none"
                />
                <div className="flex items-center gap-1.5 overflow-x-auto w-full font-mono text-[10px]">
                  {["all", "core", "pa", "indicator", "hybrid", "factor", "options"].map((cat) => (
                    <button
                      key={cat}
                      onClick={() => setStrategyCategory(cat)}
                      className={`px-2.5 py-1 rounded-md uppercase font-bold transition-all cursor-pointer ${
                        strategyCategory === cat
                          ? "bg-zinc-900 dark:bg-zinc-100 text-white dark:text-zinc-900"
                          : "bg-bg-card text-zinc-500 hover:text-zinc-800 dark:hover:text-zinc-200"
                      }`}
                    >
                      {cat}
                    </button>
                  ))}
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5 max-h-64 overflow-y-auto pr-1">
                {filteredStrategies.map((s) => {
                  const isSelected = selectedCodes.includes(s.code);
                  const isKeep = s.verdict === "KEEP";
                  return (
                    <div
                      key={s.code}
                      onClick={() => toggleStrategyCode(s.code)}
                      className={`p-2.5 rounded-xl border flex items-center justify-between cursor-pointer transition-all select-none ${
                        isSelected
                          ? "bg-emerald-500/[0.05] border-emerald-500/40"
                          : "bg-bg-card border-border-subtle opacity-60 hover:opacity-100"
                      }`}
                    >
                      <div className="flex items-center gap-2 min-w-0">
                        <input
                          type="checkbox"
                          checked={isSelected}
                          onChange={() => {}}
                          className="strategy-checkbox cursor-pointer"
                        />
                        <div className="truncate">
                          <span className="text-xs font-bold text-zinc-900 dark:text-zinc-100 block truncate">
                            {s.name}
                          </span>
                          <span className="text-[10px] font-mono text-zinc-500 dark:text-zinc-400">
                            {s.code} · {s.category}
                          </span>
                        </div>
                      </div>
                      {isKeep && (
                        <span className="text-[9px] px-1.5 py-0.5 rounded font-mono font-bold bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 flex-shrink-0">
                          KEEP
                        </span>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>

        {/* Running progress indicator */}
        {running && (
          <div className="p-4 rounded-xl bg-blue-500/10 border border-blue-500/20 space-y-2 animate-fade-in">
            <div className="flex items-center justify-between text-xs font-mono text-blue-600 dark:text-blue-400">
              <span className="flex items-center gap-2">
                <span className="w-2 h-2 rounded-full bg-blue-500 animate-ping" />
                {progress || "Executing multi-asset quantitative simulation..."}
              </span>
              <span className="font-bold">In Progress</span>
            </div>
            <div className="w-full h-2 rounded-full bg-bg-card overflow-hidden">
              <div className="h-full bg-gradient-to-r from-blue-500 to-emerald-500 animate-pulse w-full" />
            </div>
          </div>
        )}

        {/* Error message */}
        {errorMsg && (
          <div className="p-4 rounded-xl bg-rose-500/10 border border-rose-500/20 text-xs font-mono text-rose-600 dark:text-rose-400 flex items-center justify-between">
            <span>⚠️ {errorMsg}</span>
            <button onClick={() => setErrorMsg(null)} className="cursor-pointer font-bold">✕</button>
          </div>
        )}
      </div>

      {/* ── Results Panel ── */}
      {results && m && (
        <div className="space-y-6">
          {/* Tab Navigation */}
          <div className="flex items-center gap-1.5 bg-bg-card p-1.5 rounded-xl border border-border-subtle font-mono text-xs w-fit">
            {[
              { id: "overview", label: "📊 Portfolio Overview" },
              { id: "trades", label: `📋 Trade Ledger (${results.trades?.length || 0})` },
              { id: "strategies", label: "⚔️ Per-Strategy Breakdown" },
              { id: "monthly", label: "📅 Monthly Heatmap" },
            ].map((tab) => (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id as any)}
                className={`px-3.5 py-1.5 rounded-lg font-bold transition-all cursor-pointer ${
                  activeTab === tab.id
                    ? "bg-zinc-900 dark:bg-zinc-100 text-white dark:text-zinc-900 shadow-xs"
                    : "text-zinc-500 hover:text-zinc-900 dark:hover:text-white"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          {/* ══ TAB: OVERVIEW ══ */}
          {activeTab === "overview" && (
            <div className="space-y-6">
              {/* Primary Stat Grid */}
              <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-3">
                <MetricCard
                  label="CAGR"
                  value={`${(m.cagr || 0).toFixed(1)}%`}
                  isPositive={(m.cagr || 0) > 0}
                />
                <MetricCard
                  label="Sharpe Ratio"
                  value={(m.sharpe || 0).toFixed(2)}
                  isPositive={(m.sharpe || 0) >= 1.0}
                />
                <MetricCard
                  label="Sortino Ratio"
                  value={(m.sortino || 0).toFixed(2)}
                  isPositive={(m.sortino || 0) >= 1.5}
                />
                <MetricCard
                  label="Max Drawdown"
                  value={`${(m.max_drawdown || 0).toFixed(1)}%`}
                  isPositive={(m.max_drawdown || 0) > -15}
                />
                <MetricCard
                  label="Win Rate"
                  value={`${(m.win_rate || 0).toFixed(1)}%`}
                  isPositive={(m.win_rate || 0) >= 50}
                />
                <MetricCard
                  label="Profit Factor"
                  value={(m.profit_factor || 0).toFixed(2)}
                  isPositive={(m.profit_factor || 0) >= 1.3}
                />
                <MetricCard
                  label="Total Trades"
                  value={String(m.total_trades || 0)}
                  subtitle={`₹${(m.total_fees || 0).toLocaleString()} fees`}
                />
                <MetricCard
                  label="Net P&L"
                  value={formatCurrency(m.total_pnl || 0)}
                  isPositive={(m.total_pnl || 0) >= 0}
                />
              </div>

              {/* Equity Curve Chart */}
              <div className="glass-card p-6 border-border-subtle">
                <div className="flex items-center justify-between mb-4">
                  <div>
                    <h3 className="text-base font-bold text-zinc-900 dark:text-white">
                      Portfolio Cumulative Growth vs Nifty 50 Benchmark
                    </h3>
                    <p className="text-xs text-zinc-500 dark:text-zinc-400 mt-0.5">
                      Mark-to-market equity trajectory incorporating verified transaction fees and slippage.
                    </p>
                  </div>
                  {bm && (
                    <span className="text-xs font-mono font-bold text-emerald-600 dark:text-emerald-400">
                      Alpha: +{((m.cagr || 0) - (bm.cagr || 0)).toFixed(1)}% vs Nifty
                    </span>
                  )}
                </div>

                <div className="h-[300px] w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={results.equity_curve || []} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                      <defs>
                        <linearGradient id="backtestEquityGrad" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#3b82f6" stopOpacity={0.35} />
                          <stop offset="95%" stopColor="#3b82f6" stopOpacity={0.0} />
                        </linearGradient>
                      </defs>
                      <XAxis dataKey="date" stroke="#71717a" fontSize={11} tickLine={false} axisLine={false} />
                      <YAxis
                        stroke="#71717a"
                        fontSize={11}
                        tickLine={false}
                        axisLine={false}
                        tickFormatter={(val) => `₹${(val / 100000).toFixed(1)}L`}
                        domain={["auto", "auto"]}
                      />
                      <Tooltip
                        content={({ active, payload, label }) => {
                          if (active && payload && payload.length) {
                            return (
                              <div className="bg-bg-card p-3 rounded-xl border border-border-subtle shadow-xl text-xs font-mono">
                                <p className="text-zinc-500 dark:text-zinc-400 font-bold">{label}</p>
                                <p className="text-blue-600 dark:text-blue-400 font-extrabold text-sm mt-1">
                                  Portfolio: {formatCurrency(payload[0].value as number)}
                                </p>
                                {payload[1] && (
                                  <p className="text-zinc-500 font-semibold text-xs mt-0.5">
                                    Nifty50: {formatCurrency(payload[1].value as number)}
                                  </p>
                                )}
                              </div>
                            );
                          }
                          return null;
                        }}
                      />
                      <Area
                        type="monotone"
                        dataKey="equity"
                        stroke="#3b82f6"
                        strokeWidth={2.5}
                        fillOpacity={1}
                        fill="url(#backtestEquityGrad)"
                      />
                      {bm && (
                        <Area
                          type="monotone"
                          dataKey="benchmark"
                          stroke="#71717a"
                          strokeWidth={1.5}
                          strokeDasharray="4 4"
                          fillOpacity={0}
                        />
                      )}
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </div>

              {/* Regime Breakdown Grid */}
              {results.regime_performance && results.regime_performance.length > 0 && (
                <div className="glass-card p-6 border-border-subtle">
                  <h3 className="text-sm font-bold text-zinc-900 dark:text-white uppercase tracking-wider mb-3">
                    Performance Segmented by Regime
                  </h3>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                    {results.regime_performance.map((r) => (
                      <div key={r.regime} className="p-4 rounded-xl bg-bg-hover border border-border-subtle font-mono">
                        <div className="text-xs font-bold text-zinc-500 capitalize mb-1">
                          {r.regime === "trending_up" ? "🟢 Bull Trending" : r.regime === "trending_down" ? "🔴 Bear Trending" : r.regime === "ranging" ? "🟡 Range-Bound" : "⚡ High Volatility"}
                        </div>
                        <div className="text-lg font-extrabold text-zinc-900 dark:text-white">{r.total_trades} Trades</div>
                        <div className={`text-xs font-bold mt-1 ${r.total_pnl >= 0 ? "text-emerald-600 dark:text-emerald-400" : "text-rose-600 dark:text-rose-400"}`}>
                          {r.total_pnl >= 0 ? "+" : ""}{formatCurrency(r.total_pnl)} · {r.win_rate}% Win
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {/* ══ TAB: TRADES ══ */}
          {activeTab === "trades" && (
            <div className="glass-card p-6 border-border-subtle space-y-4">
              <div className="flex flex-col sm:flex-row items-center justify-between gap-3">
                <h3 className="text-sm font-bold text-zinc-900 dark:text-white uppercase tracking-wider">
                  Executed Trades ({sortedTrades.length})
                </h3>
                <input
                  type="text"
                  placeholder="Filter by symbol, code, or strategy..."
                  value={tradeFilter}
                  onChange={(e) => {
                    setTradeFilter(e.target.value);
                    setPageNumber(1);
                  }}
                  className="w-full sm:w-72 px-3 py-1.5 rounded-lg bg-bg-hover border border-border-subtle text-xs font-mono text-zinc-900 dark:text-white placeholder-zinc-400 focus:outline-none"
                />
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-xs font-mono">
                  <thead>
                    <tr className="text-zinc-500 dark:text-zinc-400 border-b border-border-subtle">
                      <th className="pb-3 text-left">Date</th>
                      <th className="pb-3 text-left">Symbol</th>
                      <th className="pb-3 text-left">Strategy</th>
                      <th className="pb-3 text-left">Dir</th>
                      <th className="pb-3 text-right">Entry</th>
                      <th className="pb-3 text-right">Exit</th>
                      <th className="pb-3 text-right">Qty</th>
                      <th className="pb-3 text-right">P&L (₹)</th>
                      <th className="pb-3 text-right">Return %</th>
                      <th className="pb-3 text-center">Exit Reason</th>
                      <th className="pb-3 text-center">Regime</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border-subtle/40">
                    {paginatedTrades.map((t) => (
                      <tr key={t.trade_id} className="hover:bg-bg-hover/50 transition-colors">
                        <td className="py-2.5 text-zinc-500">{t.entry_date?.slice(0, 10)}</td>
                        <td className="py-2.5 font-bold text-zinc-900 dark:text-zinc-100">{t.symbol?.replace(".NS", "")}</td>
                        <td className="py-2.5 text-zinc-600 dark:text-zinc-300 max-w-[140px] truncate">{t.strategy}</td>
                        <td className="py-2.5">
                          <span className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                            t.direction === "long" ? "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400" : "bg-rose-500/15 text-rose-600 dark:text-rose-400"
                          }`}>
                            {t.direction?.toUpperCase()}
                          </span>
                        </td>
                        <td className="py-2.5 text-right text-zinc-600 dark:text-zinc-300">₹{t.entry_price?.toFixed(1)}</td>
                        <td className="py-2.5 text-right text-zinc-600 dark:text-zinc-300">₹{t.exit_price?.toFixed(1)}</td>
                        <td className="py-2.5 text-right text-zinc-500">{t.qty}</td>
                        <td className={`py-2.5 text-right font-bold ${t.pnl >= 0 ? "text-emerald-600 dark:text-emerald-400" : "text-rose-600 dark:text-rose-400"}`}>
                          {t.pnl >= 0 ? "+" : ""}{formatCurrency(t.pnl || 0)}
                        </td>
                        <td className={`py-2.5 text-right font-bold ${t.pnl_pct >= 0 ? "text-emerald-600 dark:text-emerald-400" : "text-rose-600 dark:text-rose-400"}`}>
                          {t.pnl_pct >= 0 ? "+" : ""}{(t.pnl_pct || 0).toFixed(2)}%
                        </td>
                        <td className="py-2.5 text-center">
                          <span className="px-1.5 py-0.5 rounded text-[10px] bg-bg-hover text-zinc-600 dark:text-zinc-400 uppercase font-bold">
                            {t.exit_reason || "SIGNAL"}
                          </span>
                        </td>
                        <td className="py-2.5 text-center text-zinc-500 capitalize">{t.regime?.replace("_", " ")}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {/* Pagination */}
              {totalPages > 1 && (
                <div className="flex items-center justify-between pt-3 border-t border-border-subtle font-mono text-xs text-zinc-500">
                  <span>Page {pageNumber} of {totalPages}</span>
                  <div className="flex gap-1.5">
                    <button
                      disabled={pageNumber === 1}
                      onClick={() => setPageNumber((p) => Math.max(1, p - 1))}
                      className="px-3 py-1 rounded bg-bg-hover disabled:opacity-30 cursor-pointer"
                    >
                      Previous
                    </button>
                    <button
                      disabled={pageNumber === totalPages}
                      onClick={() => setPageNumber((p) => Math.min(totalPages, p + 1))}
                      className="px-3 py-1 rounded bg-bg-hover disabled:opacity-30 cursor-pointer"
                    >
                      Next
                    </button>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* ══ TAB: STRATEGIES ══ */}
          {activeTab === "strategies" && results.per_strategy && (
            <div className="glass-card p-6 border-border-subtle space-y-3">
              <h3 className="text-sm font-bold text-zinc-900 dark:text-white uppercase tracking-wider mb-4">
                Strategy Performance Contribution
              </h3>
              <div className="space-y-2">
                {results.per_strategy.map((s) => (
                  <div
                    key={s.code}
                    className="p-3.5 rounded-xl bg-bg-hover border border-border-subtle flex flex-col sm:flex-row sm:items-center justify-between gap-3 font-mono text-xs"
                  >
                    <div className="w-64 min-w-0">
                      <span className="font-bold text-zinc-900 dark:text-white block truncate">{s.strategy}</span>
                      <span className="text-[10px] text-zinc-500">{s.code}</span>
                    </div>
                    <div className="flex items-center gap-6">
                      <span className="text-zinc-500">{s.total_trades} trades</span>
                      <span className={`font-bold ${s.win_rate >= 50 ? "text-emerald-600 dark:text-emerald-400" : "text-rose-600 dark:text-rose-400"}`}>
                        {s.win_rate}% Win Rate
                      </span>
                      <span className={`font-extrabold text-sm ${s.total_pnl >= 0 ? "text-emerald-600 dark:text-emerald-400" : "text-rose-600 dark:text-rose-400"}`}>
                        {s.total_pnl >= 0 ? "+" : ""}{formatCurrency(s.total_pnl)}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* ══ TAB: MONTHLY ══ */}
          {activeTab === "monthly" && (
            <div className="glass-card p-6 border-border-subtle space-y-4">
              <h3 className="text-sm font-bold text-zinc-900 dark:text-white uppercase tracking-wider">
                Monthly Return Matrix
              </h3>
              <MonthlyHeatmap data={results.monthly_returns || {}} />
            </div>
          )}
        </div>
      )}

      {/* Empty State */}
      {!results && !running && (
        <div className="glass-card p-12 text-center border-border-subtle space-y-3">
          <div className="w-16 h-16 rounded-2xl bg-blue-500/10 flex items-center justify-center mx-auto text-2xl">
            📈
          </div>
          <h3 className="text-base font-bold text-zinc-900 dark:text-white">
            Ready to Simulate Full Quantitative Portfolio
          </h3>
          <p className="text-xs text-zinc-500 dark:text-zinc-400 max-w-md mx-auto">
            Choose your parameters and selected algorithms above, then click &quot;Run Portfolio Backtest&quot; to inspect real walk-forward performance.
          </p>
        </div>
      )}
    </div>
  );
}

"use client";

import { useEffect, useState, useMemo, useCallback } from "react";
import Link from "next/link";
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
  type SystemStatus,
  type Performance,
  type Trade,
  type Strategy,
  type RankedStock,
} from "@/lib/api";

const DEFAULT_EQUITY_BASE = [
  { date: "Day 1", equity: 1400000 },
  { date: "Day 2", equity: 1400000 },
  { date: "Day 3", equity: 1400000 },
  { date: "Day 4", equity: 1400000 },
  { date: "Today", equity: 1400000 },
];

export default function CommandCenter() {
  const [liveTicker, setLiveTicker] = useState<Array<{ symbol: string; price: number; chg: number }>>([]);
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [perf, setPerf] = useState<Performance | null>(null);
  const [recentTrades, setRecentTrades] = useState<Trade[]>([]);
  const [strategies, setStrategies] = useState<Strategy[]>([]);
  const [rankedUniverse, setRankedUniverse] = useState<RankedStock[]>([]);
  const [equityCurveData, setEquityCurveData] = useState<Array<{ date: string; equity: number }>>(DEFAULT_EQUITY_BASE);
  const [brokerHealth, setBrokerHealth] = useState<{ broker: string; status: string; connected: boolean; message: string } | null>(null);
  const [loading, setLoading] = useState(true);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [lastUpdated, setLastUpdated] = useState<string>("");
  const [chartView, setChartView] = useState<"LIVE" | "HISTORICAL">("LIVE");

  const loadData = useCallback(async (isManual = false) => {
    if (isManual) setIsRefreshing(true);
    try {
      const [s, p, t, strats, qRank, eqRes, healthRes, tickRes] = await Promise.all([
        api.getStatus().catch(() => null),
        api.getPerformance().catch(() => null),
        api.getTrades(undefined, 10).catch(() => ({ trades: [] })),
        api.getStrategies().catch(() => ({ strategies: [] })),
        api.getQuantRankedUniverse().catch(() => null),
        api.getPortfolioEquity().catch(() => null),
        api.getBrokerHealth().catch(() => null),
        api.getMarketTicker().catch(() => null),
      ]);
      if (s) setStatus(s);
      if (p) setPerf(p);
      setRecentTrades(t?.trades || []);
      setStrategies(strats?.strategies || []);
      if (qRank?.universe && qRank.universe.length > 0) setRankedUniverse(qRank.universe);
      if (eqRes?.equity_curve && eqRes.equity_curve.length > 0) setEquityCurveData(eqRes.equity_curve);
      if (healthRes?.health) setBrokerHealth(healthRes.health);
      if (tickRes?.ticker && tickRes.ticker.length > 0) setLiveTicker(tickRes.ticker);
      const now = new Date();
      setLastUpdated(now.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: true }));
      if (isManual) {
        await new Promise((r) => setTimeout(r, 450));
      }
    } catch (err) {
    } finally {
      setLoading(false);
      if (isManual) setIsRefreshing(false);
    }
  }, []);

  useEffect(() => {
    loadData(false);
    const interval = setInterval(() => loadData(false), 10000);
    return () => clearInterval(interval);
  }, [loadData]);

  const enabledStrategies = strategies.filter((s) => s.enabled);
  const enabledCount = enabledStrategies.length;
  const totalAllocated = enabledStrategies.reduce((sum, s) => sum + (s.budget || 100000), 0);
  const totalCapital = status?.capital || 1000000;

  const liveRealizedPnL = perf?.total_pnl ?? 0;
  const isLiveProfit = liveRealizedPnL >= 0;

  const displayEquityPoints = useMemo(() => {
    if (chartView === "LIVE") {
      const currentVal = totalCapital + liveRealizedPnL;
      return [
        { date: "09:15", equity: totalCapital },
        { date: "11:00", equity: totalCapital },
        { date: "13:00", equity: totalCapital },
        { date: "14:30", equity: totalCapital },
        { date: "Now", equity: currentVal },
      ];
    }
    return equityCurveData.length > 0 ? equityCurveData : [
      { date: "Day 1", equity: totalCapital },
      { date: "Day 2", equity: totalCapital },
      { date: "Day 3", equity: totalCapital },
      { date: "Day 4", equity: totalCapital },
      { date: "Today", equity: totalCapital },
    ];
  }, [chartView, equityCurveData, totalCapital, liveRealizedPnL]);

  return (
    <div className="space-y-5 animate-fade-in pb-12">
      {/* ── Live Nifty Real-Time Ticker Ribbon ── */}
      {liveTicker.length > 0 && (
        <div className="w-full overflow-hidden bg-bg-card/70 border border-border-subtle py-2 rounded-xl shadow-xs backdrop-blur-md">
          <div className="ticker-track flex items-center gap-8">
            {[...liveTicker, ...liveTicker].map((tick, i) => {
              const isPos = tick.chg >= 0;
              return (
                <div key={i} className="flex items-center gap-2 text-xs font-mono whitespace-nowrap">
                  <span className="font-bold text-zinc-900 dark:text-zinc-100">{tick.symbol}</span>
                  <span className="text-zinc-600 dark:text-zinc-400 font-semibold">₹{tick.price.toFixed(1)}</span>
                  <span
                    className={`font-bold px-1.5 py-0.5 rounded text-[10px] ${
                      isPos
                        ? "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30"
                        : "bg-rose-500/15 text-rose-600 dark:text-rose-400 border border-rose-500/30"
                    }`}
                  >
                    {isPos ? "+" : ""}
                    {tick.chg.toFixed(2)}%
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* ── Terminal Header Strip ── */}
      <div className="glass-card p-6 border-border-subtle bg-gradient-to-r from-bg-card via-bg-card to-indigo-500/[0.03]">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-3 flex-wrap">
              <h1 className="text-2xl lg:text-3xl font-extrabold text-zinc-900 dark:text-zinc-50 tracking-tight">
                ProfitMax Quant Terminal
              </h1>
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-mono font-bold bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30">
                <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse"></span>
                ENGINE v6.0
              </span>
            </div>
            <p className="text-xs text-zinc-600 dark:text-zinc-400 mt-1.5">
              {enabledCount} active algorithms on NSE Nifty 50 · {status?.regime?.replace("_", " ").toUpperCase() || "SCANNING"} regime
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={() => loadData(true)}
              disabled={isRefreshing}
              title="Refresh all terminal data"
              className="flex items-center gap-2 px-3.5 py-2 rounded-xl bg-bg-card hover:bg-bg-hover border border-border-subtle hover:border-indigo-500/40 text-xs font-mono font-bold text-zinc-700 dark:text-zinc-200 hover:text-indigo-600 dark:hover:text-indigo-400 transition-all cursor-pointer shadow-xs active:scale-95 disabled:opacity-60"
            >
              <svg
                className={`w-3.5 h-3.5 ${isRefreshing ? "animate-spin text-indigo-500" : ""}`}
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
                <span className="hidden sm:inline text-[10px] text-zinc-400 font-normal">
                  {lastUpdated}
                </span>
              )}
            </button>
            <Link href="/trading" className="btn-primary px-4 py-2 text-xs cursor-pointer shadow-md active:scale-95">
              ⚡ Live Execution
            </Link>
          </div>
        </div>
      </div>

      {/* ── 4 Primary Live Metric Stat Cards ── */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {/* Card 1: Real Live Session P&L */}
        <div className="glass-card p-5 border-border-subtle flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-2">
              <span className="text-[11px] font-bold uppercase tracking-wider text-zinc-500 dark:text-zinc-400">
                Session P&L
              </span>
              <span className="px-1.5 py-0.5 rounded text-[10px] font-mono font-bold bg-bg-hover text-zinc-700 dark:text-zinc-300 border border-border-subtle">
                Realized
              </span>
            </div>
            <div className={`stat-number text-2xl lg:text-3xl font-extrabold ${isLiveProfit ? "text-emerald-600 dark:text-emerald-400" : "text-rose-600 dark:text-rose-400"}`}>
              {isLiveProfit ? "+" : ""}{formatCurrency(liveRealizedPnL)}
            </div>
          </div>
          <div className="text-[11px] text-zinc-500 dark:text-zinc-400 mt-2 font-mono flex items-center justify-between pt-2 border-t border-border-subtle">
            <span>Trades:</span>
            <span className="font-bold text-zinc-800 dark:text-zinc-200">{perf?.total_trades || 0}</span>
          </div>
        </div>

        {/* Card 2: Market Regime */}
        <div className="glass-card p-5 border-border-subtle flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-2">
              <span className="text-[11px] font-bold uppercase tracking-wider text-zinc-500 dark:text-zinc-400">
                Market Regime
              </span>
              <span className="w-2.5 h-2.5 rounded-full bg-cyan-500 animate-pulse" />
            </div>
            <div className="stat-number text-xl lg:text-2xl font-bold text-cyan-600 dark:text-cyan-400">
              {status?.regime ? status.regime.replace("_", " ").toUpperCase() : "SCANNING"}
            </div>
          </div>
          <div className="text-[11px] text-zinc-500 dark:text-zinc-400 mt-2 font-mono flex items-center justify-between pt-2 border-t border-border-subtle">
            <span>Circuit Breaker:</span>
            <span className={`font-bold ${status?.circuit_breaker?.can_trade !== false ? "text-emerald-600 dark:text-emerald-400" : "text-rose-600 dark:text-rose-400"}`}>
              {status?.circuit_breaker?.can_trade !== false ? "OK" : "TRIPPED"}
            </span>
          </div>
        </div>

        {/* Card 3: Capital */}
        <div className="glass-card p-5 border-border-subtle flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-2">
              <span className="text-[11px] font-bold uppercase tracking-wider text-zinc-500 dark:text-zinc-400">
                Base Capital
              </span>
              <span className="px-1.5 py-0.5 rounded text-[10px] font-mono font-bold bg-blue-500/15 text-blue-600 dark:text-blue-400 border border-blue-500/25">
                HRP Alloc
              </span>
            </div>
            <div className="stat-number text-xl lg:text-2xl font-bold text-blue-600 dark:text-blue-400">
              {formatCurrency(totalCapital)}
            </div>
          </div>
          <div className="text-[11px] text-zinc-500 dark:text-zinc-400 mt-2 font-mono truncate pt-2 border-t border-border-subtle">
            {enabledCount > 0
              ? `₹${(totalAllocated / 100000).toFixed(2)}L across ${enabledCount} strategies`
              : `${strategies.length || 0} strategies registered`}
          </div>
        </div>

        {/* Card 4: Win Rate & Profit Factor */}
        <div className="glass-card p-5 border-border-subtle flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-2">
              <span className="text-[11px] font-bold uppercase tracking-wider text-zinc-500 dark:text-zinc-400">
                Win Rate
              </span>
              <span className="text-[10px] font-mono font-bold text-emerald-500">
                PF {perf?.profit_factor?.toFixed(2) || "—"}
              </span>
            </div>
            <div className={`stat-number text-xl lg:text-2xl font-bold ${(perf?.win_rate || 0) >= 50 ? "text-emerald-600 dark:text-emerald-400" : "text-rose-600 dark:text-rose-400"}`}>
              {perf?.win_rate?.toFixed(1) || "0.0"}%
            </div>
          </div>
          <div className="text-[11px] text-zinc-500 dark:text-zinc-400 mt-2 font-mono flex items-center justify-between pt-2 border-t border-border-subtle">
            <span>Avg Win / Loss:</span>
            <span className="font-bold text-zinc-800 dark:text-zinc-200">
              {formatCurrency(perf?.avg_win || 0)} / {formatCurrency(perf?.avg_loss || 0)}
            </span>
          </div>
        </div>
      </div>

      {/* ── Main Charts & Alpha Matrix Grid ── */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        {/* Equity Growth AreaChart */}
        <div className="glass-card p-6 lg:col-span-2 flex flex-col justify-between">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4">
            <div>
              <h2 className="text-base lg:text-lg font-bold text-zinc-900 dark:text-zinc-50 tracking-tight">
                {chartView === "LIVE" ? "Live Equity Tracker" : "Historical Portfolio Trajectory"}
              </h2>
              <p className="text-xs text-zinc-500 dark:text-zinc-400 mt-0.5">
                {chartView === "LIVE"
                  ? "Real-time capital tracking for active session."
                  : "Walk-forward backtest equity curve."}
              </p>
            </div>
            <div className="flex items-center gap-1 bg-bg-hover p-1 rounded-xl border border-border-subtle font-mono text-xs">
              <button
                onClick={() => setChartView("LIVE")}
                className={`px-3 py-1 rounded-lg font-bold transition-all cursor-pointer ${
                  chartView === "LIVE"
                    ? "bg-emerald-500 text-black shadow-xs"
                    : "text-zinc-600 dark:text-zinc-400 hover:text-zinc-900 dark:hover:text-white"
                }`}
              >
                ● Live
              </button>
              <button
                onClick={() => setChartView("HISTORICAL")}
                className={`px-3 py-1 rounded-lg font-bold transition-all cursor-pointer ${
                  chartView === "HISTORICAL"
                    ? "bg-blue-600 text-white shadow-xs"
                    : "text-zinc-600 dark:text-zinc-400 hover:text-zinc-900 dark:hover:text-white"
                }`}
              >
                📊 Historical
              </button>
            </div>
          </div>

          <div className="h-[280px] w-full mt-2">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={displayEquityPoints} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                <defs>
                  <linearGradient id="equityGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#10b981" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#10b981" stopOpacity={0.0} />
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
                          <p className="text-emerald-600 dark:text-emerald-400 font-extrabold text-sm mt-1">
                            Equity: {formatCurrency(payload[0].value as number)}
                          </p>
                        </div>
                      );
                    }
                    return null;
                  }}
                />
                <Area
                  type="monotone"
                  dataKey="equity"
                  stroke="#10b981"
                  strokeWidth={2.5}
                  fillOpacity={1}
                  fill="url(#equityGrad)"
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Top-Decile Alpha Matrix */}
        <div className="glass-card p-6 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-3">
              <div>
                <h2 className="text-base font-bold text-zinc-900 dark:text-zinc-50 tracking-tight flex items-center gap-2">
                  Alpha Matrix
                  <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-purple-500/15 text-purple-600 dark:text-purple-400 border border-purple-500/25">
                    Top Decile
                  </span>
                </h2>
                <p className="text-[11px] text-zinc-500 dark:text-zinc-400 mt-0.5">
                  Multi-factor ranked Nifty 50 stocks.
                </p>
              </div>
            </div>

            <div className="space-y-2 max-h-[290px] overflow-y-auto pr-1">
              {rankedUniverse.slice(0, 6).map((item, idx) => {
                const isPosMom = item.momentum >= 0;
                return (
                  <div
                    key={idx}
                    className="p-2.5 rounded-xl bg-bg-hover border border-border-subtle flex items-center justify-between hover:border-purple-500/40 transition-all font-mono"
                  >
                    <div className="flex items-center gap-2.5">
                      <span className="w-5 text-center text-xs font-bold text-zinc-400">#{idx + 1}</span>
                      <div>
                        <span className="text-xs font-bold text-zinc-900 dark:text-zinc-100 block">{item.symbol}</span>
                        <span className="text-[10px] text-zinc-500 dark:text-zinc-400">
                          Mom: <span className={isPosMom ? "text-emerald-600 dark:text-emerald-400 font-bold" : "text-rose-600 dark:text-rose-400 font-bold"}>
                            {isPosMom ? "+" : ""}{item.momentum}%
                          </span> · Vol: {item.vol_ratio}x
                        </span>
                      </div>
                    </div>
                    <div className="text-right">
                      <span className="text-xs font-bold text-purple-600 dark:text-purple-400 block">
                        {item.score.toFixed(1)} pts
                      </span>
                      <span className="text-[9px] px-1.5 py-0.2 rounded font-bold bg-emerald-500/15 text-emerald-600 dark:text-emerald-400">
                        {item.tier}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
          <div className="pt-3 border-t border-border-subtle mt-3 flex justify-between text-[11px] text-zinc-500 dark:text-zinc-400 font-mono">
            <span>ATR Volatility Sizing</span>
            <span className="text-emerald-600 dark:text-emerald-400 font-bold">1% Risk/Trade</span>
          </div>
        </div>
      </div>

      {/* ── Quick Navigation Workspace Cards ── */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        {[
          { href: "/strategies", icon: "🧪", title: "Strategy Lab", desc: `${enabledCount} active / ${strategies.length} total`, color: "purple" },
          { href: "/positions", icon: "📊", title: "Positions", desc: `${recentTrades.length} recent trades`, color: "blue" },
          { href: "/risk", icon: "🛡️", title: "Risk Monitor", desc: "Circuit breaker & limits", color: "rose" },
          { href: "/backtest", icon: "📈", title: "Backtest Lab", desc: "Run portfolio simulations", color: "amber" },
        ].map((card) => (
          <Link
            key={card.href}
            href={card.href}
            className="glass-card p-4 border-border-subtle hover:border-zinc-400 dark:hover:border-zinc-600 transition-all group cursor-pointer active:scale-[0.98]"
          >
            <div className="flex items-center gap-3 mb-2">
              <span className="text-lg">{card.icon}</span>
              <span className="text-sm font-bold text-zinc-900 dark:text-white group-hover:text-purple-600 dark:group-hover:text-purple-400 transition-colors">
                {card.title}
              </span>
            </div>
            <p className="text-[11px] text-zinc-500 dark:text-zinc-400 font-mono">{card.desc}</p>
          </Link>
        ))}
      </div>
    </div>
  );
}

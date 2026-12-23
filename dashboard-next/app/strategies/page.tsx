"use client";

import { useEffect, useState, useMemo } from "react";
import { api, formatCurrency, formatPercent, type Strategy } from "@/lib/api";
import BudgetPlannerCard from "@/components/budget/BudgetPlannerCard";

const CATEGORY_COLORS: Record<string, string> = {
  core: "bg-blue-500/15 text-blue-600 dark:text-blue-400 border-blue-500/30",
  pa: "bg-purple-500/15 text-purple-600 dark:text-purple-400 border-purple-500/30",
  indicator: "bg-cyan-500/15 text-cyan-600 dark:text-cyan-400 border-cyan-500/30",
  hybrid: "bg-pink-500/15 text-pink-600 dark:text-pink-400 border-pink-500/30",
  volatility: "bg-amber-500/15 text-amber-600 dark:text-amber-400 border-amber-500/30",
  factor: "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border-emerald-500/30",
  options: "bg-rose-500/15 text-rose-600 dark:text-rose-400 border-rose-500/30",
};

const REGIME_ICONS: Record<string, { icon: string; label: string; cls: string }> = {
  trending_up: { icon: "🟢", label: "Bull", cls: "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border-emerald-500/30" },
  trending_down: { icon: "🔴", label: "Bear", cls: "bg-rose-500/15 text-rose-600 dark:text-rose-400 border-rose-500/30" },
  ranging: { icon: "🟡", label: "Range", cls: "bg-amber-500/15 text-amber-600 dark:text-amber-400 border-amber-500/30" },
  high_vol: { icon: "⚡", label: "HiVol", cls: "bg-purple-500/15 text-purple-600 dark:text-purple-400 border-purple-500/30" },
};

// Real strategy descriptions for all 40 registered strategies in ProfitMax
const STRATEGY_DESCRIPTIONS: Record<string, string> = {
  // ── Price Action (PA) ──
  "PA-01": "Bullish Pinbar with Volume Confirmation — Identifies hammer candles testing dynamic or structural support with tail > 60% of candle range and above-average volume.",
  "PA-01S": "Bearish Pinbar (Shooting Star) — Identifies rejection candles at structural resistance with long upper shadow and volume confirmation for mean reversion shorts.",
  "PA-02": "Volume Breakout Long — Enters on high-volume (>2x 20-day SMA) breakouts above 20-day high with tight ATR trailing stop.",
  "PA-02S": "Volume Breakdown Short — Detects decisive breakdown below 20-day support on heavy institutional volume for trend-following shorts.",
  "PA-03": "Inside Bar (NR4) Breakout Long — Exploits volatility contraction by entering on upside expansion from narrow-range inside day consolidation.",
  "PA-03S": "Inside Bar (NR4) Breakdown Short — Trades downside expansion following multi-day compression, capturing swift downside continuation moves.",
  "PA-04": "Three White Soldiers Reversal — Classical 3-bar consecutive bullish progression with expanding bodies and small shadows emerging from oversold territory.",
  "PA-04S": "Three Black Crows Reversal — Consecutive 3-bar bearish reversal pattern forming lower lows at market peaks with elevated distribution volume.",
  "PA-05": "Dynamic Support Bounce — Identifies price reactions off key multi-timeframe moving averages (50/200 EMA) with bullish momentum divergence.",
  "PA-05S": "Dynamic Resistance Rejection — Captures short entries upon failed tests of overhead supply zones or descending trendlines.",

  // ── Indicators (IN) ──
  "IN-06": "RSI Bullish Divergence — Detects higher swing lows in 14-period RSI while price prints lower lows, signaling exhaustion of downward momentum.",
  "IN-06S": "RSI Bearish Divergence — Identifies lower swing highs in RSI while price makes higher highs in overbought zone, triggering mean-reversion short entries.",
  "IN-07": "Supertrend + ADX Trend Acceleration — Multi-timeframe trend filter entering in direction of Supertrend (10,3) when ADX > 25 indicates strong trend strength.",
  "IN-08": "Bollinger Band Reversion Long — Mean-reversion system buying touches of the lower 2.0σ Bollinger Band with RSI(7) < 30 filter.",
  "IN-08S": "Bollinger Band Reversion Short — Sells exhaustion touches of the upper 2.0σ Bollinger Band when price stretches beyond standard deviation envelope.",
  "IN-09": "Connors RSI(2) Long Pullback — Ultra-short-term mean reversion buying severe intraday pullbacks where 2-period RSI drops below 10 in long-term uptrend.",
  "IN-09S": "Connors RSI(2) Short Exhaustion — Shorting overextended rallies where 2-period RSI spikes above 90 against intermediate downtrend structure.",
  "IND-ORB": "Opening Range Breakout (15m) — Classic institutional intraday breakout entering high/low breach of first 15-minute bar with ATR risk scaling.",

  // ── Hybrid Multi-Factor (HY) ──
  "HY-10": "VWAP + RSI + Volume Confluence — Triple-filter institutional engine requiring price above VWAP, RSI in momentum sweet-spot (50-65), and volume surge.",
  "HY-11": "ORB + EMA Trend Long — Combines 15-minute Opening Range Breakout with daily 50-EMA trend alignment to filter out false whipsaws.",
  "HY-11S": "ORB + EMA Trend Short — Takes Opening Range Breakdown shorts exclusively when daily price is below the 50-EMA.",
  "HY-12": "EMA Pullback Long with RSI Filter — Pullback system targeting touches of 20-EMA during active bull trends with RSI reset to 40-50 zone.",
  "HY-12S": "EMA Pullback Short with RSI Filter — Fades retracements to descending 20-EMA during bear regimes when RSI rebounds into 50-60 resistance.",
  "HY-14": "Gap and Go Long — Capitalizes on opening gaps (>1.0%) that hold opening price with heavy opening volume for continuation into afternoon session.",
  "HY-14S": "Gap and Go Short — Sells opening breakdown gaps (< -1.0%) that fail to fill within first 30 minutes of market open.",
  "HY-14F": "Gap Fill Mean Reversion — Fades exhaustion gaps at market open, betting on intraday reversion toward previous session's closing price.",

  // ── Volatility (VOL) ──
  "VOL-01v2": "Enhanced Bollinger Band Squeeze (Keltner) — Detects extreme volatility contraction when Bollinger Bands compress inside Keltner Channels, trading the expansion explosion.",

  // ── Core Trend Systems (CORE) ──
  "CORE-01": "Dual EMA Trend-Following (9/21) — Core algorithmic trend engine entering on 9-EMA / 21-EMA golden cross with ATR trailing stop and regime gating.",
  "CORE-01S": "Dual EMA Short Pullback (9/21) — Trend-following short model entering on death cross and downward EMA slope in bearish regimes.",
  "CORE-01v4": "Adaptive Supertrend Pullback — Hybrid ATR Supertrend model that dynamically tightens stops during high-volatility market regimes.",
  "CORE-02": "Turtle Donchian Channel Breakout Long — Classic trend following entering on 20-day high breakouts with 10-day low trailing exit and ATR volatility sizing.",
  "CORE-02S": "Turtle Donchian Channel Breakdown Short — 20-day low breakdown trend system with Pyramiding and 10-day high channel trailing stop.",
  "CORE-05": "Momentum Continuation (20-EMA + ADX) — Trend continuation pullback engine entering on retracements to 20-EMA in verified trends confirmed by ADX > 25.",

  // ── Factor & Statistical Arbitrage (FACTOR) ──
  "FACTOR-01": "Cross-Sectional Momentum Factor — Ranks Nifty 50 constituents by 12-1 month momentum score, buying top decile with monthly risk-parity rebalancing.",
  "FACTOR-01v2": "Multi-Factor Momentum + Volatility — Combines 6-month momentum velocity with inverse-volatility sizing for superior Sharpe ratio trajectory.",
  "FACTOR-02": "Statistical Pairs Cointegration Long — Trades cointegrated stock pairs (e.g. HDFC-ICICI, TCS-INFY) entering when spread widens beyond ±2.0 Z-Score.",
  "FACTOR-02S": "Statistical Pairs Cointegration Short — Takes opposite leg of cointegrated pair spread expansion for market-neutral mean reversion.",

  // ── Derivatives & Options (OPT) ──
  "OPT-01": "Weekly Nifty Iron Condor — Sells OTM put and call spreads (0.15 Delta) capturing theta decay in low-VIX ranging market regimes with capped risk.",
  "OPT-02": "Delta-Neutral Nifty Short Straddle — Sells ATM straddle on weekly index expiry with automated delta hedging and dynamic gamma stop limits.",
  "OPT-03": "Bank Nifty Wide Strangle — Sells deep OTM strangle (0.10 Delta wings) harvesting time value decay on high-beta banking index.",
};

export default function StrategiesPage() {
  const [strategies, setStrategies] = useState<Strategy[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState<"all" | "enabled" | "disabled" | "keep">("all");
  const [isUpdating, setIsUpdating] = useState<string | null>(null);
  const [bulkActionLoading, setBulkActionLoading] = useState(false);
  const [notification, setNotification] = useState<{ message: string; type: "success" | "error" | "info" } | null>(null);
  const [expandedCard, setExpandedCard] = useState<string | null>(null);

  const showToast = (message: string, type: "success" | "error" | "info" = "success") => {
    setNotification({ message, type });
    setTimeout(() => setNotification(null), 4000);
  };

  const loadStrategies = async () => {
    try {
      setLoading(true);
      const res = await api.getStrategies();
      setStrategies(res.strategies || []);
    } catch (e) {
      console.error(e);
      showToast("Failed to load strategies", "error");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadStrategies();
  }, []);

  const handleToggle = async (code: string, currentEnabled: boolean) => {
    setIsUpdating(code);
    try {
      const res = await api.toggleStrategy(code, !currentEnabled);
      if (res.success) {
        setStrategies((prev) =>
          prev.map((s) => (s.code === code ? { ...s, enabled: res.enabled } : s))
        );
        showToast(`${code} ${res.enabled ? "enabled" : "disabled"}`);
      }
    } catch (e) {
      showToast(`Failed to toggle ${code}`, "error");
    } finally {
      setIsUpdating(null);
    }
  };

  const handleBudgetChange = async (code: string, budget: number) => {
    setStrategies((prev) =>
      prev.map((s) => (s.code === code ? { ...s, budget } : s))
    );
    try {
      await api.setStrategyBudget(code, budget);
    } catch (e) {
      console.error(e);
    }
  };

  const handleBulk = async (action: "enable_keep" | "disable_all" | "enable_all") => {
    setBulkActionLoading(true);
    try {
      const res = await api.bulkStrategyAction(action);
      if (res.success) {
        await loadStrategies();
        showToast(
          action === "enable_keep"
            ? `Enabled ${res.enabled} verified strategies`
            : action === "disable_all"
            ? "Disabled all strategies"
            : `Enabled all ${res.enabled} strategies`
        );
      }
    } catch (e) {
      showToast("Bulk action failed", "error");
    } finally {
      setBulkActionLoading(false);
    }
  };

  const categories = useMemo(() => {
    const set = new Set(strategies.map((s) => s.category).filter(Boolean));
    return ["all", ...Array.from(set)];
  }, [strategies]);

  const filtered = useMemo(() => {
    return strategies.filter((s) => {
      if (search && !s.name.toLowerCase().includes(search.toLowerCase()) && !s.code.toLowerCase().includes(search.toLowerCase())) return false;
      if (categoryFilter !== "all" && s.category?.toLowerCase() !== categoryFilter.toLowerCase()) return false;
      if (statusFilter === "enabled" && !s.enabled) return false;
      if (statusFilter === "disabled" && s.enabled) return false;
      if (statusFilter === "keep" && s.verdict !== "KEEP") return false;
      return true;
    });
  }, [strategies, search, categoryFilter, statusFilter]);

  const enabledCount = strategies.filter((s) => s.enabled).length;
  const keepCount = strategies.filter((s) => s.verdict === "KEEP").length;
  const totalBudget = strategies.reduce((sum, s) => sum + (s.enabled ? s.budget || 100000 : 0), 0);

  if (loading) {
    return (
      <div className="space-y-6 pb-12">
        <div className="h-10 w-64 shimmer rounded-xl" />
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {[...Array(4)].map((_, i) => (
            <div key={i} className="h-28 shimmer rounded-2xl" />
          ))}
        </div>
        <div className="h-96 shimmer rounded-2xl" />
      </div>
    );
  }

  return (
    <div className="space-y-6 animate-fade-in pb-12">
      {/* Toast */}
      {notification && (
        <div className="fixed top-6 right-6 z-50 flex items-center gap-3 px-5 py-3.5 rounded-xl bg-bg-card border border-border-subtle shadow-2xl backdrop-blur-xl animate-slide-up">
          <span className={`w-2.5 h-2.5 rounded-full ${
            notification.type === "success" ? "bg-profit animate-pulse" : notification.type === "error" ? "bg-loss" : "bg-accent-blue"
          }`} />
          <span className="text-sm font-medium text-zinc-900 dark:text-white">{notification.message}</span>
        </div>
      )}

      {/* Header */}
      <div className="glass-card p-6 border-border-subtle bg-gradient-to-r from-bg-card via-bg-card to-purple-500/[0.03]">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-6">
          <div>
            <div className="flex items-center gap-3 flex-wrap">
              <h1 className="text-2xl font-extrabold text-zinc-900 dark:text-zinc-50 tracking-tight">
                Strategy Lab
              </h1>
              <span className="px-2.5 py-0.5 rounded-full text-xs font-mono font-bold bg-purple-500/15 text-purple-600 dark:text-purple-400 border border-purple-500/30">
                {strategies.length} Algorithms
              </span>
            </div>
            <p className="text-xs text-zinc-500 dark:text-zinc-400 mt-1">
              Enable/disable algorithms, set capital allocation, and review walk-forward validated performance.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button onClick={() => handleBulk("enable_keep")} disabled={bulkActionLoading}
              className="px-3.5 py-2 rounded-xl text-xs font-bold bg-emerald-500 hover:bg-emerald-400 text-black transition-all cursor-pointer disabled:opacity-50 active:scale-95">
              ✓ Enable {keepCount} KEEP
            </button>
            <button onClick={() => handleBulk("enable_all")} disabled={bulkActionLoading}
              className="px-3.5 py-2 rounded-xl text-xs font-bold bg-bg-hover hover:bg-bg-card text-zinc-800 dark:text-zinc-200 border border-border-subtle transition-all cursor-pointer active:scale-95">
              Enable All
            </button>
            <button onClick={() => handleBulk("disable_all")} disabled={bulkActionLoading}
              className="px-3.5 py-2 rounded-xl text-xs font-bold bg-rose-500/15 hover:bg-rose-500/25 text-rose-600 dark:text-rose-400 border border-rose-500/30 transition-all cursor-pointer active:scale-95">
              Disable All
            </button>
          </div>
        </div>
      </div>

      {/* Summary Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="glass-card p-4 border-border-subtle">
          <span className="text-[11px] font-bold text-zinc-500 dark:text-zinc-400 uppercase tracking-wider">Active</span>
          <div className="stat-number text-2xl font-bold text-emerald-600 dark:text-emerald-400 mt-1">{enabledCount} / {strategies.length}</div>
          <div className="text-[11px] text-zinc-500 dark:text-zinc-400 font-mono mt-1">{((enabledCount / (strategies.length || 1)) * 100).toFixed(0)}% suite active</div>
        </div>
        <div className="glass-card p-4 border-border-subtle">
          <span className="text-[11px] font-bold text-zinc-500 dark:text-zinc-400 uppercase tracking-wider">Verified (KEEP)</span>
          <div className="stat-number text-2xl font-bold text-purple-600 dark:text-purple-400 mt-1">{keepCount}</div>
          <div className="text-[11px] text-zinc-500 dark:text-zinc-400 font-mono mt-1">Walk-forward validated</div>
        </div>
        <div className="glass-card p-4 border-border-subtle">
          <span className="text-[11px] font-bold text-zinc-500 dark:text-zinc-400 uppercase tracking-wider">Allocated Capital</span>
          <div className="stat-number text-2xl font-bold text-blue-600 dark:text-blue-400 mt-1">{formatCurrency(totalBudget)}</div>
          <div className="text-[11px] text-zinc-500 dark:text-zinc-400 font-mono mt-1">Active strategy allocation</div>
        </div>
        <div className="glass-card p-4 border-border-subtle">
          <span className="text-[11px] font-bold text-zinc-500 dark:text-zinc-400 uppercase tracking-wider">Execution Rule</span>
          <div className="text-base font-bold text-zinc-900 dark:text-white mt-1">Regime Hard-Shutoff</div>
          <div className="text-[11px] text-emerald-600 dark:text-emerald-400 font-mono mt-1">Auto-Gate Active</div>
        </div>
      </div>

      {/* Capital & Budget Allocation Planner */}
      <BudgetPlannerCard onApplied={loadStrategies} />

      {/* Filter Bar */}
      <div className="glass-card p-4 border-border-subtle flex flex-col md:flex-row items-center justify-between gap-3">
        <div className="relative w-full md:w-72">
          <input type="text" placeholder="Search strategy or code..." value={search} onChange={(e) => setSearch(e.target.value)}
            className="w-full pl-8 pr-3 py-1.5 rounded-lg bg-bg-hover border border-border-subtle text-xs text-zinc-900 dark:text-white placeholder-zinc-400 font-mono focus:outline-none focus:border-purple-500" />
          <span className="absolute left-2.5 top-2 text-xs text-zinc-400">🔍</span>
        </div>
        <div className="flex flex-wrap items-center gap-1.5 w-full md:w-auto font-mono text-xs">
          {categories.map((cat) => (
            <button key={cat} onClick={() => setCategoryFilter(cat)}
              className={`px-3 py-1 rounded-lg font-bold capitalize transition-all cursor-pointer ${
                categoryFilter === cat
                  ? "bg-zinc-900 dark:bg-zinc-100 text-white dark:text-zinc-900 shadow-xs"
                  : "bg-bg-hover text-zinc-600 dark:text-zinc-400 hover:text-zinc-900 dark:hover:text-white"
              }`}>
              {cat}
            </button>
          ))}
          <span className="w-px h-5 bg-border-subtle mx-1" />
          {(["all", "enabled", "keep"] as const).map((sf) => (
            <button key={sf} onClick={() => setStatusFilter(sf as any)}
              className={`px-2.5 py-1 rounded-lg font-bold capitalize transition-all cursor-pointer ${
                statusFilter === sf
                  ? "bg-purple-500/20 text-purple-600 dark:text-purple-400"
                  : "bg-bg-hover text-zinc-600 dark:text-zinc-400"
              }`}>
              {sf === "keep" ? "KEEP only" : sf}
            </button>
          ))}
        </div>
      </div>

      {/* Strategy Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
        {filtered.map((s) => {
          const catClass = CATEGORY_COLORS[s.category?.toLowerCase()] || CATEGORY_COLORS.core;
          const isKeep = s.verdict === "KEEP";
          const desc = STRATEGY_DESCRIPTIONS[s.code] || `Quantitative trading algorithm targeting NSE Nifty 50 stocks. Category: ${s.category}. Direction: ${s.direction}.`;
          const bt = s.backtest;
          const hasMetrics = bt && (bt.total_trades ?? 0) > 0;
          const isExpanded = expandedCard === s.code;

          return (
            <div key={s.code}
              className={`glass-card p-5 border-border-subtle flex flex-col justify-between transition-all ${
                s.enabled ? "ring-1 ring-emerald-500/20" : "opacity-70"
              }`}>
              {/* Header */}
              <div>
                <div className="flex items-start justify-between gap-2 mb-2">
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <h3 className="text-sm font-bold text-zinc-900 dark:text-white truncate">{s.name}</h3>
                      <span className={`px-1.5 py-0.5 rounded text-[10px] font-mono font-bold border ${catClass}`}>{s.category}</span>
                      {isKeep && (
                        <span className="px-1.5 py-0.5 rounded text-[10px] font-mono font-bold bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30">
                          KEEP ✓
                        </span>
                      )}
                    </div>
                    <span className="text-[11px] font-mono text-zinc-500 dark:text-zinc-400 mt-0.5 block">{s.code}</span>
                  </div>
                  <button onClick={() => handleToggle(s.code, s.enabled ?? false)} disabled={isUpdating === s.code}
                    className={`px-3 py-1 rounded-full text-xs font-mono font-bold transition-all cursor-pointer flex-shrink-0 ${
                      s.enabled ? "bg-emerald-500 text-black shadow-xs" : "bg-bg-hover text-zinc-500 hover:text-zinc-900 dark:hover:text-white border border-border-subtle"
                    }`}>
                    {s.enabled ? "ACTIVE" : "OFF"}
                  </button>
                </div>

                {/* Description */}
                <p className="text-xs text-zinc-600 dark:text-zinc-400 leading-relaxed mt-1">{desc}</p>

                {/* Optimal Regimes */}
                {s.optimal_regimes && s.optimal_regimes.length > 0 && (
                  <div className="flex items-center gap-1.5 mt-2.5 flex-wrap">
                    <span className="text-[10px] text-zinc-400 font-mono">Regimes:</span>
                    {s.optimal_regimes.map((r) => {
                      const ri = REGIME_ICONS[r];
                      return ri ? (
                        <span key={r} className={`px-1.5 py-0.5 rounded text-[10px] font-mono font-bold border ${ri.cls}`}>
                          {ri.icon} {ri.label}
                        </span>
                      ) : null;
                    })}
                  </div>
                )}

                {/* Core Metrics Grid */}
                <div className="grid grid-cols-3 gap-2 mt-3 pt-3 border-t border-border-subtle text-xs font-mono">
                  <div>
                    <span className="text-[10px] text-zinc-400 block uppercase">Direction</span>
                    <span className="font-bold uppercase text-zinc-800 dark:text-zinc-200">{s.direction || "Long"}</span>
                  </div>
                  <div>
                    <span className="text-[10px] text-zinc-400 block uppercase">SL / TP Target</span>
                    <span className="font-bold text-zinc-800 dark:text-zinc-200">
                      {s.sl_pct ? (s.sl_pct < 1 ? (s.sl_pct * 100).toFixed(1) : s.sl_pct) : "0"}% /{" "}
                      {s.tp_pct ? (s.tp_pct < 1 ? (s.tp_pct * 100).toFixed(1) : s.tp_pct) : "0"}%
                    </span>
                  </div>
                  <div>
                    <span className="text-[10px] text-zinc-400 block uppercase">Timeframe</span>
                    <span className="font-bold text-zinc-800 dark:text-zinc-200">{s.timeframe || "15m"}</span>
                  </div>
                </div>

                {/* Backtest Metrics (if available) */}
                {hasMetrics && (
                  <div className="mt-3 pt-3 border-t border-border-subtle">
                    <button onClick={() => setExpandedCard(isExpanded ? null : s.code)}
                      className="text-[10px] font-mono font-bold text-blue-600 dark:text-blue-400 cursor-pointer hover:underline mb-2">
                      {isExpanded ? "▾ Hide Metrics" : "▸ Show Backtest Metrics"}
                    </button>
                    {isExpanded && (
                      <div className="grid grid-cols-3 gap-2 text-xs font-mono animate-fade-in">
                        <div className="p-2 rounded-lg bg-bg-hover">
                          <span className="text-[9px] text-zinc-400 block">Win Rate</span>
                          <span className={`font-bold ${(bt?.win_rate ?? 0) >= 50 ? "text-emerald-500" : "text-rose-500"}`}>
                            {(bt?.win_rate ?? 0).toFixed(1)}%
                          </span>
                        </div>
                        <div className="p-2 rounded-lg bg-bg-hover">
                          <span className="text-[9px] text-zinc-400 block">Profit Factor</span>
                          <span className={`font-bold ${(bt?.profit_factor ?? 0) >= 1 ? "text-emerald-500" : "text-rose-500"}`}>
                            {(bt?.profit_factor ?? 0).toFixed(2)}
                          </span>
                        </div>
                        <div className="p-2 rounded-lg bg-bg-hover">
                          <span className="text-[9px] text-zinc-400 block">Total P&L</span>
                          <span className={`font-bold ${(bt?.total_pnl ?? 0) >= 0 ? "text-emerald-500" : "text-rose-500"}`}>
                            {formatCurrency(bt?.total_pnl ?? 0)}
                          </span>
                        </div>
                        <div className="p-2 rounded-lg bg-bg-hover">
                          <span className="text-[9px] text-zinc-400 block">Trades</span>
                          <span className="font-bold text-zinc-800 dark:text-zinc-200">{bt?.total_trades ?? 0}</span>
                        </div>
                        <div className="p-2 rounded-lg bg-bg-hover">
                          <span className="text-[9px] text-zinc-400 block">Sharpe</span>
                          <span className={`font-bold ${(bt?.avg_sharpe ?? 0) >= 0.5 ? "text-emerald-500" : "text-zinc-400"}`}>
                            {(bt?.avg_sharpe ?? 0).toFixed(2)}
                          </span>
                        </div>
                        <div className="p-2 rounded-lg bg-bg-hover">
                          <span className="text-[9px] text-zinc-400 block">Max ConsecL</span>
                          <span className="font-bold text-rose-500">{bt?.max_consecutive_losses ?? 0}</span>
                        </div>
                      </div>
                    )}
                  </div>
                )}
              </div>

              {/* Budget Footer */}
              <div className="mt-4 pt-3 border-t border-border-subtle flex items-center justify-between font-mono text-xs">
                <span className="text-zinc-500 dark:text-zinc-400">Budget:</span>
                <div className="flex items-center gap-1.5">
                  <span className="font-bold text-zinc-900 dark:text-white">{formatCurrency(s.budget || 100000)}</span>
                  <button
                    onClick={() => {
                      const newB = prompt(`Capital budget for ${s.name} (INR):`, String(s.budget || 100000));
                      if (newB) {
                        const val = parseInt(newB);
                        if (!isNaN(val) && val >= 10000) handleBudgetChange(s.code, val);
                      }
                    }}
                    className="text-[10px] px-1.5 py-0.5 rounded bg-bg-hover hover:bg-zinc-200 dark:hover:bg-zinc-700 text-zinc-600 dark:text-zinc-300 cursor-pointer">
                    Edit
                  </button>
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

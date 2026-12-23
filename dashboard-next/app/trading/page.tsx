"use client";

import { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import { api, formatCurrency, type TradingStatus } from "@/lib/api";
import BudgetPlannerCard from "@/components/budget/BudgetPlannerCard";

export default function TradingControlPage() {
  const [tradingStatus, setTradingStatus] = useState<TradingStatus | null>(null);
  const [isTrading, setIsTrading] = useState(false);
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(false);
  const [toast, setToast] = useState<{ message: string; type: "success" | "error" | "info" } | null>(null);
  const [showPanicModal, setShowPanicModal] = useState(false);
  const [showLiveConfirm, setShowLiveConfirm] = useState(false);
  const [pendingBroker, setPendingBroker] = useState("");

  const [isRefreshing, setIsRefreshing] = useState(false);
  const [lastUpdated, setLastUpdated] = useState<string>("");

  const showNotification = useCallback((message: string, type: "success" | "error" | "info" = "success") => {
    setToast({ message, type });
    setTimeout(() => setToast(null), 4000);
  }, []);

  const loadData = useCallback(async (isManual = false) => {
    if (isManual) setIsRefreshing(true);
    try {
      const tStatus = await api.getTradingStatus().catch(() => null);
      if (tStatus) {
        setTradingStatus(tStatus);
        setIsTrading(tStatus.is_trading);
      }
      const now = new Date();
      setLastUpdated(now.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: true }));
      if (isManual) {
        await new Promise((r) => setTimeout(r, 450));
      }
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
      if (isManual) setIsRefreshing(false);
    }
  }, []);

  useEffect(() => {
    loadData(false);
    const interval = setInterval(() => loadData(false), 8000);
    return () => clearInterval(interval);
  }, [loadData]);

  // Broker Switcher (with live mode confirmation)
  const handleBrokerChange = async (mode: string) => {
    const isPaperNow = (tradingStatus?.broker_mode || "paper") === "paper";
    const switchingToLive = isPaperNow && mode !== "paper";

    if (switchingToLive) {
      setPendingBroker(mode);
      setShowLiveConfirm(true);
      return;
    }

    await executeBrokerSwitch(mode);
  };

  const executeBrokerSwitch = async (mode: string) => {
    setActionLoading(true);
    try {
      const res = await api.setBrokerMode(mode);
      if (res.success) {
        setTradingStatus((prev) => (prev ? { ...prev, broker_mode: res.broker_mode } : null));
        const label = mode === "aliceblue" ? "Alice Blue" : mode === "paper" ? "Paper Trading" : mode === "openalgo" ? "OpenAlgo" : mode;
        showNotification(`Broker switched to ${label}`, "success");
      }
    } catch (e) {
      console.error(e);
      showNotification("Failed to switch broker", "error");
    } finally {
      setActionLoading(false);
      setShowLiveConfirm(false);
      setPendingBroker("");
    }
  };

  // Start / Stop Master Trading
  const handleToggleMasterTrading = async () => {
    setActionLoading(true);
    try {
      if (isTrading) {
        const res = await api.stopTrading();
        setIsTrading(false);
        showNotification(res.message, "info");
      } else {
        const res = await api.startTrading();
        if (res.status === "started") {
          setIsTrading(true);
          showNotification(`Live engine started with ${res.enabled_strategies} strategies`, "success");
        } else {
          showNotification(res.message || "Failed to start", "error");
        }
      }
      await loadData();
    } catch (e) {
      console.error(e);
      showNotification("Trading engine command failed", "error");
    } finally {
      setActionLoading(false);
    }
  };

  // Emergency Panic Square Off
  const handleSquareOff = async () => {
    setActionLoading(true);
    try {
      await api.squareOffAllPositions();
      showNotification("Emergency Square-Off — All positions closed", "info");
      setShowPanicModal(false);
    } catch (e) {
      console.error(e);
      showNotification("Square-off failed", "error");
    } finally {
      setActionLoading(false);
    }
  };

  const brokerMode = tradingStatus?.broker_mode || "paper";
  const isPaper = brokerMode === "paper";
  const totalCapital = tradingStatus?.capital || 1000000;
  const enabledCount = tradingStatus?.enabled_strategies || 0;
  const totalAllocated = tradingStatus?.total_allocated || 0;

  const BROKER_LABELS: Record<string, { label: string; icon: string; desc: string }> = {
    paper: { label: "Paper Trading", icon: "📝", desc: "Simulated fills — no real orders" },
    aliceblue: { label: "Alice Blue", icon: "🔵", desc: "Direct ANT API v2 — ₹15/trade" },
    openalgo: { label: "OpenAlgo Bridge", icon: "🌐", desc: "Multi-broker bridge API" },
    kite: { label: "Kite Connect", icon: "🔷", desc: "Zerodha Kite Connect API" },
  };

  if (loading) {
    return (
      <div className="space-y-6 pb-12">
        <div className="h-24 shimmer rounded-2xl" />
        <div className="grid grid-cols-4 gap-4">
          {[1, 2, 3, 4].map((i) => <div key={i} className="h-28 shimmer rounded-2xl" />)}
        </div>
        <div className="h-64 shimmer rounded-2xl" />
      </div>
    );
  }

  return (
    <div className="space-y-6 animate-fade-in pb-12">
      {/* Toast Notification */}
      {toast && (
        <div className="fixed top-6 right-6 z-50 flex items-center gap-3 px-5 py-3.5 rounded-xl bg-bg-card border border-border-subtle shadow-2xl backdrop-blur-xl animate-slide-up">
          <span
            className={`w-2.5 h-2.5 rounded-full ${
              toast.type === "success" ? "bg-profit animate-pulse" : toast.type === "error" ? "bg-loss" : "bg-accent-blue"
            }`}
          />
          <span className="text-sm font-medium text-zinc-900 dark:text-white">{toast.message}</span>
          <button onClick={() => setToast(null)} className="ml-2 text-xs opacity-50 hover:opacity-100 cursor-pointer text-zinc-600 dark:text-gray-400">✕</button>
        </div>
      )}

      {/* Panic Modal */}
      {showPanicModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-md animate-fade-in">
          <div className="glass-card max-w-md w-full p-6 border-loss/50 shadow-2xl shadow-loss/20 text-center space-y-4">
            <div className="w-12 h-12 rounded-2xl bg-loss/20 border border-loss/40 text-loss flex items-center justify-center mx-auto text-2xl">
              ⚠️
            </div>
            <h2 className="text-xl font-bold text-zinc-900 dark:text-white">Emergency Square-Off</h2>
            <p className="text-sm text-zinc-500 dark:text-gray-400">
              This will instantly market-close all open positions and cancel all active orders.
            </p>
            <div className="flex gap-3 pt-2">
              <button
                onClick={() => setShowPanicModal(false)}
                className="flex-1 py-2.5 rounded-xl text-xs font-semibold bg-zinc-200 dark:bg-white/10 hover:bg-zinc-300 dark:hover:bg-white/15 text-zinc-700 dark:text-white cursor-pointer"
              >
                Cancel
              </button>
              <button
                onClick={handleSquareOff}
                disabled={actionLoading}
                className="flex-1 py-2.5 rounded-xl text-xs font-bold bg-loss hover:bg-red-600 text-white shadow-lg shadow-loss/30 cursor-pointer"
              >
                {actionLoading ? "Closing..." : "Close All Now"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Live Mode Confirmation Modal */}
      {showLiveConfirm && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-md animate-fade-in">
          <div className="glass-card max-w-md w-full p-6 border-amber-500/50 shadow-2xl text-center space-y-4">
            <div className="w-12 h-12 rounded-2xl bg-amber-500/20 border border-amber-500/40 flex items-center justify-center mx-auto text-2xl">
              ⚡
            </div>
            <h2 className="text-xl font-bold text-zinc-900 dark:text-white">Switch to Live Trading?</h2>
            <p className="text-sm text-zinc-500 dark:text-gray-400">
              Real orders will be sent to <strong className="text-amber-500">{BROKER_LABELS[pendingBroker]?.label || pendingBroker}</strong>. 
              This uses <strong>real money</strong>. Make sure your credentials are configured in Settings.
            </p>
            <div className="p-3 rounded-xl bg-amber-500/10 border border-amber-500/20 text-xs text-amber-600 dark:text-amber-400 font-medium">
              ⚠️ Ensure you have completed paper validation before going live
            </div>
            <div className="flex gap-3 pt-2">
              <button
                onClick={() => { setShowLiveConfirm(false); setPendingBroker(""); }}
                className="flex-1 py-2.5 rounded-xl text-xs font-semibold bg-zinc-200 dark:bg-white/10 hover:bg-zinc-300 dark:hover:bg-white/15 text-zinc-700 dark:text-white cursor-pointer"
              >
                Cancel
              </button>
              <button
                onClick={() => executeBrokerSwitch(pendingBroker)}
                disabled={actionLoading}
                className="flex-1 py-2.5 rounded-xl text-xs font-bold bg-amber-500 hover:bg-amber-400 text-black shadow-lg shadow-amber-500/30 cursor-pointer"
              >
                {actionLoading ? "Switching..." : "Yes, Go Live"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ══ Master Control Header ══ */}
      <div className={`glass-card p-6 border-2 transition-all ${
        isPaper ? "border-amber-500/20 bg-gradient-to-r from-bg-card via-bg-card to-amber-500/[0.03]"
                : "border-emerald-500/20 bg-gradient-to-r from-bg-card via-bg-card to-emerald-500/[0.03]"
      }`}>
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-6">
          <div className="space-y-1">
            <div className="flex items-center gap-3">
              <span className="relative flex h-3 w-3">
                <span className={`animate-ping absolute inline-flex h-full w-full rounded-full opacity-75 ${isTrading ? "bg-profit" : "bg-loss"}`} />
                <span className={`relative inline-flex rounded-full h-3 w-3 ${isTrading ? "bg-profit" : "bg-loss"}`} />
              </span>
              <h1 className="text-2xl font-bold text-zinc-900 dark:text-white tracking-tight">
                Live Execution Control
              </h1>
              <span className={`px-3 py-0.5 rounded-full text-xs font-mono font-bold uppercase tracking-wider ${
                isTrading ? "bg-profit/15 text-profit border border-profit/30" : "bg-loss/15 text-loss border border-loss/30"
              }`}>
                {isTrading ? "🟢 RUNNING" : "🔴 STOPPED"}
              </span>
            </div>
            <p className="text-xs text-zinc-500 dark:text-gray-400">
              {isPaper ? "📝 Paper mode — simulated fills, no real orders." : "⚡ LIVE mode — orders routed to exchange."}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            {/* Refresh Button */}
            <button
              onClick={() => loadData(true)}
              disabled={isRefreshing}
              title="Refresh trading engine status"
              className="flex items-center gap-2 px-3.5 py-2.5 rounded-xl bg-bg-card hover:bg-bg-hover border border-border-subtle hover:border-zinc-400 dark:hover:border-zinc-600 text-xs font-mono font-bold text-zinc-700 dark:text-zinc-200 hover:text-zinc-900 dark:hover:text-white transition-all cursor-pointer shadow-xs active:scale-95 disabled:opacity-60"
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
              <span>{isRefreshing ? "Refreshing..." : "Refresh"}</span>
              {lastUpdated && (
                <span className="hidden sm:inline text-[10px] text-zinc-400 font-normal">
                  {lastUpdated}
                </span>
              )}
            </button>

            {/* Master Start/Stop Button */}
            <button
              onClick={handleToggleMasterTrading}
              disabled={actionLoading}
              className={`px-6 py-2.5 rounded-xl text-sm font-bold transition-all flex items-center gap-2 cursor-pointer shadow-lg active:scale-95 ${
                isTrading
                  ? "bg-amber-500 hover:bg-amber-600 text-black shadow-amber-500/20"
                  : "bg-profit hover:bg-emerald-400 text-black shadow-profit/25"
              }`}
            >
              {isTrading ? "⏸️ Pause Engine" : "▶️ Start Trading"}
            </button>

            <button
              onClick={() => setShowPanicModal(true)}
              className="px-4 py-2.5 rounded-xl text-xs font-bold bg-loss/20 text-loss hover:bg-loss hover:text-white border border-loss/40 transition-all cursor-pointer active:scale-95"
            >
              🚨 Emergency Close
            </button>
          </div>
        </div>
      </div>

      {/* ══ Broker Selection ══ */}
      <div className="glass-card p-6">
        <h2 className="text-sm font-bold text-zinc-900 dark:text-white uppercase tracking-wider mb-4">
          Execution Gateway
        </h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {Object.entries(BROKER_LABELS).map(([mode, info]) => (
            <button
              key={mode}
              onClick={() => handleBrokerChange(mode)}
              disabled={actionLoading}
              className={`p-4 rounded-xl border-2 text-left transition-all cursor-pointer active:scale-[0.98] ${
                brokerMode === mode
                  ? mode === "paper"
                    ? "border-amber-500/50 bg-amber-500/5 shadow-lg shadow-amber-500/10"
                    : "border-emerald-500/50 bg-emerald-500/5 shadow-lg shadow-emerald-500/10"
                  : "border-border-subtle hover:border-zinc-400 dark:hover:border-zinc-600"
              }`}
            >
              <div className="flex items-center gap-2 mb-1">
                <span className="text-lg">{info.icon}</span>
                <span className="text-sm font-bold text-zinc-900 dark:text-white">{info.label}</span>
                {brokerMode === mode && (
                  <span className={`ml-auto px-1.5 py-0.5 rounded text-[9px] font-bold ${
                    mode === "paper"
                      ? "bg-amber-500/20 text-amber-600 dark:text-amber-400"
                      : "bg-emerald-500/20 text-emerald-600 dark:text-emerald-400"
                  }`}>
                    ACTIVE
                  </span>
                )}
              </div>
              <p className="text-[11px] text-zinc-500 dark:text-zinc-400">{info.desc}</p>
            </button>
          ))}
        </div>
      </div>

      {/* ══ System Status Cards ══ */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="glass-card p-5">
          <span className="text-xs font-semibold uppercase tracking-wider text-zinc-500 dark:text-gray-400 block mb-1">
            Account Capital
          </span>
          <div className="stat-number text-2xl text-zinc-900 dark:text-white">{formatCurrency(totalCapital)}</div>
          <div className="text-[11px] text-zinc-500 dark:text-gray-500 mt-1">Available base margin</div>
        </div>

        <div className="glass-card p-5">
          <span className="text-xs font-semibold uppercase tracking-wider text-zinc-500 dark:text-gray-400 block mb-1">
            Active Budget
          </span>
          <div className="stat-number text-2xl text-blue-600 dark:text-blue-400">{formatCurrency(totalAllocated)}</div>
          <div className="text-[11px] text-emerald-600 dark:text-profit mt-1 font-mono">
            {enabledCount} strategies enabled
          </div>
        </div>

        <div className="glass-card p-5">
          <span className="text-xs font-semibold uppercase tracking-wider text-zinc-500 dark:text-gray-400 block mb-1">
            Free Margin
          </span>
          <div className="stat-number text-2xl text-emerald-600 dark:text-profit">{formatCurrency(Math.max(0, totalCapital - totalAllocated))}</div>
          <div className="text-[11px] text-zinc-500 dark:text-gray-500 mt-1">Unallocated capital</div>
        </div>

        <div className="glass-card p-5">
          <span className="text-xs font-semibold uppercase tracking-wider text-zinc-500 dark:text-gray-400 block mb-1">
            Broker Mode
          </span>
          <div className={`stat-number text-2xl font-bold ${isPaper ? "text-amber-600 dark:text-amber-400" : "text-emerald-600 dark:text-emerald-400"}`}>
            {isPaper ? "📝 PAPER" : "⚡ LIVE"}
          </div>
          <div className="text-[11px] text-zinc-500 dark:text-gray-500 mt-1">{BROKER_LABELS[brokerMode]?.desc}</div>
        </div>
      </div>

      {/* ══ Capital & Budget Allocation Planner ══ */}
      <BudgetPlannerCard onApplied={loadData} />

      {/* ══ Quick Links to Strategy Lab & Positions ══ */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <Link
          href="/strategies"
          className="glass-card p-5 border-border-subtle hover:border-purple-500/40 transition-all group cursor-pointer"
        >
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-sm font-bold text-zinc-900 dark:text-white group-hover:text-purple-500 transition-colors">
                🧪 Manage Strategies
              </h3>
              <p className="text-xs text-zinc-500 dark:text-zinc-400 mt-1">
                Enable/disable algorithms, set budgets, view backtest metrics
              </p>
            </div>
            <span className="text-zinc-400 dark:text-zinc-500 group-hover:text-purple-400 transition-colors text-lg">→</span>
          </div>
        </Link>

        <Link
          href="/positions"
          className="glass-card p-5 border-border-subtle hover:border-blue-500/40 transition-all group cursor-pointer"
        >
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-sm font-bold text-zinc-900 dark:text-white group-hover:text-blue-500 transition-colors">
                📊 View Open Positions
              </h3>
              <p className="text-xs text-zinc-500 dark:text-zinc-400 mt-1">
                Active positions, trade history, P&L tracking
              </p>
            </div>
            <span className="text-zinc-400 dark:text-zinc-500 group-hover:text-blue-400 transition-colors text-lg">→</span>
          </div>
        </Link>
      </div>
    </div>
  );
}

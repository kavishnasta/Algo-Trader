"use client";

import { useState, useEffect } from "react";
import { api, formatCurrency } from "@/lib/api";

export default function BudgetPlannerCard({
  onApplied,
}: {
  onApplied?: () => void;
}) {
  const [mode, setMode] = useState<"paper" | "live">("paper");
  const [capital, setCapital] = useState<number>(1000000);
  const [riskPct, setRiskPct] = useState<number>(0.01);
  const [method, setMethod] = useState<"hrp" | "equal" | "sharpe_weighted">("hrp");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<any>(null);
  const [toastMsg, setToastMsg] = useState<string | null>(null);

  // Load initial settings capital
  useEffect(() => {
    api.getSettings().then((res) => {
      if (res?.settings) {
        const s = res.settings as any;
        const initMode = (s.BROKER_MODE === "paper" ? "paper" : "live") as "paper" | "live";
        setMode(initMode);
        const initCap = initMode === "paper" ? (s.PAPER_CAPITAL || 1000000) : (s.LIVE_CAPITAL || 500000);
        setCapital(initCap);
        if (s.RISK_PCT) setRiskPct(s.RISK_PCT);
      }
    }).catch(() => {});
  }, []);

  const handlePlanAndApply = async (applyDirect: boolean = true) => {
    setLoading(true);
    try {
      const res = await api.planBudget({
        mode,
        capital,
        method,
        risk_per_trade_pct: riskPct,
        apply: applyDirect,
      });

      if (res.success) {
        setResult(res);
        if (applyDirect) {
          setToastMsg(`✓ Budget planned & applied: ${formatCurrency(res.total_allocated)} across ${res.enabled_count} strategies`);
          setTimeout(() => setToastMsg(null), 4000);
          if (onApplied) onApplied();
        }
      } else {
        setToastMsg(`Error: ${res.error || "Failed to calculate budget"}`);
        setTimeout(() => setToastMsg(null), 4000);
      }
    } catch (err: any) {
      setToastMsg(`Calculation error: ${err?.message || "Check backend connection"}`);
      setTimeout(() => setToastMsg(null), 4000);
    } finally {
      setLoading(false);
    }
  };

  const PRESET_CAPITALS = [
    { label: "₹1 Lakh", value: 100000 },
    { label: "₹2.5 Lakh", value: 250000 },
    { label: "₹5 Lakh", value: 500000 },
    { label: "₹10 Lakh", value: 1000000 },
    { label: "₹25 Lakh", value: 2500000 },
  ];

  return (
    <div className="glass-card p-6 border-border-subtle bg-bg-card space-y-6">
      {/* Toast */}
      {toastMsg && (
        <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-xs font-mono text-emerald-600 dark:text-emerald-400 flex items-center justify-between animate-fade-in">
          <span>{toastMsg}</span>
          <button onClick={() => setToastMsg(null)} className="cursor-pointer font-bold ml-2">✕</button>
        </div>
      )}

      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2.5">
            <span className="text-xl">💰</span>
            <h2 className="text-base font-extrabold text-zinc-900 dark:text-white">
              Institutional Capital & Budget Allocation Planner
            </h2>
          </div>
          <p className="text-xs text-zinc-500 dark:text-zinc-400 mt-1">
            Calculate mathematical strategy capital weights, prevent over-allocation, and isolate Paper vs. Live budgets.
          </p>
        </div>

        {/* Mode Pill Toggle */}
        <div className="flex items-center gap-1 bg-bg-hover p-1 rounded-xl border border-border-subtle font-mono text-xs">
          <button
            onClick={() => {
              setMode("paper");
              setCapital(1000000);
            }}
            className={`px-3 py-1.5 rounded-lg font-bold transition-all cursor-pointer ${
              mode === "paper"
                ? "bg-amber-500/20 text-amber-600 dark:text-amber-400 border border-amber-500/30 shadow-xs"
                : "text-zinc-500 hover:text-zinc-900 dark:hover:text-white"
            }`}
          >
            📝 Paper Capital
          </button>
          <button
            onClick={() => {
              setMode("live");
              setCapital(500000);
            }}
            className={`px-3 py-1.5 rounded-lg font-bold transition-all cursor-pointer ${
              mode === "live"
                ? "bg-emerald-500/20 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30 shadow-xs"
                : "text-zinc-500 hover:text-zinc-900 dark:hover:text-white"
            }`}
          >
            ⚡ Live Account Capital
          </button>
        </div>
      </div>

      {/* Controls Grid */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-5 pt-2 border-t border-border-subtle">
        {/* Total Capital Input */}
        <div className="space-y-2">
          <label className="text-xs font-bold text-zinc-700 dark:text-zinc-300 uppercase tracking-wider block">
            {mode === "paper" ? "Paper Simulation Capital (INR)" : "Actual Broker Capital (INR)"}
          </label>
          <div className="relative">
            <span className="absolute left-3 top-2 text-xs font-mono text-zinc-400">₹</span>
            <input
              type="number"
              step={10000}
              min={25000}
              value={capital}
              onChange={(e) => setCapital(Math.max(10000, Number(e.target.value)))}
              className="w-full pl-7 pr-3 py-2 rounded-xl bg-bg-hover border border-border-subtle text-sm font-mono font-bold text-zinc-900 dark:text-white focus:outline-none focus:border-purple-500"
            />
          </div>

          <div className="flex flex-wrap gap-1.5 pt-1">
            {PRESET_CAPITALS.map((preset) => (
              <button
                key={preset.value}
                onClick={() => setCapital(preset.value)}
                className={`px-2 py-1 rounded-md text-[10px] font-mono font-bold transition-all cursor-pointer ${
                  capital === preset.value
                    ? "bg-zinc-900 dark:bg-zinc-100 text-white dark:text-zinc-900"
                    : "bg-bg-hover text-zinc-500 hover:text-zinc-800 dark:hover:text-zinc-200"
                }`}
              >
                {preset.label}
              </button>
            ))}
          </div>
        </div>

        {/* Allocation Method */}
        <div className="space-y-2">
          <label className="text-xs font-bold text-zinc-700 dark:text-zinc-300 uppercase tracking-wider block">
            Mathematical Allocation Model
          </label>
          <div className="space-y-1.5 font-mono text-xs">
            {[
              { id: "hrp", label: "💎 Hierarchical Risk Parity (HRP)", desc: "Inverse volatility clustering & covariance" },
              { id: "sharpe_weighted", label: "🚀 Sharpe-Weighted Conviction", desc: "Higher budget to top walk-forward performers" },
              { id: "equal", label: "⚖️ Equal Weight Parity", desc: "Divides capital equally across active algorithms" },
            ].map((opt) => (
              <div
                key={opt.id}
                onClick={() => setMethod(opt.id as any)}
                className={`p-2.5 rounded-xl border transition-all cursor-pointer select-none ${
                  method === opt.id
                    ? "bg-purple-500/10 border-purple-500/40 text-purple-600 dark:text-purple-400 font-bold"
                    : "bg-bg-hover border-border-subtle text-zinc-600 dark:text-zinc-400 opacity-70 hover:opacity-100"
                }`}
              >
                <div className="text-xs">{opt.label}</div>
                <div className="text-[10px] opacity-75 font-normal">{opt.desc}</div>
              </div>
            ))}
          </div>
        </div>

        {/* Risk Per Trade & Guardrails */}
        <div className="space-y-2">
          <label className="text-xs font-bold text-zinc-700 dark:text-zinc-300 uppercase tracking-wider block">
            Risk & Position Caps
          </label>
          <div className="p-3.5 rounded-xl bg-bg-hover border border-border-subtle space-y-2.5 font-mono text-xs">
            <div className="flex justify-between items-center">
              <span className="text-zinc-500">Risk / Trade:</span>
              <select
                value={riskPct}
                onChange={(e) => setRiskPct(Number(e.target.value))}
                className="px-2 py-1 rounded bg-bg-card border border-border-subtle font-bold text-zinc-800 dark:text-zinc-200"
              >
                <option value={0.005}>0.5% (Conservative)</option>
                <option value={0.01}>1.0% (Standard Parity)</option>
                <option value={0.015}>1.5% (Growth)</option>
                <option value={0.02}>2.0% (Aggressive)</option>
              </select>
            </div>
            <div className="flex justify-between text-zinc-500 pt-1 border-t border-border-subtle/60">
              <span>Max ₹ Loss / Trade:</span>
              <strong className="text-rose-600 dark:text-rose-400">{formatCurrency(capital * riskPct)}</strong>
            </div>
            <div className="flex justify-between text-zinc-500">
              <span>Single Position Cap (15%):</span>
              <strong className="text-zinc-800 dark:text-zinc-200">{formatCurrency(capital * 0.15)}</strong>
            </div>
            <div className="flex justify-between text-zinc-500">
              <span>Sector Cap (30%):</span>
              <strong className="text-zinc-800 dark:text-zinc-200">{formatCurrency(capital * 0.30)}</strong>
            </div>
          </div>

          <button
            onClick={() => handlePlanAndApply(true)}
            disabled={loading}
            className="w-full py-2.5 rounded-xl bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-500 hover:to-indigo-500 text-white text-xs font-bold font-mono shadow-md shadow-purple-500/20 active:scale-95 cursor-pointer disabled:opacity-50 transition-all flex items-center justify-center gap-2"
          >
            <span>{loading ? "⏳ Calculating Allocation..." : "⚡ Calculate & Apply Strategy Budgets"}</span>
          </button>
        </div>
      </div>

      {/* Allocation Preview Table (if generated) */}
      {result?.allocations && (
        <div className="pt-4 border-t border-border-subtle space-y-3 animate-fade-in">
          <div className="flex items-center justify-between text-xs font-mono">
            <span className="font-bold text-zinc-900 dark:text-white uppercase tracking-wider">
              Allocated Budget Breakdown ({result.enabled_count} Active Strategies)
            </span>
            <span className="text-emerald-600 dark:text-emerald-400 font-bold">
              Total Budgeted: {formatCurrency(result.total_allocated)} / {formatCurrency(result.capital)}
            </span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5 max-h-64 overflow-y-auto pr-1">
            {Object.entries(result.allocations).map(([code, item]: [string, any]) => (
              <div
                key={code}
                className="p-3 rounded-xl bg-bg-hover border border-border-subtle flex items-center justify-between font-mono text-xs"
              >
                <div className="min-w-0 pr-2">
                  <span className="font-bold text-zinc-900 dark:text-zinc-100 block truncate">
                    {item.strategy_name}
                  </span>
                  <span className="text-[10px] text-zinc-500">{code} · Weight: {item.weight_pct}%</span>
                </div>
                <div className="text-right flex-shrink-0">
                  <span className="font-extrabold text-purple-600 dark:text-purple-400 block">
                    {formatCurrency(item.allocated_budget)}
                  </span>
                  <span className="text-[9px] text-zinc-400">
                    Max Risk: {formatCurrency(item.max_risk_inr)}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

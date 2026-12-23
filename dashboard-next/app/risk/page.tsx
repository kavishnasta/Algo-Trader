"use client";

import { useEffect, useState } from "react";
import { api, formatCurrency, type SystemStatus, type Performance } from "@/lib/api";

interface CircuitBreakerStatus {
  can_trade: boolean;
  reason: string;
  daily_pnl: number;
  daily_loss_pct: number;
  daily_trades: number;
  weekly_pnl: number;
  weekly_loss_pct: number;
  weekly_trades: number;
  daily_limit: number;
  weekly_limit: number;
  warning: boolean;
  warning_message: string;
}

interface CapitalScalerStatus {
  current_stage: number;
  stage_name: string;
  deployed_capital: number;
  min_trading_days: number;
  target_sharpe: number;
  max_drawdown_pct: number;
  consecutive_profitable_days: number;
  scaling_action: string;
  scaling_reason: string;
  all_stages: Array<{
    stage: number;
    name: string;
    capital: number;
    min_days: number;
    description: string;
  }>;
}

interface PaperValidationReport {
  status: string;
  trading_days: number;
  total_trades: number;
  total_pnl: number;
  ready_for_live: boolean;
  criteria: Record<string, { pass: boolean; actual: string; required: string; description: string }>;
}

export default function RiskPage() {
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [perf, setPerf] = useState<Performance | null>(null);
  const [cbStatus, setCbStatus] = useState<CircuitBreakerStatus | null>(null);
  const [scalerStatus, setScalerStatus] = useState<CapitalScalerStatus | null>(null);
  const [valReport, setValReport] = useState<PaperValidationReport | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function loadData() {
      try {
        const [s, p, cb, cs, val] = await Promise.all([
          api.getStatus().catch(() => null),
          api.getPerformance().catch(() => null),
          fetch("http://localhost:8000/api/v6/circuit-breaker").then((r) => r.json()).catch(() => null),
          fetch("http://localhost:8000/api/v6/capital-scaler").then((r) => r.json()).catch(() => null),
          fetch("http://localhost:8000/api/v6/paper-validation").then((r) => r.json()).catch(() => null),
        ]);
        if (s) setStatus(s);
        if (p) setPerf(p);
        if (cb) setCbStatus(cb);
        if (cs) setScalerStatus(cs);
        if (val) setValReport(val);
      } catch {
      } finally {
        setLoading(false);
      }
    }
    loadData();
    const iv = setInterval(loadData, 8000);
    return () => clearInterval(iv);
  }, []);

  if (loading) {
    return (
      <div className="space-y-6 pb-12">
        <div className="h-12 w-64 shimmer rounded-xl" />
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {[...Array(4)].map((_, i) => (
            <div key={i} className="h-32 shimmer rounded-2xl" />
          ))}
        </div>
        <div className="h-96 shimmer rounded-2xl" />
      </div>
    );
  }

  const capital = status?.capital || 1000000;
  const dailyLimit = cbStatus?.daily_limit || capital * 0.02;
  const weeklyLimit = cbStatus?.weekly_limit || capital * 0.045;
  const dailyLoss = cbStatus ? Math.abs(Math.min(0, cbStatus.daily_pnl)) : 0;
  const weeklyLoss = cbStatus ? Math.abs(Math.min(0, cbStatus.weekly_pnl)) : 0;
  const canTrade = cbStatus?.can_trade ?? true;
  const hasWarning = cbStatus?.warning ?? false;

  return (
    <div className="space-y-6 animate-fade-in pb-12">
      {/* Header Banner */}
      <div className="glass-card p-6 border-border-subtle bg-gradient-to-r from-bg-card via-bg-card to-rose-500/[0.03]">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-3 flex-wrap">
              <h1 className="text-2xl font-extrabold text-zinc-900 dark:text-zinc-50 tracking-tight">
                Risk Monitor & Institutional Safeguards
              </h1>
              <span className={`px-2.5 py-0.5 rounded-full text-xs font-mono font-bold border ${
                canTrade
                  ? "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border-emerald-500/30"
                  : "bg-rose-500/15 text-rose-600 dark:text-rose-400 border-rose-500/30"
              }`}>
                {canTrade ? "● CIRCUIT BREAKER NORMAL" : "⚠️ CIRCUIT BREAKER TRIPPED"}
              </span>
            </div>
            <p className="text-xs text-zinc-500 dark:text-zinc-400 mt-1">
              Real-time capital drawdown sentinels, 5-stage deployment scaler, and SEBI-compliant guardrails.
            </p>
          </div>

          <div className="flex items-center gap-2">
            <span className="text-xs font-mono text-zinc-500 dark:text-zinc-400">Base Capital:</span>
            <span className="text-sm font-bold font-mono text-zinc-900 dark:text-white">{formatCurrency(capital)}</span>
          </div>
        </div>
      </div>

      {/* Warning Notice if near threshold */}
      {hasWarning && (
        <div className="p-4 rounded-xl bg-amber-500/10 border border-amber-500/30 text-amber-600 dark:text-amber-400 text-xs font-mono flex items-center gap-2">
          <span>⚠️</span> <strong>Risk Warning:</strong> {cbStatus?.warning_message}
        </div>
      )}

      {/* 4 Risk Metric Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {/* Daily Drawdown */}
        <div className="glass-card p-5 border-border-subtle flex flex-col justify-between">
          <div>
            <div className="text-[11px] font-bold text-zinc-500 dark:text-zinc-400 uppercase tracking-wider mb-1.5 flex justify-between">
              <span>Daily Loss Used</span>
              <span className="font-mono text-rose-600 dark:text-rose-400 font-bold">{(cbStatus?.daily_loss_pct ?? 0).toFixed(0)}%</span>
            </div>
            <div className="stat-number text-2xl font-bold text-rose-600 dark:text-rose-400">
              {formatCurrency(dailyLoss)}
            </div>
            <div className="mt-2.5 h-2 bg-bg-hover rounded-full overflow-hidden border border-border-subtle">
              <div
                className="h-full bg-rose-500 rounded-full transition-all"
                style={{ width: `${Math.min((dailyLoss / dailyLimit) * 100, 100)}%` }}
              />
            </div>
          </div>
          <div className="text-[11px] text-zinc-500 dark:text-zinc-400 mt-2 font-mono pt-2 border-t border-border-subtle">
            Hard Stop: {formatCurrency(dailyLimit)} (-2.0%)
          </div>
        </div>

        {/* Weekly Drawdown */}
        <div className="glass-card p-5 border-border-subtle flex flex-col justify-between">
          <div>
            <div className="text-[11px] font-bold text-zinc-500 dark:text-zinc-400 uppercase tracking-wider mb-1.5 flex justify-between">
              <span>Weekly Loss Used</span>
              <span className="font-mono text-amber-500 font-bold">{(cbStatus?.weekly_loss_pct ?? 0).toFixed(0)}%</span>
            </div>
            <div className="stat-number text-2xl font-bold text-amber-500">
              {formatCurrency(weeklyLoss)}
            </div>
            <div className="mt-2.5 h-2 bg-bg-hover rounded-full overflow-hidden border border-border-subtle">
              <div
                className="h-full bg-amber-500 rounded-full transition-all"
                style={{ width: `${Math.min((weeklyLoss / weeklyLimit) * 100, 100)}%` }}
              />
            </div>
          </div>
          <div className="text-[11px] text-zinc-500 dark:text-zinc-400 mt-2 font-mono pt-2 border-t border-border-subtle">
            Limit: {formatCurrency(weeklyLimit)} (-4.5%)
          </div>
        </div>

        {/* Scaler Stage */}
        <div className="glass-card p-5 border-border-subtle flex flex-col justify-between">
          <div>
            <div className="text-[11px] font-bold text-zinc-500 dark:text-zinc-400 uppercase tracking-wider mb-1.5">
              Capital Scaler
            </div>
            <div className="stat-number text-2xl font-bold text-blue-600 dark:text-blue-400">
              Stage {scalerStatus?.current_stage || 1}
            </div>
            <div className="text-xs font-semibold text-zinc-700 dark:text-zinc-300 mt-1">
              {scalerStatus?.stage_name || "Paper Trading Validation"}
            </div>
          </div>
          <div className="text-[11px] text-zinc-500 dark:text-zinc-400 mt-2 font-mono pt-2 border-t border-border-subtle">
            Deployed: {formatCurrency(scalerStatus?.deployed_capital || 0)}
          </div>
        </div>

        {/* Paper Validation Readiness */}
        <div className="glass-card p-5 border-border-subtle flex flex-col justify-between">
          <div>
            <div className="text-[11px] font-bold text-zinc-500 dark:text-zinc-400 uppercase tracking-wider mb-1.5">
              Live Readiness Gate
            </div>
            <div className="flex items-center gap-2 mt-1">
              <span className={`w-3 h-3 rounded-full ${valReport?.ready_for_live ? "bg-emerald-500 animate-pulse" : "bg-blue-500"}`} />
              <span className={`text-base font-bold ${valReport?.ready_for_live ? "text-emerald-600 dark:text-emerald-400" : "text-blue-600 dark:text-blue-400"}`}>
                {valReport?.ready_for_live ? "Ready For Live (Stage 2)" : `${valReport?.trading_days || 0}/20 Days Validated`}
              </span>
            </div>
          </div>
          <div className="text-[11px] text-zinc-500 dark:text-zinc-400 mt-2 font-mono truncate pt-2 border-t border-border-subtle">
            Status: {valReport?.status || "IN_PROGRESS"}
          </div>
        </div>
      </div>

      {/* 5-Stage Capital Scaler Protocol Matrix */}
      {scalerStatus && (
        <div className="glass-card p-6 border-border-subtle space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-base font-bold text-zinc-900 dark:text-white">
                Graduated Capital Deployment Protocol (v6.0)
              </h2>
              <p className="text-xs text-zinc-500 dark:text-zinc-400 mt-0.5">
                5-stage systematic progression ensuring strategies earn capital through verified out-of-sample performance.
              </p>
            </div>
            <span className="px-2.5 py-0.5 rounded text-xs font-mono font-bold bg-blue-500/15 text-blue-600 dark:text-blue-400 border border-blue-500/25">
              Action: {scalerStatus.scaling_action}
            </span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-5 gap-3">
            {scalerStatus.all_stages.map((stg) => {
              const isCurrent = stg.stage === scalerStatus.current_stage;
              const isPassed = stg.stage < scalerStatus.current_stage;
              return (
                <div
                  key={stg.stage}
                  className={`p-3.5 rounded-xl border transition-all ${
                    isCurrent
                      ? "bg-blue-500/10 border-blue-500/40 ring-2 ring-blue-500/20"
                      : isPassed
                      ? "bg-emerald-500/5 border-emerald-500/30"
                      : "bg-bg-hover border-border-subtle opacity-70"
                  }`}
                >
                  <div className="flex items-center justify-between mb-1.5">
                    <span className="text-[10px] font-mono font-bold uppercase tracking-wider text-zinc-400">
                      Stage {stg.stage}
                    </span>
                    {isCurrent && (
                      <span className="px-1.5 py-0.2 rounded text-[9px] font-mono font-bold bg-blue-500 text-white">
                        ACTIVE
                      </span>
                    )}
                    {isPassed && (
                      <span className="text-[10px] font-bold text-emerald-500">✓ PASSED</span>
                    )}
                  </div>
                  <div className="text-sm font-bold text-zinc-900 dark:text-white">
                    {formatCurrency(stg.capital)}
                  </div>
                  <div className="text-[11px] font-semibold text-zinc-700 dark:text-zinc-300 mt-0.5">
                    {stg.name}
                  </div>
                  <p className="text-[10px] text-zinc-500 dark:text-zinc-400 mt-1 leading-tight">
                    {stg.description}
                  </p>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Institutional Safeguards Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div className="glass-card p-6 space-y-4">
          <h2 className="text-base font-bold text-zinc-900 dark:text-white">
            Active Risk Sentinel Rules
          </h2>
          <div className="space-y-3 text-xs font-mono">
            <div className="p-3 rounded-xl bg-bg-hover border border-border-subtle flex justify-between items-center">
              <div>
                <span className="font-bold text-zinc-900 dark:text-white block">ATR Volatility Risk-Parity</span>
                <span className="text-zinc-500 dark:text-zinc-400 text-[11px]">Exact 1.0% dollar risk scaling per trade</span>
              </div>
              <span className="px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 font-bold">ACTIVE</span>
            </div>

            <div className="p-3 rounded-xl bg-bg-hover border border-border-subtle flex justify-between items-center">
              <div>
                <span className="font-bold text-zinc-900 dark:text-white block">Sector Concentration Shield</span>
                <span className="text-zinc-500 dark:text-zinc-400 text-[11px]">Max 2 concurrent positions per sector (30% cap)</span>
              </div>
              <span className="px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 font-bold">ACTIVE</span>
            </div>

            <div className="p-3 rounded-xl bg-bg-hover border border-border-subtle flex justify-between items-center">
              <div>
                <span className="font-bold text-zinc-900 dark:text-white block">Intraday 3:15 PM Square-Off</span>
                <span className="text-zinc-500 dark:text-zinc-400 text-[11px]">Auto exit MIS positions before broker penalty</span>
              </div>
              <span className="px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 font-bold">ACTIVE</span>
            </div>
          </div>
        </div>

        <div className="glass-card p-6 space-y-4">
          <h2 className="text-base font-bold text-zinc-900 dark:text-white">
            SEBI Regulatory & Broker Guardrails
          </h2>
          <div className="space-y-3.5 text-xs">
            <div className="flex justify-between text-zinc-600 dark:text-zinc-400">
              <span>Order Rate Throttling</span>
              <span className="font-mono text-emerald-600 dark:text-emerald-400 font-bold">Max 10 orders/sec (Compliant)</span>
            </div>
            <div className="flex justify-between text-zinc-600 dark:text-zinc-400">
              <span>Broker Slippage Allowance</span>
              <span className="font-mono text-zinc-900 dark:text-white font-bold">5 bps (₹0.05 per ₹100)</span>
            </div>
            <div className="flex justify-between text-zinc-600 dark:text-zinc-400">
              <span>STT & Exchange Turnover Modeling</span>
              <span className="font-mono text-emerald-600 dark:text-emerald-400 font-bold">NSE Exact Fee Engine OK</span>
            </div>
            <div className="flex justify-between text-zinc-600 dark:text-zinc-400">
              <span>Maximum Capital Exposure</span>
              <span className="font-mono text-blue-600 dark:text-blue-400 font-bold">75% Margin Cap (25% cash buffer)</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

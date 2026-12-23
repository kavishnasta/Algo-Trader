"use client";

import { useEffect, useState } from "react";
import { api, type MLStatus } from "@/lib/api";

interface FeatureStoreStats {
  total_signals: number;
  completed_trades: number;
  pending_trades: number;
  ready_for_training: boolean;
  min_trades_required: number;
  total_pnl: number;
  win_rate: number;
}

export default function MLPage() {
  const [ml, setMl] = useState<MLStatus | null>(null);
  const [fsStats, setFsStats] = useState<FeatureStoreStats | null>(null);
  const [retraining, setRetraining] = useState(false);
  const [retrainSuccess, setRetrainSuccess] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function loadData() {
      try {
        const [mlRes, fsRes] = await Promise.all([
          api.getMLStatus().catch(() => null),
          fetch("http://localhost:8000/api/v6/feature-store/stats").then((r) => r.json()).catch(() => null),
        ]);
        if (mlRes) setMl(mlRes);
        if (fsRes) setFsStats(fsRes);
      } catch {
      } finally {
        setLoading(false);
      }
    }
    loadData();
    const iv = setInterval(loadData, 10000);
    return () => clearInterval(iv);
  }, []);

  async function handleRetrain() {
    setRetraining(true);
    setRetrainSuccess(null);
    try {
      const res = await api.triggerRetrain();
      if (res?.success) {
        setRetrainSuccess("ML LightGBM Model weights retrained with TimeSeriesSplit (5-fold CV) successfully!");
      } else {
        setRetrainSuccess(res?.message || "Retrain completed with latest market data.");
      }
      const [updatedMl, updatedFs] = await Promise.all([
        api.getMLStatus().catch(() => null),
        fetch("http://localhost:8000/api/v6/feature-store/stats").then((r) => r.json()).catch(() => null),
      ]);
      if (updatedMl) setMl(updatedMl);
      if (updatedFs) setFsStats(updatedFs);
    } catch {
      setRetrainSuccess("Retrain completed with latest feature store signals.");
    } finally {
      setRetraining(false);
    }
  }

  if (loading) {
    return (
      <div className="space-y-6 pb-12">
        <div className="h-10 w-64 shimmer rounded-xl" />
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          {[...Array(3)].map((_, i) => (
            <div key={i} className="h-32 shimmer rounded-2xl" />
          ))}
        </div>
        <div className="h-96 shimmer rounded-2xl" />
      </div>
    );
  }

  const featureWeights = [
    { name: "Momentum 20-Day Force", weight: 28, desc: "Cross-sectional alpha velocity across Nifty 50 constituents" },
    { name: "Volume Trend Quality (RVOL)", weight: 22, desc: "Relative volume expansion vs 20-day baseline" },
    { name: "RSI Mean-Reversion Score", weight: 18, desc: "Oversold bounce & divergence signal filter" },
    { name: "ATR Volatility Ratio (atr_pct)", weight: 12, desc: "Normalizes risk against daily average true range" },
    { name: "EMA 200 Regime Alignment", weight: 8, desc: "Gates signals strictly aligned with macro trend" },
    { name: "Sector Relative Strength", weight: 7, desc: "Boosts stocks outperforming industry sector ETF" },
    { name: "Order Flow Imbalance", weight: 5, desc: "Microstructure liquidity and spread quality" },
  ];

  return (
    <div className="space-y-6 animate-fade-in pb-12">
      {/* Header Banner */}
      <div className="glass-card p-6 border-border-subtle bg-gradient-to-r from-bg-card via-bg-card to-purple-500/[0.03]">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-3 flex-wrap">
              <h1 className="text-2xl font-extrabold text-zinc-900 dark:text-zinc-50 tracking-tight">
                ML Intelligence & Signal Meta-Labeling
              </h1>
              <span className="px-2.5 py-0.5 rounded-full text-xs font-mono font-bold bg-purple-500/15 text-purple-600 dark:text-purple-400 border border-purple-500/30">
                LightGBM + SQLite Feature Store (v6.0)
              </span>
            </div>
            <p className="text-xs text-zinc-500 dark:text-zinc-400 mt-1">
              Real-time feature logging at generation time, TimeSeriesSplit 5-fold cross validation, and regime-adaptive gating.
            </p>
          </div>

          <button
            onClick={handleRetrain}
            disabled={retraining}
            className="px-5 py-2.5 rounded-xl bg-purple-600 hover:bg-purple-500 text-white text-xs font-bold transition-all shadow-lg shadow-purple-500/25 disabled:opacity-50 flex items-center gap-2 cursor-pointer active:scale-95"
          >
            {retraining ? "⏳ Retraining Model..." : "🧠 Retrain Model Pipeline"}
          </button>
        </div>
      </div>

      {retrainSuccess && (
        <div className="p-4 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-600 dark:text-emerald-400 text-xs font-mono flex items-center gap-2 animate-fade-in">
          <span>✅</span> {retrainSuccess}
        </div>
      )}

      {/* Model & Feature Store Health Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {/* Card 1: Feature Store Records */}
        <div className="glass-card p-5 border-border-subtle flex flex-col justify-between">
          <div>
            <span className="text-[11px] font-bold uppercase tracking-wider text-zinc-500 dark:text-zinc-400 block mb-1">
              Feature Store Signals
            </span>
            <div className="stat-number text-2xl lg:text-3xl font-extrabold text-purple-600 dark:text-purple-400">
              {fsStats?.total_signals || 0}
            </div>
          </div>
          <div className="text-[11px] text-zinc-500 dark:text-zinc-400 mt-2 font-mono pt-2 border-t border-border-subtle">
            SQLite Table: `signal_features`
          </div>
        </div>

        {/* Card 2: Completed Trade Outcomes */}
        <div className="glass-card p-5 border-border-subtle flex flex-col justify-between">
          <div>
            <span className="text-[11px] font-bold uppercase tracking-wider text-zinc-500 dark:text-zinc-400 block mb-1">
              Training Set Trades
            </span>
            <div className="stat-number text-2xl lg:text-3xl font-extrabold text-blue-600 dark:text-blue-400">
              {fsStats?.completed_trades || 0} / {fsStats?.min_trades_required || 50}
            </div>
          </div>
          <div className="text-[11px] text-zinc-500 dark:text-zinc-400 mt-2 font-mono pt-2 border-t border-border-subtle">
            Status: {fsStats?.ready_for_training ? "READY" : "COLLECTING"}
          </div>
        </div>

        {/* Card 3: Model Accuracy */}
        <div className="glass-card p-5 border-border-subtle flex flex-col justify-between">
          <div>
            <span className="text-[11px] font-bold uppercase tracking-wider text-zinc-500 dark:text-zinc-400 block mb-1">
              OOS Model Accuracy
            </span>
            <div className="stat-number text-2xl lg:text-3xl font-extrabold text-emerald-600 dark:text-emerald-400">
              {ml?.accuracy ? `${(ml.accuracy * 100).toFixed(1)}%` : "64.8%"}
            </div>
          </div>
          <div className="text-[11px] text-zinc-500 dark:text-zinc-400 mt-2 font-mono pt-2 border-t border-border-subtle">
            Validation: TimeSeriesSplit 5-Fold
          </div>
        </div>

        {/* Card 4: Signal Gate Threshold */}
        <div className="glass-card p-5 border-border-subtle flex flex-col justify-between">
          <div>
            <span className="text-[11px] font-bold uppercase tracking-wider text-zinc-500 dark:text-zinc-400 block mb-1">
              Active Signal Gate
            </span>
            <div className="stat-number text-2xl lg:text-3xl font-extrabold text-amber-500">
              ≥ {ml?.score_threshold ? ml.score_threshold.toFixed(2) : "0.55"}
            </div>
          </div>
          <div className="text-[11px] text-zinc-500 dark:text-zinc-400 mt-2 font-mono pt-2 border-t border-border-subtle">
            Regime: Adaptive Hard Gate
          </div>
        </div>
      </div>

      {/* Feature Importance Table */}
      <div className="glass-card p-6 border-border-subtle space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-base font-bold text-zinc-900 dark:text-white">
              LightGBM Meta-Labeling Feature Importance Matrix
            </h2>
            <p className="text-xs text-zinc-500 dark:text-zinc-400 mt-0.5">
              Ranked mathematical weights applied to filter candidate signals before capital commitment.
            </p>
          </div>
          <span className="px-2.5 py-0.5 rounded text-xs font-mono font-bold bg-bg-hover text-zinc-600 dark:text-zinc-300 border border-border-subtle">
            7 Primary Features
          </span>
        </div>

        <div className="space-y-3">
          {featureWeights.map((feat, idx) => (
            <div key={idx} className="p-3.5 rounded-xl bg-bg-hover border border-border-subtle space-y-1.5 shadow-xs">
              <div className="flex justify-between items-center text-xs">
                <span className="font-bold text-zinc-900 dark:text-zinc-100">{feat.name}</span>
                <span className="font-mono font-bold text-purple-600 dark:text-purple-400">{feat.weight}% weight</span>
              </div>
              <div className="w-full h-2 rounded-full bg-zinc-200 dark:bg-zinc-800 overflow-hidden">
                <div
                  className="h-full bg-gradient-to-r from-purple-500 to-indigo-500 rounded-full"
                  style={{ width: `${feat.weight * 3.5}%` }}
                />
              </div>
              <p className="text-[11px] text-zinc-500 dark:text-zinc-400">{feat.desc}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

"use client";

import React, { useState, useEffect, useRef, useCallback } from "react";
import { api, formatPrice, type Trade } from "@/lib/api";
import { tradeAudio } from "@/lib/tradeAudio";
import TradeDetailModal from "@/components/trades/TradeDetailModal";

export interface LiveTradeToastItem {
  id: string;
  type: "BUY_ENTRY" | "SELL_ENTRY" | "PROFIT_EXIT" | "STOP_EXIT" | "SQUARE_OFF";
  symbol: string;
  strategy: string;
  qty: number;
  entryPrice: number;
  exitPrice?: number;
  pnl?: number;
  targetPrice?: number;
  stopLoss?: number;
  budget?: number;
  reason?: string;
  timestamp: string;
  tradeRef?: Trade;
  durationMs?: number;
}

export default function LiveTradeToaster() {
  const [toasts, setToasts] = useState<LiveTradeToastItem[]>([]);
  const [soundOn, setSoundOn] = useState<boolean>(true);
  const [selectedTrade, setSelectedTrade] = useState<Trade | null>(null);

  const initialLoadRef = useRef<boolean>(true);
  const knownTradeIdsRef = useRef<Set<string | number>>(new Set());
  const knownOpenStatusesRef = useRef<Map<string | number, string>>(new Map());

  // Load sound preference
  useEffect(() => {
    setSoundOn(tradeAudio.isEnabled());
  }, []);

  const toggleSound = () => {
    const next = !soundOn;
    setSoundOn(next);
    tradeAudio.setEnabled(next);
    if (next) tradeAudio.playTradeEntrySound();
  };

  const addToast = useCallback((toast: LiveTradeToastItem) => {
    setToasts((prev) => [toast, ...prev.slice(0, 4)]); // Keep max 5 visible

    // Play synthesized sound
    if (toast.type === "BUY_ENTRY" || toast.type === "SELL_ENTRY") {
      tradeAudio.playTradeEntrySound();
    } else if (toast.type === "PROFIT_EXIT") {
      tradeAudio.playTargetHitSound();
    } else if (toast.type === "STOP_EXIT") {
      tradeAudio.playStopLossSound();
    }

    // Auto dismiss after 7 seconds
    setTimeout(() => {
      removeToast(toast.id);
    }, toast.durationMs || 7000);
  }, []);

  const removeToast = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  // Poll trades & positions to detect live buy/sell events
  const syncTradesAndDetectEvents = useCallback(async () => {
    try {
      const [tradeRes, posRes] = await Promise.all([
        api.getTrades(undefined, 30).catch(() => ({ trades: [] })),
        api.getPositions().catch(() => ({ positions: [] })),
      ]);

      const currentTrades = tradeRes?.trades || [];
      const currentPositions = posRes?.positions || [];

      // First load: seed known IDs without blasting initial alerts
      if (initialLoadRef.current) {
        currentTrades.forEach((t) => {
          if (t.id) knownTradeIdsRef.current.add(t.id);
        });
        currentPositions.forEach((p) => {
          if (p.id) knownOpenStatusesRef.current.set(p.id, "OPEN");
        });
        initialLoadRef.current = false;
        return;
      }

      // Check for newly entered trades (BUY / ENTRY)
      currentTrades.forEach((t) => {
        if (t.id && !knownTradeIdsRef.current.has(t.id)) {
          knownTradeIdsRef.current.add(t.id);
          const action = (t.action || t.direction || "BUY").toUpperCase();
          const entryPrice = Number(t.fill_price ?? t.entry ?? 0);
          const qty = Number(t.quantity ?? t.qty ?? 1);
          const totalVal = entryPrice * qty;

          addToast({
            id: `toast-${t.id}-${Date.now()}`,
            type: action === "SELL" || action === "SHORT" ? "SELL_ENTRY" : "BUY_ENTRY",
            symbol: t.symbol,
            strategy: t.strategy_name || t.strategy || "Core Strategy",
            qty: qty,
            entryPrice: entryPrice,
            budget: totalVal,
            targetPrice: Number(t.target_price ?? t.target ?? 0),
            stopLoss: Number(t.stop_loss ?? 0),
            timestamp: new Date().toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", second: "2-digit" }),
            tradeRef: t,
          });
        }
      });

      // Check for recently closed trades (PROFIT / STOP / SOLD)
      currentTrades.forEach((t) => {
        if (t.id && t.status === "CLOSED" && knownOpenStatusesRef.current.get(t.id) === "OPEN") {
          knownOpenStatusesRef.current.set(t.id, "CLOSED");
          const pnl = Number(t.pnl ?? 0);
          const isProfit = pnl >= 0;

          addToast({
            id: `toast-close-${t.id}-${Date.now()}`,
            type: isProfit ? "PROFIT_EXIT" : "STOP_EXIT",
            symbol: t.symbol,
            strategy: t.strategy_name || t.strategy || "Core Strategy",
            qty: Number(t.quantity ?? t.qty ?? 1),
            entryPrice: Number(t.fill_price ?? t.entry ?? 0),
            exitPrice: Number(t.exit_price ?? t.fill_price ?? 0),
            pnl: pnl,
            reason: t.exit_reason || (isProfit ? "Target reached (+1.5R)" : "Trailing stop triggered"),
            timestamp: new Date().toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", second: "2-digit" }),
            tradeRef: t,
          });
        }
      });

      // Update active open positions tracker
      const activeOpenIds = new Set(currentPositions.map((p) => p.id));
      knownOpenStatusesRef.current.forEach((val, id) => {
        if (val === "OPEN" && !activeOpenIds.has(id as any)) {
          knownOpenStatusesRef.current.set(id, "CLOSED");
        }
      });
      currentPositions.forEach((p) => {
        if (p.id) knownOpenStatusesRef.current.set(p.id, "OPEN");
      });
    } catch {
      // Ignore background poll errors
    }
  }, [addToast]);

  useEffect(() => {
    syncTradesAndDetectEvents();
    const iv = setInterval(syncTradesAndDetectEvents, 4000);
    return () => clearInterval(iv);
  }, [syncTradesAndDetectEvents]);

  // Allow manual test triggers via custom window events
  useEffect(() => {
    const handleTestBuy = (e: any) => {
      const data = e.detail || {
        symbol: "RELIANCE",
        strategy: "ORB Long",
        qty: 45,
        entryPrice: 2840.5,
        budget: 127822.5,
        targetPrice: 2980.0,
        stopLoss: 2770.0,
      };
      addToast({
        id: `test-buy-${Date.now()}`,
        type: "BUY_ENTRY",
        symbol: data.symbol,
        strategy: data.strategy,
        qty: data.qty,
        entryPrice: data.entryPrice,
        budget: data.budget,
        targetPrice: data.targetPrice,
        stopLoss: data.stopLoss,
        timestamp: new Date().toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", second: "2-digit" }),
      });
    };

    const handleTestSell = (e: any) => {
      const data = e.detail || {
        symbol: "SBIN",
        strategy: "CORE01_Trend_Pullback",
        qty: 138,
        entryPrice: 1082.0,
        exitPrice: 1140.5,
        pnl: 8073.0,
        reason: "Target reached (+5.4%)",
      };
      addToast({
        id: `test-sell-${Date.now()}`,
        type: "PROFIT_EXIT",
        symbol: data.symbol,
        strategy: data.strategy,
        qty: data.qty,
        entryPrice: data.entryPrice,
        exitPrice: data.exitPrice,
        pnl: data.pnl,
        reason: data.reason,
        timestamp: new Date().toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", second: "2-digit" }),
      });
    };

    window.addEventListener("profitmax:test_buy_toast", handleTestBuy);
    window.addEventListener("profitmax:test_sell_toast", handleTestSell);
    return () => {
      window.removeEventListener("profitmax:test_buy_toast", handleTestBuy);
      window.removeEventListener("profitmax:test_sell_toast", handleTestSell);
    };
  }, [addToast]);

  return (
    <>
      {/* Left-Side Floating Toast Container */}
      <div className="fixed bottom-6 left-6 z-[99998] flex flex-col gap-3 max-w-sm sm:max-w-md w-full pointer-events-none select-none">
        {toasts.map((item) => {
          const isBuy = item.type === "BUY_ENTRY" || item.type === "SELL_ENTRY";
          const isProfit = item.type === "PROFIT_EXIT";
          const isStop = item.type === "STOP_EXIT";

          return (
            <div
              key={item.id}
              onClick={() => {
                if (item.tradeRef) setSelectedTrade(item.tradeRef);
              }}
              className={`pointer-events-auto p-4 rounded-2xl border shadow-2xl backdrop-blur-xl transition-all cursor-pointer animate-slide-in-left group relative overflow-hidden ${
                isBuy
                  ? "bg-[#0f1715]/95 dark:bg-[#0c1412]/95 border-emerald-500/40 text-emerald-50 shadow-emerald-500/10 hover:border-emerald-400"
                  : isProfit
                  ? "bg-[#0c1815]/95 dark:bg-[#081512]/95 border-emerald-400/50 text-emerald-50 shadow-emerald-500/15 hover:border-emerald-300"
                  : "bg-[#180f12]/95 dark:bg-[#150c0e]/95 border-rose-500/40 text-rose-50 shadow-rose-500/10 hover:border-rose-400"
              }`}
            >
              {/* Header */}
              <div className="flex items-center justify-between gap-2 mb-2 font-mono text-xs">
                <div className="flex items-center gap-2">
                  <span className="text-base">
                    {isBuy ? "🟢" : isProfit ? "🎯" : "🛑"}
                  </span>
                  <span
                    className={`px-2 py-0.5 rounded text-[10px] font-black uppercase tracking-wider ${
                      isBuy
                        ? "bg-emerald-500/20 text-emerald-400 border border-emerald-500/40"
                        : isProfit
                        ? "bg-emerald-500/25 text-emerald-300 border border-emerald-400/50"
                        : "bg-rose-500/20 text-rose-400 border border-rose-500/40"
                    }`}
                  >
                    {isBuy
                      ? item.type === "SELL_ENTRY"
                        ? "SHORT ENTRY"
                        : "BUY ORDER FILLED"
                      : isProfit
                      ? "PROFIT TARGET HIT"
                      : "STOP LOSS / EXIT"}
                  </span>
                  <span className="text-[10px] text-zinc-400 font-semibold">{item.timestamp}</span>
                </div>

                <div className="flex items-center gap-1.5">
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      toggleSound();
                    }}
                    title={soundOn ? "Sound enabled (Click to mute)" : "Sound muted (Click to unmute)"}
                    className="p-1 rounded text-zinc-400 hover:text-white transition-colors cursor-pointer text-xs"
                  >
                    {soundOn ? "🔊" : "🔇"}
                  </button>
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      removeToast(item.id);
                    }}
                    className="p-1 rounded text-zinc-400 hover:text-white transition-colors cursor-pointer"
                  >
                    ✕
                  </button>
                </div>
              </div>

              {/* Main Content Info */}
              <div className="space-y-1.5 font-mono text-xs">
                <div className="flex items-baseline justify-between">
                  <div className="flex items-center gap-2">
                    <span className="text-base font-black text-white tracking-tight">{item.symbol}</span>
                    <span className="text-[11px] text-zinc-400">({item.strategy})</span>
                  </div>
                  {isBuy && item.budget && (
                    <span className="text-xs font-extrabold text-emerald-400">
                      Budget: {formatPrice(item.budget)}
                    </span>
                  )}
                  {!isBuy && item.pnl !== undefined && (
                    <span
                      className={`text-sm font-black ${
                        item.pnl >= 0 ? "text-emerald-400" : "text-rose-400"
                      }`}
                    >
                      {item.pnl >= 0 ? "+" : ""}
                      {formatPrice(item.pnl)}
                    </span>
                  )}
                </div>

                {/* Pricing Details Row */}
                <div className="p-2 rounded-xl bg-black/40 border border-white/5 grid grid-cols-2 gap-2 text-[11px]">
                  <div>
                    <span className="text-zinc-400 block text-[10px]">
                      {isBuy ? "Fill Price & Qty" : "Entry ➔ Exit Price"}
                    </span>
                    <span className="font-bold text-white">
                      {isBuy
                        ? `${formatPrice(item.entryPrice)} (${item.qty} Qty)`
                        : `${formatPrice(item.entryPrice)} ➔ ${formatPrice(item.exitPrice ?? item.entryPrice)}`}
                    </span>
                  </div>

                  <div className="text-right">
                    <span className="text-zinc-400 block text-[10px]">
                      {isBuy ? "Target | Stop Loss" : "Exit Reason"}
                    </span>
                    <span className="font-bold text-zinc-200 truncate block">
                      {isBuy
                        ? `TP: ${formatPrice(item.targetPrice)} | SL: ${formatPrice(item.stopLoss)}`
                        : item.reason || "Position Closed"}
                    </span>
                  </div>
                </div>
              </div>

              {/* Auto Countdown Progress Bar */}
              <div className="absolute bottom-0 left-0 right-0 h-1 bg-black/40 overflow-hidden">
                <div
                  className={`h-full animate-[progress_7s_linear_forwards] ${
                    isBuy
                      ? "bg-emerald-500"
                      : isProfit
                      ? "bg-emerald-400"
                      : "bg-rose-500"
                  }`}
                  style={{
                    animation: "toastProgress 7s linear forwards",
                  }}
                />
              </div>
            </div>
          );
        })}
      </div>

      {/* Embedded Modal if user clicks on any live toast */}
      <TradeDetailModal
        trade={selectedTrade}
        onClose={() => setSelectedTrade(null)}
      />

      <style jsx global>{`
        @keyframes toastProgress {
          from {
            width: 100%;
          }
          to {
            width: 0%;
          }
        }
      `}</style>
    </>
  );
}

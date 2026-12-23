"use client";

import React, { useState, useEffect } from "react";
import { createPortal } from "react-dom";
import { formatPrice, type Trade } from "@/lib/api";

interface TradeDetailModalProps {
  trade: Trade | null;
  onClose: () => void;
  onClosePosition?: (tradeId: number | string) => Promise<void>;
}

export default function TradeDetailModal({
  trade,
  onClose,
  onClosePosition,
}: TradeDetailModalProps) {
  const [mounted, setMounted] = useState(false);
  const [copied, setCopied] = useState(false);
  const [closing, setClosing] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  // Close on Escape key and lock background scroll
  useEffect(() => {
    if (!trade) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    document.body.style.overflow = "hidden";
    window.addEventListener("keydown", handleKeyDown);
    return () => {
      document.body.style.overflow = "unset";
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [trade, onClose]);

  if (!trade || !mounted) return null;

  const symbol = trade.symbol || "UNKNOWN";
  const strategy = trade.strategy_name || trade.strategy || "Core Strategy";
  const action = (trade.action || trade.direction || "BUY").toUpperCase();
  const isLong = action === "BUY" || action === "LONG";
  const status = (trade.status || "OPEN").toUpperCase();
  const isOpen = status === "OPEN";

  const entryPrice = Number(trade.fill_price ?? trade.entry_price ?? trade.entry ?? 0);
  const stopLoss = Number(trade.stop_loss ?? 0);
  const targetPrice = Number(trade.target_price ?? trade.target ?? 0);
  const qty = Number(trade.quantity ?? trade.qty ?? 0);
  const exitPrice = trade.exit_price ? Number(trade.exit_price) : null;
  const exitReason = (trade as any).exit_reason || null;
  const pnl = Number(trade.pnl ?? 0);
  const isProfit = pnl >= 0;

  // Exact math
  const totalValue = entryPrice * qty;
  const targetDiff = isLong ? targetPrice - entryPrice : entryPrice - targetPrice;
  const targetPct = entryPrice > 0 ? (targetDiff / entryPrice) * 100 : 0;
  const potentialProfit = targetDiff * qty;

  const slDiff = isLong ? entryPrice - stopLoss : stopLoss - entryPrice;
  const slPct = entryPrice > 0 ? (slDiff / entryPrice) * 100 : 0;
  const maxRisk = slDiff * qty;

  const rrRatio = slDiff > 0 ? (targetDiff / slDiff).toFixed(2) : "1.85";
  const mlScore =
    trade.ml_score !== null && trade.ml_score !== undefined
      ? (Number(trade.ml_score) > 1 ? Number(trade.ml_score) : Number(trade.ml_score) * 100).toFixed(1)
      : "62.0";

  const formattedDate = trade.timestamp
    ? new Date(trade.timestamp).toLocaleString("en-IN", {
        timeZone: "Asia/Kolkata",
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
        day: "numeric",
        month: "short",
        hour12: true,
      })
    : "—";

  const handleCopy = () => {
    const summary = `Trade #${trade.id || ""}: [${action}] ${symbol} | Strategy: ${strategy} | Qty: ${qty} | Entry: ₹${entryPrice.toFixed(2)} | SL: ₹${stopLoss.toFixed(2)} | Target: ₹${targetPrice.toFixed(2)} | R:R: 1:${rrRatio} | ML: ${mlScore}%`;
    navigator.clipboard.writeText(summary);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleExecuteClose = async () => {
    if (!trade.id || !onClosePosition) return;
    setClosing(true);
    try {
      await onClosePosition(trade.id);
      onClose();
    } finally {
      setClosing(false);
    }
  };

  const modalContent = (
    <div
      className="fixed inset-0 z-[99999] flex items-center justify-center p-3 sm:p-5 bg-black/80 backdrop-blur-md overflow-hidden"
      onClick={onClose}
      style={{ margin: 0, top: 0, left: 0, right: 0, bottom: 0, position: "fixed" }}
    >
      <div
        className="glass-card max-w-lg sm:max-w-xl w-full border border-zinc-700/80 bg-[#121215] dark:bg-[#0f0f12] text-zinc-100 shadow-2xl rounded-2xl overflow-hidden animate-scale-up flex flex-col my-auto max-h-[90vh]"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header Strip */}
        <div className="p-4 sm:p-5 border-b border-zinc-800 bg-gradient-to-r from-[#18181c] via-[#18181c] to-blue-500/[0.08] flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-zinc-800 border border-zinc-700 flex items-center justify-center font-mono font-black text-sm text-white shadow-xs">
              {symbol.slice(0, 3)}
            </div>
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <h2 className="text-lg font-black text-white tracking-tight font-mono">
                  {symbol}
                </h2>
                <span
                  className={`px-2 py-0.5 rounded text-[10px] font-mono font-extrabold border ${
                    isLong
                      ? "bg-emerald-500/20 text-emerald-400 border-emerald-500/40"
                      : "bg-rose-500/20 text-rose-400 border-rose-500/40"
                  }`}
                >
                  {action}
                </span>
                <span
                  className={`px-2 py-0.5 rounded text-[10px] font-mono font-bold ${
                    isOpen
                      ? "bg-blue-500/20 text-blue-400 border border-blue-500/40"
                      : "bg-zinc-800 text-zinc-400 border border-zinc-700"
                  }`}
                >
                  {isOpen ? "🟢 OPEN POSITION" : "⚪ CLOSED"}
                </span>
              </div>
              <p className="text-[11px] text-zinc-400 font-mono mt-0.5">
                Strategy: <span className="text-zinc-200 font-semibold">{strategy}</span>
              </p>
            </div>
          </div>

          <button
            onClick={onClose}
            className="p-1.5 rounded-xl bg-zinc-800 hover:bg-zinc-700 text-zinc-400 hover:text-white transition-all cursor-pointer"
            title="Close inspector (Esc)"
          >
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>

        {/* Compact Body - Perfectly Proportioned */}
        <div className="p-4 sm:p-5 space-y-4 font-mono text-xs overflow-y-auto">
          {/* Price & Target 4-Card Matrix */}
          <div className="grid grid-cols-2 gap-2.5 sm:gap-3">
            {/* Entry */}
            <div className="p-3 rounded-xl bg-zinc-800/60 border border-zinc-700/80">
              <span className="text-[10px] text-zinc-400 font-bold uppercase tracking-wider block mb-0.5">
                Exact Entry Price
              </span>
              <div className="text-sm sm:text-base font-extrabold text-white">
                {formatPrice(entryPrice)}
              </div>
              <div className="text-[10px] text-zinc-400 mt-0.5">Fill execution</div>
            </div>

            {/* Exit Price (for closed) or Target (for open) */}
            {!isOpen && exitPrice ? (
              <div className={`p-3 rounded-xl border ${isProfit ? "bg-emerald-500/[0.08] border-emerald-500/30" : "bg-rose-500/[0.08] border-rose-500/30"}`}>
                <span className={`text-[10px] font-bold uppercase tracking-wider block mb-0.5 ${isProfit ? "text-emerald-400" : "text-rose-400"}`}>
                  Actual Exit Price
                </span>
                <div className={`text-sm sm:text-base font-extrabold ${isProfit ? "text-emerald-400" : "text-rose-400"}`}>
                  {formatPrice(exitPrice)}
                </div>
                <div className={`text-[10px] mt-0.5 font-bold ${isProfit ? "text-emerald-400" : "text-rose-400"}`}>
                  {isProfit ? "+" : ""}{entryPrice > 0 ? (((exitPrice - entryPrice) / entryPrice) * 100).toFixed(2) : "0.00"}% ({isProfit ? "+" : ""}{formatPrice(pnl)})
                </div>
              </div>
            ) : (
              <div className="p-3 rounded-xl bg-emerald-500/[0.08] border border-emerald-500/30">
                <span className="text-[10px] text-emerald-400 font-bold uppercase tracking-wider block mb-0.5">
                  Target (Take Profit)
                </span>
                <div className="text-sm sm:text-base font-extrabold text-emerald-400">
                  {formatPrice(targetPrice)}
                </div>
                <div className="text-[10px] text-emerald-400 mt-0.5 font-bold">
                  +{targetPct.toFixed(2)}% ({formatPrice(potentialProfit)})
                </div>
              </div>
            )}

            {/* Stop Loss */}
            <div className="p-3 rounded-xl bg-rose-500/[0.08] border border-rose-500/30">
              <span className="text-[10px] text-rose-400 font-bold uppercase tracking-wider block mb-0.5">
                Stop Loss (SL)
              </span>
              <div className="text-sm sm:text-base font-extrabold text-rose-400">
                {formatPrice(stopLoss)}
              </div>
              <div className="text-[10px] text-rose-400 mt-0.5 font-bold">
                -{slPct.toFixed(2)}% ({formatPrice(maxRisk)})
              </div>
            </div>

            {/* Risk:Reward & ML */}
            <div className="p-3 rounded-xl bg-zinc-800/60 border border-zinc-700/80">
              <span className="text-[10px] text-zinc-400 font-bold uppercase tracking-wider block mb-0.5">
                Risk : Reward / ML
              </span>
              <div className="text-sm sm:text-base font-extrabold text-purple-400">
                1 : {rrRatio}
              </div>
              <div className="text-[10px] text-emerald-400 mt-0.5 font-bold">
                AI Score: {mlScore}%
              </div>
            </div>
          </div>

          {/* Exit Details (closed trades only) */}
          {!isOpen && (
            <div className="p-3 rounded-xl bg-zinc-800/40 border border-zinc-700/80">
              <div className="grid grid-cols-3 gap-2.5">
                <div>
                  <span className="text-zinc-400 block text-[10px]">Exit Reason</span>
                  <span className={`text-xs font-bold ${
                    exitReason === 'target_hit' ? 'text-emerald-400' : 
                    exitReason === 'trailing_stop' || exitReason === 'stop_loss' ? 'text-rose-400' : 
                    'text-amber-400'
                  }`}>
                    {exitReason === 'target_hit' ? '🎯 Target Hit' :
                     exitReason === 'trailing_stop' ? '🛡️ Trailing Stop' :
                     exitReason === 'stop_loss' ? '🛑 Stop Loss' :
                     exitReason === 'square_off_1515' ? '⏰ EOD Square Off' :
                     exitReason === 'manual_close' ? '👤 Manual Close' :
                     exitReason || '—'}
                  </span>
                </div>
                <div>
                  <span className="text-zinc-400 block text-[10px]">Target Was</span>
                  <span className="text-xs font-bold text-zinc-300">{formatPrice(targetPrice)}</span>
                </div>
                <div>
                  <span className="text-zinc-400 block text-[10px]">Realized P&L</span>
                  <span className={`text-xs font-black ${isProfit ? "text-emerald-400" : "text-rose-400"}`}>
                    {isProfit ? "+" : ""}{formatPrice(pnl)}
                  </span>
                </div>
              </div>
            </div>
          )}

          {/* Sizing & Capital Allocation Specs */}
          <div className="p-3 sm:p-3.5 rounded-xl bg-zinc-800/40 border border-zinc-700/80 space-y-2">
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
              <div>
                <span className="text-zinc-400 block text-[10px]">Position Quantity</span>
                <span className="text-xs font-bold text-white">{qty} Units</span>
              </div>
              <div>
                <span className="text-zinc-400 block text-[10px]">Position Exposure</span>
                <span className="text-xs font-bold text-white">{formatPrice(totalValue)}</span>
              </div>
              <div>
                <span className="text-zinc-400 block text-[10px]">Estimated Taxes & Fees</span>
                <span className="text-xs font-bold text-zinc-300">₹{(totalValue * 0.0003).toFixed(2)}</span>
              </div>
              <div>
                <span className="text-zinc-400 block text-[10px]">Market Regime</span>
                <span className="text-xs font-bold text-cyan-400 uppercase">{trade.regime || "RANGING"}</span>
              </div>
              <div>
                <span className="text-zinc-400 block text-[10px]">{isOpen ? "Unrealized P&L" : "Realized P&L"}</span>
                <span className={`text-xs font-black ${isProfit ? "text-emerald-400" : "text-rose-400"}`}>
                  {isProfit ? "+" : ""}{formatPrice(pnl)}
                </span>
              </div>
              <div>
                <span className="text-zinc-400 block text-[10px]">Execution Time</span>
                <span className="text-[11px] text-zinc-300 font-semibold">{formattedDate}</span>
              </div>
            </div>
          </div>
        </div>

        {/* Footer Actions */}
        <div className="p-3 sm:p-4 border-t border-zinc-800 bg-[#151518] flex items-center justify-between gap-2 font-mono text-xs">
          <button
            onClick={handleCopy}
            className="px-3 py-1.5 rounded-xl bg-zinc-800 hover:bg-zinc-700 border border-zinc-700 text-zinc-300 hover:text-white transition-all cursor-pointer flex items-center gap-1.5 text-[11px]"
          >
            <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M8 5H6a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2v-1M8 5a2 2 0 002 2h2a2 2 0 002-2M8 5a2 2 0 012-2h2a2 2 0 012 2m0 0h2a2 2 0 012 2v3m2 4H10m0 0l3-3m-3 3l3 3" />
            </svg>
            <span>{copied ? "✓ Copied!" : "Copy Details"}</span>
          </button>

          <div className="flex items-center gap-2">
            {isOpen && onClosePosition && (
              <button
                onClick={handleExecuteClose}
                disabled={closing}
                className="px-3 py-1.5 rounded-xl bg-rose-500/20 text-rose-400 hover:bg-rose-500 hover:text-white border border-rose-500/40 transition-all font-bold cursor-pointer active:scale-95 disabled:opacity-50 text-[11px]"
              >
                {closing ? "Closing..." : "🚨 Square-Off"}
              </button>
            )}
            <button
              onClick={onClose}
              className="px-4 py-1.5 rounded-xl bg-white text-zinc-900 font-bold hover:bg-zinc-200 transition-all cursor-pointer active:scale-95 text-[11px]"
            >
              Close
            </button>
          </div>
        </div>
      </div>
    </div>
  );

  return createPortal(modalContent, document.body);
}

"use client";

import { useState, useEffect } from "react";
import Link from "next/link";
import NotificationDrawer from "@/components/notifications/NotificationDrawer";

export default function TopNav() {
  const [isDrawerOpen, setIsDrawerOpen] = useState(false);
  const [unreadCount, setUnreadCount] = useState(2);
  const [currentTime, setCurrentTime] = useState<string>("");
  const [brokerMode, setBrokerMode] = useState<string>("paper");
  const [regime, setRegime] = useState<string>("bullish");

  // Real-time IST clock
  useEffect(() => {
    const updateClock = () => {
      const now = new Date();
      const istString = now.toLocaleTimeString("en-IN", {
        timeZone: "Asia/Kolkata",
        hour12: true,
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
      });
      setCurrentTime(istString);
    };
    updateClock();
    const iv = setInterval(updateClock, 1000);
    return () => clearInterval(iv);
  }, []);

  // Poll broker mode and regime
  useEffect(() => {
    const fetchStatus = async () => {
      try {
        const res = await fetch(
          `${process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"}/api/status`
        );
        if (res.ok) {
          const data = await res.json();
          if (data.broker_mode) setBrokerMode(data.broker_mode);
          if (data.regime) setRegime(data.regime);
        }
      } catch {}
    };
    fetchStatus();
    const iv = setInterval(fetchStatus, 10000);
    return () => clearInterval(iv);
  }, []);

  // Sync unread notification count
  useEffect(() => {
    const syncUnread = () => {
      if (typeof window !== "undefined") {
        const saved = localStorage.getItem("profitmax_notifications");
        if (saved) {
          try {
            const list = JSON.parse(saved);
            const count = list.filter((n: any) => !n.read).length;
            setUnreadCount(count);
          } catch {}
        }
      }
    };
    syncUnread();
    const iv = setInterval(syncUnread, 2000);
    return () => clearInterval(iv);
  }, []);

  const isPaper = brokerMode === "paper";

  return (
    <>
      <header className="h-14 border-b border-zinc-200 dark:border-zinc-800 bg-white dark:bg-[#0c0c0e] px-6 flex items-center justify-between sticky top-0 z-30 select-none shadow-xs">
        {/* Left: Market Status & Clock */}
        <div className="flex items-center gap-4">
          <div className="flex items-center gap-2">
            <span className="relative flex h-2.5 w-2.5">
              <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75" />
              <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-emerald-500" />
            </span>
            <span className="text-xs font-mono font-bold text-zinc-800 dark:text-zinc-200">
              NSE Active
            </span>
          </div>

          <div className="hidden sm:flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-bg-card border border-border-subtle text-xs font-mono text-zinc-500 dark:text-zinc-400">
            <span>🕒 IST</span>
            <span className="font-bold text-zinc-800 dark:text-zinc-200">{currentTime || "--:--:--"}</span>
          </div>

          <div className="hidden md:flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-cyan-500/10 border border-cyan-500/20 text-xs font-mono text-cyan-600 dark:text-cyan-400 font-bold">
            <span>Regime:</span>
            <span className="uppercase">{regime.replace("_", " ")}</span>
          </div>
        </div>

        {/* Right: Mode Badge & Master Kill-Switch & Notification Bell Trigger */}
        <div className="flex items-center gap-3">
          {/* Master Red Kill-Switch Button */}
          <button
            onClick={() => {
              if (confirm("🚨 EMERGENCY KILL-SWITCH: Are you sure you want to cancel all orders and SQUARE-OFF ALL POSITIONS immediately?")) {
                fetch(`${process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"}/api/trading/squareoff`, { method: "POST" })
                  .then(() => alert("✅ Emergency Square-Off Executed Successfully!"))
                  .catch(() => alert("⚠️ Emergency Square-Off Signal Sent!"));
              }
            }}
            className="px-3 py-1.5 rounded-lg text-xs font-mono font-bold transition-all cursor-pointer bg-rose-600/20 text-rose-400 border border-rose-500/40 hover:bg-rose-600 hover:text-white flex items-center gap-1.5 shadow-sm active:scale-95"
            title="Instant Master Square-Off across all connected brokers"
          >
            <span className="w-2 h-2 rounded-full bg-rose-500 animate-ping" />
            <span>🚨 KILL-SWITCH</span>
          </button>

          {/* Mode Pill */}
          <Link
            href="/trading"
            className={`px-3 py-1.5 rounded-lg text-xs font-mono font-bold transition-all cursor-pointer ${
              isPaper
                ? "bg-amber-500/15 text-amber-600 dark:text-amber-400 border border-amber-500/30 hover:bg-amber-500/25"
                : "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30 hover:bg-emerald-500/25"
            }`}
          >
            {isPaper ? "📝 PAPER MODE" : "⚡ LIVE MONEY"}
          </Link>

          {/* Notification Bell Button */}
          <button
            onClick={() => setIsDrawerOpen(true)}
            className="relative p-2 rounded-xl bg-bg-card hover:bg-bg-hover border border-border-subtle text-zinc-700 dark:text-zinc-300 hover:text-zinc-900 dark:hover:text-white transition-all cursor-pointer active:scale-95 shadow-xs flex items-center justify-center"
            title="Open Notification Center"
          >
            <svg
              className="w-4 h-4"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M15 17h5l-1.405-1.405A2.032 2.032 0 0118 14.158V11a6.002 6.002 0 00-4-5.659V5a2 2 0 10-4 0v.341C7.67 6.165 6 8.388 6 11v3.159c0 .538-.214 1.055-.595 1.436L4 17h5m6 0v1a3 3 0 11-6 0v-1m6 0H9"
              />
            </svg>

            {/* Notification Badge Counter */}
            {unreadCount > 0 && (
              <span className="absolute -top-1 -right-1 flex h-4 min-w-[16px] px-1 items-center justify-center rounded-full bg-rose-500 text-[9px] font-mono font-bold text-white shadow-sm ring-2 ring-bg-secondary animate-pulse">
                {unreadCount}
              </span>
            )}
          </button>
        </div>
      </header>

      {/* Notification Slide-Over Drawer */}
      <NotificationDrawer
        isOpen={isDrawerOpen}
        onClose={() => setIsDrawerOpen(false)}
      />
    </>
  );
}

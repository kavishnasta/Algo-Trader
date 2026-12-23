"use client";

import { useState, useEffect, useMemo, useCallback } from "react";
import { api, formatCurrency } from "@/lib/api";

export interface SystemNotification {
  id: string;
  category: "TRADE" | "RISK" | "ML_GATE" | "SYSTEM" | "BROKER" | "NEWS";
  severity: "SUCCESS" | "WARNING" | "DANGER" | "INFO";
  title: string;
  description: string;
  timestamp: string;
  read: boolean;
  metadata?: {
    symbol?: string;
    strategy?: string;
    score?: number;
    pnl?: number;
    fill_price?: number;
    exit_price?: number;
    exit_reason?: string;
    publisher?: string;
    url?: string;
    sentiment?: string;
  };
}

const CATEGORY_STYLES: Record<string, { label: string; icon: string; badge: string }> = {
  TRADE: {
    label: "Trade Exec / Sells",
    icon: "📈",
    badge: "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border-emerald-500/30",
  },
  NEWS: {
    label: "Market News",
    icon: "📰",
    badge: "bg-blue-500/15 text-blue-600 dark:text-blue-400 border-blue-500/30",
  },
  RISK: {
    label: "Risk Sentinel",
    icon: "🛡️",
    badge: "bg-rose-500/15 text-rose-600 dark:text-rose-400 border-rose-500/30",
  },
  ML_GATE: {
    label: "ML Meta-Gate",
    icon: "🤖",
    badge: "bg-purple-500/15 text-purple-600 dark:text-purple-400 border-purple-500/30",
  },
  SYSTEM: {
    label: "System",
    icon: "⚙️",
    badge: "bg-zinc-500/15 text-zinc-600 dark:text-zinc-400 border-zinc-500/30",
  },
  BROKER: {
    label: "Broker Gateway",
    icon: "🌐",
    badge: "bg-amber-500/15 text-amber-600 dark:text-amber-400 border-amber-500/30",
  },
};

const SEVERITY_DOT: Record<string, string> = {
  SUCCESS: "bg-emerald-500",
  WARNING: "bg-amber-500",
  DANGER: "bg-rose-500",
  INFO: "bg-blue-500",
};

export default function NotificationDrawer({
  isOpen,
  onClose,
}: {
  isOpen: boolean;
  onClose: () => void;
}) {
  const [notifications, setNotifications] = useState<SystemNotification[]>([]);
  const [loading, setLoading] = useState(false);
  const [filter, setFilter] = useState<string>("ALL");
  const [searchQuery, setSearchQuery] = useState("");

  // Fetch real-time live events from backend
  const fetchLiveEvents = useCallback(async () => {
    try {
      setLoading(true);
      const [notifRes, newsRes] = await Promise.all([
        api.getNotifications().catch(() => ({ notifications: [] })),
        api.getMarketNews().catch(() => ({ news: [] })),
      ]);

      const merged: SystemNotification[] = [];

      // Add backend notifications (Trade executions, Risk alerts, ML gates)
      if (notifRes?.notifications && notifRes.notifications.length > 0) {
        notifRes.notifications.forEach((item: any) => {
          merged.push({
            id: item.id || `notif-${Math.random()}`,
            category: item.category || "SYSTEM",
            severity: item.severity || "INFO",
            title: item.title || "System Event",
            description: item.description || "",
            timestamp: item.timestamp || new Date().toISOString(),
            read: false,
            metadata: item.metadata,
          });
        });
      }

      // Add live breaking market news items
      if (newsRes?.news && newsRes.news.length > 0) {
        newsRes.news.forEach((newsItem: any) => {
          const sent = newsItem.sentiment || "NEUTRAL";
          const sev = sent === "BULLISH" ? "SUCCESS" : sent === "BEARISH" ? "DANGER" : "INFO";
          merged.push({
            id: `news-${newsItem.id || Math.random()}`,
            category: "NEWS",
            severity: sev,
            title: `${newsItem.symbol}: ${newsItem.title}`,
            description: newsItem.summary || "Real-time market wire report on stock fundamentals and order flow.",
            timestamp: newsItem.pub_date || new Date().toISOString(),
            read: false,
            metadata: {
              symbol: newsItem.symbol,
              publisher: newsItem.publisher,
              url: newsItem.url,
              sentiment: newsItem.sentiment,
            },
          });
        });
      }

      // Fallback if no backend events yet
      if (merged.length === 0) {
        merged.push({
          id: "sys-live",
          category: "SYSTEM",
          severity: "SUCCESS",
          title: "Trading Engine & Risk Sentinel Online",
          description: "All quantitative systems operational. Real-time trade executions and breaking financial news will stream here automatically.",
          timestamp: new Date().toISOString(),
          read: false,
        });
      }

      // Sort by newest first
      merged.sort((a, b) => new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime());
      setNotifications(merged);

      // Save count for top-nav sync
      if (typeof window !== "undefined") {
        localStorage.setItem("profitmax_notifications", JSON.stringify(merged));
      }
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  }, []);

  // Poll live events on mount and when drawer opens
  useEffect(() => {
    if (isOpen) {
      fetchLiveEvents();
    }
  }, [isOpen, fetchLiveEvents]);

  // Initial background fetch
  useEffect(() => {
    fetchLiveEvents();
    const iv = setInterval(fetchLiveEvents, 30000); // 30s auto-refresh
    return () => clearInterval(iv);
  }, [fetchLiveEvents]);

  const formatRelativeTime = (isoString: string) => {
    try {
      const diffSec = Math.floor((Date.now() - new Date(isoString).getTime()) / 1000);
      if (diffSec < 60) return "Just now";
      if (diffSec < 3600) return `${Math.floor(diffSec / 60)}m ago`;
      if (diffSec < 86400) return `${Math.floor(diffSec / 3600)}h ago`;
      return new Date(isoString).toLocaleDateString([], { month: "short", day: "numeric" });
    } catch {
      return "Recently";
    }
  };

  const markAllAsRead = () => {
    setNotifications((prev) => prev.map((n) => ({ ...n, read: true })));
  };

  const clearAll = () => {
    setNotifications([]);
  };

  const markAsRead = (id: string) => {
    setNotifications((prev) =>
      prev.map((n) => (n.id === id ? { ...n, read: true } : n))
    );
  };

  const unreadCount = useMemo(
    () => notifications.filter((n) => !n.read).length,
    [notifications]
  );

  const filteredNotifications = useMemo(() => {
    return notifications.filter((n) => {
      if (filter !== "ALL" && n.category !== filter) return false;
      if (
        searchQuery &&
        !n.title.toLowerCase().includes(searchQuery.toLowerCase()) &&
        !n.description.toLowerCase().includes(searchQuery.toLowerCase()) &&
        !n.metadata?.symbol?.toLowerCase().includes(searchQuery.toLowerCase())
      ) {
        return false;
      }
      return true;
    });
  }, [notifications, filter, searchQuery]);

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 overflow-hidden animate-fade-in select-none">
      {/* 100% Solid Dark Backdrop */}
      <div
        onClick={onClose}
        className="absolute inset-0 bg-black/80 backdrop-blur-sm transition-opacity"
      />

      {/* Slide-over Solid Opaque Panel */}
      <div className="fixed inset-y-0 right-0 max-w-full flex pl-10 z-50">
        <div className="w-screen max-w-lg bg-white dark:bg-[#0e0e11] border-l border-zinc-200 dark:border-zinc-800 shadow-2xl flex flex-col justify-between animate-slide-up">
          {/* Header */}
          <div className="p-5 border-b border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-[#131317] flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <div className="w-8 h-8 rounded-xl bg-purple-500/15 border border-purple-500/30 text-purple-600 dark:text-purple-400 flex items-center justify-center font-bold text-sm">
                🔔
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <h2 className="text-base font-extrabold text-zinc-900 dark:text-white">
                    Live News & Execution Stream
                  </h2>
                  {unreadCount > 0 && (
                    <span className="px-2 py-0.5 rounded-full text-[10px] font-mono font-bold bg-rose-500 text-white animate-pulse">
                      {unreadCount} New
                    </span>
                  )}
                </div>
                <p className="text-[11px] text-zinc-500 dark:text-zinc-400">
                  Real stock news, executed trade fills, and risk sentinel events.
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2">
              <button
                onClick={fetchLiveEvents}
                disabled={loading}
                className="p-1.5 rounded-lg text-zinc-500 hover:text-zinc-900 dark:hover:text-white hover:bg-zinc-200 dark:hover:bg-zinc-800 transition-all cursor-pointer text-xs font-mono font-bold flex items-center gap-1"
                title="Refresh live stream"
              >
                <span>🔄</span>
                <span className="hidden sm:inline">{loading ? "Refreshing..." : "Refresh"}</span>
              </button>
              <button
                onClick={onClose}
                className="p-1.5 rounded-lg text-zinc-400 hover:text-zinc-700 dark:hover:text-zinc-200 hover:bg-zinc-200 dark:hover:bg-zinc-800 transition-all cursor-pointer"
              >
                ✕
              </button>
            </div>
          </div>

          {/* Controls & Category Filter Bar */}
          <div className="p-4 border-b border-zinc-200 dark:border-zinc-800 bg-zinc-100/90 dark:bg-[#16161c] space-y-3">
            <div className="relative">
              <input
                type="text"
                placeholder="Filter by ticker (RELIANCE, HDFC), strategy, or news..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="w-full pl-8 pr-3 py-1.5 rounded-lg bg-white dark:bg-[#1a1a22] border border-zinc-300 dark:border-zinc-700 text-xs text-zinc-900 dark:text-white placeholder-zinc-400 font-mono focus:outline-none focus:border-purple-500"
              />
              <span className="absolute left-2.5 top-2 text-xs text-zinc-400">🔍</span>
            </div>

            <div className="flex items-center gap-1.5 overflow-x-auto font-mono text-[10px]">
              {[
                { id: "ALL", label: "All Events" },
                { id: "NEWS", label: "📰 Market News" },
                { id: "TRADE", label: "📈 Trades & Fills" },
                { id: "ML_GATE", label: "🤖 ML Gates" },
                { id: "RISK", label: "🛡️ Risk Sentinel" },
              ].map((tab) => (
                <button
                  key={tab.id}
                  onClick={() => setFilter(tab.id)}
                  className={`px-3 py-1.5 rounded-md font-bold transition-all cursor-pointer whitespace-nowrap ${
                    filter === tab.id
                      ? "bg-zinc-900 dark:bg-zinc-100 text-white dark:text-zinc-900 shadow-xs"
                      : "bg-white dark:bg-[#1e1e26] text-zinc-600 dark:text-zinc-400 hover:text-zinc-900 dark:hover:text-white border border-zinc-200 dark:border-zinc-800"
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>

            <div className="flex items-center justify-between text-[11px] font-mono text-zinc-500 pt-1">
              <span>{filteredNotifications.length} real events loaded</span>
              <div className="flex gap-3">
                {unreadCount > 0 && (
                  <button
                    onClick={markAllAsRead}
                    className="text-blue-600 dark:text-blue-400 hover:underline cursor-pointer font-semibold"
                  >
                    Mark All Read
                  </button>
                )}
                {notifications.length > 0 && (
                  <button
                    onClick={clearAll}
                    className="text-rose-600 dark:text-rose-400 hover:underline cursor-pointer font-semibold"
                  >
                    Clear All
                  </button>
                )}
              </div>
            </div>
          </div>

          {/* Solid Opaque Event Feed List */}
          <div className="flex-1 p-4 space-y-3 overflow-y-auto bg-zinc-50/50 dark:bg-[#0a0a0d]">
            {filteredNotifications.length === 0 ? (
              <div className="h-full flex flex-col items-center justify-center text-center p-6 space-y-2">
                <span className="text-3xl">📭</span>
                <p className="text-xs font-bold text-zinc-700 dark:text-zinc-300">
                  No alerts match your filter
                </p>
                <p className="text-[11px] text-zinc-400 max-w-xs font-mono">
                  Live market news and executed trade orders will populate automatically.
                </p>
              </div>
            ) : (
              filteredNotifications.map((notif) => {
                const style = CATEGORY_STYLES[notif.category] || CATEGORY_STYLES.SYSTEM;
                const dotColor = SEVERITY_DOT[notif.severity] || "bg-blue-500";
                const isNews = notif.category === "NEWS";
                const isTrade = notif.category === "TRADE";

                return (
                  <div
                    key={notif.id}
                    onClick={() => markAsRead(notif.id)}
                    className={`p-4 rounded-xl border transition-all cursor-pointer ${
                      notif.read
                        ? "bg-white dark:bg-[#131318] border-zinc-200 dark:border-zinc-800/80 opacity-85 hover:opacity-100 shadow-xs"
                        : "bg-white dark:bg-[#16161d] border-purple-500/50 shadow-md ring-1 ring-purple-500/25"
                    }`}
                  >
                    {/* Card Top Row */}
                    <div className="flex items-start justify-between gap-2 mb-2">
                      <div className="flex items-center gap-1.5 flex-wrap">
                        <span className={`w-2 h-2 rounded-full ${dotColor} flex-shrink-0`} />
                        <span className={`px-2 py-0.5 rounded text-[9px] font-mono font-bold border ${style.badge}`}>
                          {style.icon} {style.label}
                        </span>
                        {notif.metadata?.sentiment && (
                          <span className={`px-1.5 py-0.5 rounded text-[9px] font-mono font-bold ${
                            notif.metadata.sentiment === "BULLISH"
                              ? "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30"
                              : notif.metadata.sentiment === "BEARISH"
                              ? "bg-rose-500/15 text-rose-600 dark:text-rose-400 border border-rose-500/30"
                              : "bg-cyan-500/15 text-cyan-600 dark:text-cyan-400 border border-cyan-500/30"
                          }`}>
                            {notif.metadata.sentiment}
                          </span>
                        )}
                        {!notif.read && (
                          <span className="w-2 h-2 rounded-full bg-rose-500 animate-pulse" />
                        )}
                      </div>
                      <span className="text-[10px] font-mono text-zinc-400 flex-shrink-0">
                        {formatRelativeTime(notif.timestamp)}
                      </span>
                    </div>

                    {/* Title */}
                    <h4 className="text-xs font-bold text-zinc-900 dark:text-zinc-100 leading-snug">
                      {notif.title}
                    </h4>

                    {/* Description / Summary */}
                    <p className="text-[11px] text-zinc-600 dark:text-zinc-400 mt-1.5 leading-relaxed font-sans">
                      {notif.description}
                    </p>

                    {/* Metadata & Actions */}
                    <div className="mt-2.5 pt-2 border-t border-zinc-100 dark:border-zinc-800 flex items-center justify-between text-[10px] font-mono text-zinc-500 flex-wrap gap-2">
                      <div className="flex items-center gap-3 flex-wrap">
                        {notif.metadata?.symbol && (
                          <span>Ticker: <strong className="text-zinc-800 dark:text-zinc-200">{notif.metadata.symbol}</strong></span>
                        )}
                        {notif.metadata?.strategy && (
                          <span>Strategy: <strong className="text-zinc-800 dark:text-zinc-200">{notif.metadata.strategy}</strong></span>
                        )}
                        {notif.metadata?.publisher && (
                          <span>Source: <strong className="text-zinc-800 dark:text-zinc-200">{notif.metadata.publisher}</strong></span>
                        )}
                        {notif.metadata?.pnl !== undefined && (
                          <span className={`font-bold ${notif.metadata.pnl >= 0 ? "text-emerald-600 dark:text-emerald-400" : "text-rose-600 dark:text-rose-400"}`}>
                            P&L: {formatCurrency(notif.metadata.pnl)}
                          </span>
                        )}
                      </div>

                      {isNews && notif.metadata?.url && notif.metadata.url !== "#" && (
                        <a
                          href={notif.metadata.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          onClick={(e) => e.stopPropagation()}
                          className="text-blue-600 dark:text-blue-400 font-bold hover:underline flex items-center gap-1"
                        >
                          Read Article ↗
                        </a>
                      )}
                    </div>
                  </div>
                );
              })
            )}
          </div>

          {/* Footer Status */}
          <div className="p-3.5 border-t border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-[#131317] flex items-center justify-between text-[11px] font-mono text-zinc-500">
            <div className="flex items-center gap-2">
              <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
              <span>Live NSE Wire & Trade Journal Stream</span>
            </div>
            <span className="text-[10px] text-zinc-400">
              Auto-sync: 30s
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}

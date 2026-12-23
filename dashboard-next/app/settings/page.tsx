"use client";

import { useEffect, useState } from "react";
import { api, formatCurrency, type Settings } from "@/lib/api";
import BudgetPlannerCard from "@/components/budget/BudgetPlannerCard";

interface SettingDiff {
  label: string;
  category: string;
  oldValue: string;
  newValue: string;
  isHighRisk?: boolean;
}

export default function SettingsPage() {
  const [activeTab, setActiveTab] = useState<"BROKER" | "RISK" | "ENGINES" | "TIMING" | "ALERTS" | "MAINTENANCE">("BROKER");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<{ type: "success" | "error"; text: string } | null>(null);

  // Broker credentials local state
  const [brokerMode, setBrokerMode] = useState<string>("aliceblue");
  const [aliceUserId, setAliceUserId] = useState("");
  const [aliceApiKey, setAliceApiKey] = useState("");
  const [aliceTotp, setAliceTotp] = useState("");
  const [openalgoUrl, setOpenalgoUrl] = useState("http://localhost:5000");
  const [openalgoKey, setOpenalgoKey] = useState("");
  const [kiteApiKey, setKiteApiKey] = useState("");
  const [kiteSecret, setKiteSecret] = useState("");

  // Risk parameters
  const [capital, setCapital] = useState(1400000);
  const [riskPerTrade, setRiskPerTrade] = useState(0.01);
  const [maxPositions, setMaxPositions] = useState(5);
  const [dailyLossLimit, setDailyLossLimit] = useState(0.02);
  const [maxSectorCap, setMaxSectorCap] = useState(0.30);
  const [minRR, setMinRR] = useState(1.5);
  const [mlGate, setMlGate] = useState(0.60);

  // Quant engines toggles
  const [atrSizing, setAtrSizing] = useState(true);
  const [trailingStop, setTrailingStop] = useState(true);
  const [alphaFilter, setAlphaFilter] = useState(true);
  const [sectorShield, setSectorShield] = useState(true);
  const [regimeFilter, setRegimeFilter] = useState(true);

  // Timing & Orders
  const [autoSquareOff, setAutoSquareOff] = useState(true);
  const [slippageBps, setSlippageBps] = useState(5);
  const [orderType, setOrderType] = useState<"MARKET" | "LIMIT">("MARKET");

  // Notifications
  const [tgBotToken, setTgBotToken] = useState("");
  const [tgChatId, setTgChatId] = useState("");

  // Action status
  const [testingBroker, setTestingBroker] = useState(false);
  const [testingTg, setTestingTg] = useState(false);
  const [maintenanceLoading, setMaintenanceLoading] = useState(false);

  // Track dirty state and initial snapshot for diffing
  const [isDirty, setIsDirty] = useState(false);
  const [initialState, setInitialState] = useState<Record<string, any>>({});

  // Confirmation Modal state
  const [showConfirmModal, setShowConfirmModal] = useState(false);
  const [pendingDiffs, setPendingDiffs] = useState<SettingDiff[]>([]);

  useEffect(() => {
    api
      .getSettings()
      .then((res) => {
        if (res?.settings) {
          const s = res.settings;
          const loadedBroker = String(s.BROKER_MODE || "aliceblue");
          const loadedCapital = Number(s.CAPITAL || 1400000);
          const loadedRisk = Number(s.RISK_PER_TRADE_PCT ?? s.RISK_PER_TRADE ?? 0.01);
          const loadedMaxPos = Number(s.MAX_OPEN_POSITIONS ?? s.MAX_POSITIONS ?? 5);
          const loadedDailyLoss = Number(s.DAILY_LOSS_LIMIT_PCT ?? s.DAILY_LOSS_LIMIT ?? 0.02);
          const loadedSectorCap = Number(s.MAX_SECTOR_EXPOSURE ?? 0.30);
          const loadedMinRR = Number(s.MIN_RR ?? 1.5);
          const loadedMlGate = Number(s.ML_GATE_THRESHOLD ?? 0.60);
          const loadedOpenalgoUrl = String(s.OPENALGO_BASE_URL || "http://localhost:5000");
          const loadedOpenalgoKey = String(s.OPENALGO_API_KEY || "");
          const loadedTgToken = String(s.TELEGRAM_BOT_TOKEN || "");
          const loadedTgChat = String(s.TELEGRAM_CHAT_ID || "");
          const loadedSlippage = Number(s.SLIPPAGE_BPS || 5);
          const loadedAliceUser = String(s.ALICE_USER_ID || "");
          const loadedAliceKey = String(s.ALICE_API_KEY || "");
          const loadedAliceTotp = String(s.ALICE_TOTP_SECRET || "");

          setBrokerMode(loadedBroker);
          setCapital(loadedCapital);
          setRiskPerTrade(loadedRisk);
          setMaxPositions(loadedMaxPos);
          setDailyLossLimit(loadedDailyLoss);
          setMaxSectorCap(loadedSectorCap);
          setMinRR(loadedMinRR);
          setMlGate(loadedMlGate);
          setOpenalgoUrl(loadedOpenalgoUrl);
          setOpenalgoKey(loadedOpenalgoKey);
          setTgBotToken(loadedTgToken);
          setTgChatId(loadedTgChat);
          setSlippageBps(loadedSlippage);
          setAliceUserId(loadedAliceUser);
          setAliceApiKey(loadedAliceKey);
          setAliceTotp(loadedAliceTotp);

          // Store snapshot for diffing
          setInitialState({
            brokerMode: loadedBroker,
            capital: loadedCapital,
            riskPerTrade: loadedRisk,
            maxPositions: loadedMaxPos,
            dailyLossLimit: loadedDailyLoss,
            maxSectorCap: loadedSectorCap,
            minRR: loadedMinRR,
            mlGate: loadedMlGate,
            openalgoUrl: loadedOpenalgoUrl,
            openalgoKey: loadedOpenalgoKey,
            tgBotToken: loadedTgToken,
            tgChatId: loadedTgChat,
            slippageBps: loadedSlippage,
            aliceUserId: loadedAliceUser,
            aliceApiKey: loadedAliceKey,
            aliceTotp: loadedAliceTotp,
            atrSizing: true,
            trailingStop: true,
            alphaFilter: true,
            sectorShield: true,
            regimeFilter: true,
            autoSquareOff: true,
            orderType: "MARKET",
          });
        }
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  const markDirty = () => setIsDirty(true);

  // Compute diffs and request user confirmation before saving
  function handleOpenSaveConfirmation() {
    setMessage(null);
    const diffs: SettingDiff[] = [];

    const getBrokerLabel = (m: string) => {
      if (m === "aliceblue") return "Alice Blue ANT API (Direct)";
      if (m === "paper") return "Paper Simulator (Virtual Money)";
      if (m === "openalgo") return "OpenAlgo Self-Hosted Bridge";
      if (m === "kite") return "Zerodha Kite Connect";
      return m.toUpperCase();
    };

    if (brokerMode !== initialState.brokerMode) {
      diffs.push({
        label: "Active Broker Bridge",
        category: "Broker Gateway",
        oldValue: getBrokerLabel(initialState.brokerMode || "paper"),
        newValue: getBrokerLabel(brokerMode),
        isHighRisk: brokerMode !== "paper", // High risk when switching to live broker!
      });
    }

    if (capital !== initialState.capital) {
      diffs.push({
        label: "Total Allocated Capital",
        category: "Risk & Capital",
        oldValue: formatCurrency(initialState.capital || 1400000),
        newValue: formatCurrency(capital),
      });
    }

    if (riskPerTrade !== initialState.riskPerTrade) {
      diffs.push({
        label: "Risk Per Trade (%)",
        category: "Risk & Capital",
        oldValue: `${((initialState.riskPerTrade || 0.01) * 100).toFixed(1)}%`,
        newValue: `${(riskPerTrade * 100).toFixed(1)}%`,
        isHighRisk: riskPerTrade > (initialState.riskPerTrade || 0.01),
      });
    }

    if (maxPositions !== initialState.maxPositions) {
      diffs.push({
        label: "Max Concurrent Positions",
        category: "Risk & Capital",
        oldValue: `${initialState.maxPositions || 5} Active`,
        newValue: `${maxPositions} Active`,
      });
    }

    if (dailyLossLimit !== initialState.dailyLossLimit) {
      diffs.push({
        label: "Daily Loss Circuit Breaker",
        category: "Risk & Capital",
        oldValue: `-${((initialState.dailyLossLimit || 0.02) * 100).toFixed(1)}%`,
        newValue: `-${(dailyLossLimit * 100).toFixed(1)}%`,
        isHighRisk: dailyLossLimit > (initialState.dailyLossLimit || 0.02),
      });
    }

    if (maxSectorCap !== initialState.maxSectorCap) {
      diffs.push({
        label: "Max Sector Exposure",
        category: "Risk & Capital",
        oldValue: `${((initialState.maxSectorCap || 0.30) * 100).toFixed(0)}%`,
        newValue: `${(maxSectorCap * 100).toFixed(0)}%`,
      });
    }

    if (minRR !== initialState.minRR) {
      diffs.push({
        label: "Min Risk:Reward Ratio",
        category: "Risk & Capital",
        oldValue: `1:${(initialState.minRR || 1.5).toFixed(1)}`,
        newValue: `1:${minRR.toFixed(1)}`,
      });
    }

    if (mlGate !== initialState.mlGate) {
      diffs.push({
        label: "ML Gate Threshold",
        category: "Risk & Capital",
        oldValue: `${((initialState.mlGate || 0.60) * 100).toFixed(0)}%`,
        newValue: `${(mlGate * 100).toFixed(0)}%`,
      });
    }

    if (atrSizing !== initialState.atrSizing) {
      diffs.push({
        label: "ATR Volatility Position Sizer",
        category: "Quant Engines",
        oldValue: initialState.atrSizing ? "ARMED" : "OFF",
        newValue: atrSizing ? "ARMED" : "OFF",
        isHighRisk: !atrSizing,
      });
    }

    if (trailingStop !== initialState.trailingStop) {
      diffs.push({
        label: "Chandelier 2.5x ATR Trailing Stop",
        category: "Quant Engines",
        oldValue: initialState.trailingStop ? "ARMED" : "OFF",
        newValue: trailingStop ? "ARMED" : "OFF",
        isHighRisk: !trailingStop,
      });
    }

    if (alphaFilter !== initialState.alphaFilter) {
      diffs.push({
        label: "Cross-Sectional Alpha Ranker",
        category: "Quant Engines",
        oldValue: initialState.alphaFilter ? "ARMED" : "OFF",
        newValue: alphaFilter ? "ARMED" : "OFF",
      });
    }

    if (sectorShield !== initialState.sectorShield) {
      diffs.push({
        label: "Sector Concentration Shield",
        category: "Quant Engines",
        oldValue: initialState.sectorShield ? "ARMED" : "OFF",
        newValue: sectorShield ? "ARMED" : "OFF",
        isHighRisk: !sectorShield,
      });
    }

    if (regimeFilter !== initialState.regimeFilter) {
      diffs.push({
        label: "EMA 200 Macro Regime Filter",
        category: "Quant Engines",
        oldValue: initialState.regimeFilter ? "ARMED" : "OFF",
        newValue: regimeFilter ? "ARMED" : "OFF",
        isHighRisk: !regimeFilter,
      });
    }

    if (autoSquareOff !== initialState.autoSquareOff) {
      diffs.push({
        label: "Auto 3:15 PM MIS Square-Off",
        category: "Timing & Routing",
        oldValue: initialState.autoSquareOff ? "ON" : "OFF",
        newValue: autoSquareOff ? "ON" : "OFF",
        isHighRisk: !autoSquareOff,
      });
    }

    if (orderType !== initialState.orderType) {
      diffs.push({
        label: "Order Execution Type",
        category: "Timing & Routing",
        oldValue: initialState.orderType || "MARKET",
        newValue: orderType,
      });
    }

    if (slippageBps !== initialState.slippageBps) {
      diffs.push({
        label: "Slippage Tolerance",
        category: "Timing & Routing",
        oldValue: `${initialState.slippageBps || 5} bps`,
        newValue: `${slippageBps} bps`,
      });
    }

    if (aliceUserId !== initialState.aliceUserId) {
      diffs.push({
        label: "Alice Blue Client Code",
        category: "Broker Gateway Credentials",
        oldValue: initialState.aliceUserId ? "••••" + initialState.aliceUserId.slice(-3) : "(empty)",
        newValue: aliceUserId ? "••••" + aliceUserId.slice(-3) : "(empty)",
      });
    }

    if (aliceApiKey !== initialState.aliceApiKey) {
      diffs.push({
        label: "Alice Blue API Secret Key",
        category: "Broker Gateway Credentials",
        oldValue: initialState.aliceApiKey ? "••••••••" : "(empty)",
        newValue: aliceApiKey ? "•••••••• (Updated)" : "(empty)",
      });
    }

    if (aliceTotp !== initialState.aliceTotp) {
      diffs.push({
        label: "Alice Blue 2FA TOTP Secret",
        category: "Broker Gateway Credentials",
        oldValue: initialState.aliceTotp ? "••••••••" : "(empty)",
        newValue: aliceTotp ? "•••••••• (Updated)" : "(empty)",
      });
    }

    if (openalgoUrl !== initialState.openalgoUrl) {
      diffs.push({
        label: "OpenAlgo Server Host",
        category: "Broker Gateway Credentials",
        oldValue: initialState.openalgoUrl || "http://localhost:5000",
        newValue: openalgoUrl,
      });
    }

    if (tgBotToken !== initialState.tgBotToken || tgChatId !== initialState.tgChatId) {
      diffs.push({
        label: "Telegram Notifications Config",
        category: "Alerts & Webhooks",
        oldValue: "Previous Bot Config",
        newValue: "Updated Token & Chat ID",
      });
    }

    if (diffs.length === 0) {
      setMessage({ type: "success", text: "All settings are already up to date. No changes detected." });
      return;
    }

    setPendingDiffs(diffs);
    setShowConfirmModal(true);
  }

  async function handleConfirmAndSave() {
    setShowConfirmModal(false);
    setSaving(true);
    setMessage(null);

    try {
      const updates: Record<string, unknown> = {
        BROKER_MODE: brokerMode,
        CAPITAL: capital,
        RISK_PER_TRADE: riskPerTrade,
        RISK_PER_TRADE_PCT: riskPerTrade,
        MAX_POSITIONS: maxPositions,
        MAX_OPEN_POSITIONS: maxPositions,
        DAILY_LOSS_LIMIT: dailyLossLimit,
        DAILY_LOSS_LIMIT_PCT: dailyLossLimit,
        MAX_SECTOR_EXPOSURE: maxSectorCap,
        MIN_RR: minRR,
        ML_GATE_THRESHOLD: mlGate,
        OPENALGO_BASE_URL: openalgoUrl,
        OPENALGO_API_KEY: openalgoKey,
        TELEGRAM_BOT_TOKEN: tgBotToken,
        TELEGRAM_CHAT_ID: tgChatId,
        SLIPPAGE_BPS: slippageBps,
        ALICE_USER_ID: aliceUserId,
        ALICE_API_KEY: aliceApiKey,
        ALICE_TOTP_SECRET: aliceTotp,
      };

      const res = await api.updateSettings(updates);
      if (res?.success) {
        setMessage({
          type: "success",
          text: `Successfully applied ${pendingDiffs.length} updated parameter${pendingDiffs.length > 1 ? "s" : ""} to the active quant engine!`,
        });
        setIsDirty(false);
        // Update snapshot to match new state
        setInitialState({
          brokerMode,
          capital,
          riskPerTrade,
          maxPositions,
          dailyLossLimit,
          maxSectorCap,
          minRR,
          mlGate,
          openalgoUrl,
          openalgoKey,
          tgBotToken,
          tgChatId,
          slippageBps,
          aliceUserId,
          aliceApiKey,
          aliceTotp,
          atrSizing,
          trailingStop,
          alphaFilter,
          sectorShield,
          regimeFilter,
          autoSquareOff,
          orderType,
        });
      } else {
        setMessage({ type: "error", text: `Save failed: ${res?.errors?.join(", ") || "Unknown server error"}` });
      }
    } catch (e: any) {
      setMessage({ type: "error", text: `Error saving settings: ${e.message}` });
    } finally {
      setSaving(false);
    }
  }

  async function handleTestBroker() {
    setTestingBroker(true);
    setMessage(null);
    try {
      const res = await api.testBroker(brokerMode);
      if (res?.success) {
        setMessage({
          type: "success",
          text: `[${res.result.broker}] Status: ${res.result.status} — ${res.result.message}`,
        });
      } else {
        setMessage({ type: "error", text: "Broker health probe returned offline." });
      }
    } catch (e: any) {
      setMessage({ type: "error", text: `Broker connection probe failed: ${e.message}` });
    } finally {
      setTestingBroker(false);
    }
  }

  async function handleTestTelegram() {
    setTestingTg(true);
    setMessage(null);
    try {
      const res = await api.testTelegram(tgBotToken, tgChatId);
      if (res?.success) {
        setMessage({ type: "success", text: res.message || "Telegram test message sent!" });
      } else {
        setMessage({ type: "error", text: res.error || "Failed to send Telegram test message." });
      }
    } catch (e: any) {
      setMessage({ type: "error", text: `Telegram test failed: ${e.message}` });
    } finally {
      setTestingTg(false);
    }
  }

  async function handleClearCache() {
    setMaintenanceLoading(true);
    try {
      const res = await api.clearCache();
      setMessage({ type: "success", text: res.message });
    } catch (e: any) {
      setMessage({ type: "error", text: `Cache purge failed: ${e.message}` });
    } finally {
      setMaintenanceLoading(false);
    }
  }

  async function handleBackupDB() {
    setMaintenanceLoading(true);
    try {
      const res = await api.backupDB();
      setMessage({ type: "success", text: res.message });
    } catch (e: any) {
      setMessage({ type: "error", text: `Database backup failed: ${e.message}` });
    } finally {
      setMaintenanceLoading(false);
    }
  }

  if (loading) {
    return (
      <div className="space-y-6 pb-12">
        <div className="h-10 w-64 shimmer rounded-xl" />
        <div className="h-96 shimmer rounded-2xl" />
      </div>
    );
  }

  const hasHighRiskDiff = pendingDiffs.some((d) => d.isHighRisk);

  return (
    <div className="space-y-6 animate-fade-in pb-12">
      {/* ── RECONFIRMATION POPUP MODAL ── */}
      {showConfirmModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md animate-fade-in">
          <div className="glass-card max-w-2xl w-full p-6 border-blue-500/40 shadow-2xl shadow-blue-500/10 space-y-5 rounded-2xl bg-bg-card text-slate-900 dark:text-white">
            {/* Modal Header */}
            <div className="flex items-start justify-between border-b border-border-subtle pb-4">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-xl bg-blue-500/15 border border-blue-500/30 text-blue-500 flex items-center justify-center text-xl">
                  ⚙️
                </div>
                <div>
                  <h2 className="text-lg font-extrabold tracking-tight text-slate-900 dark:text-white">
                    Reconfirm Settings Modification
                  </h2>
                  <p className="text-xs text-slate-500 dark:text-gray-400 mt-0.5">
                    Review the {pendingDiffs.length} parameter change{pendingDiffs.length > 1 ? "s" : ""} below before applying to the active engine.
                  </p>
                </div>
              </div>
              <button
                onClick={() => setShowConfirmModal(false)}
                className="text-slate-400 hover:text-slate-200 transition-colors text-lg p-1 cursor-pointer"
              >
                ✕
              </button>
            </div>

            {/* High-Risk Warning Alert */}
            {hasHighRiskDiff && (
              <div className="p-3.5 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-600 dark:text-rose-400 flex items-center gap-3 text-xs">
                <span className="text-base">⚠️</span>
                <div>
                  <span className="font-bold block">Important Execution Risk Alert</span>
                  <span>Changes include switching to a Live Gateway or modifying critical risk circuit breakers. Ensure your capital & broker credentials are verified.</span>
                </div>
              </div>
            )}

            {/* Parameter Diff List */}
            <div className="max-h-72 overflow-y-auto space-y-2 pr-1 custom-scrollbar">
              <div className="grid grid-cols-12 text-[11px] font-mono uppercase tracking-wider text-slate-400 dark:text-gray-500 px-3 pb-1 border-b border-border-subtle/50">
                <span className="col-span-5">PARAMETER</span>
                <span className="col-span-3">PREVIOUS STATE</span>
                <span className="col-span-4 text-right">PROPOSED STATE</span>
              </div>

              {pendingDiffs.map((diff, idx) => (
                <div
                  key={idx}
                  className={`grid grid-cols-12 items-center p-3 rounded-xl text-xs font-mono border transition-all ${
                    diff.isHighRisk
                      ? "bg-rose-500/5 border-rose-500/25"
                      : "bg-slate-100 dark:bg-bg-secondary/70 border-border-subtle"
                  }`}
                >
                  <div className="col-span-5">
                    <span className="font-bold text-slate-900 dark:text-white block">{diff.label}</span>
                    <span className="text-[10px] text-slate-500 dark:text-gray-400">{diff.category}</span>
                  </div>
                  <div className="col-span-3 text-slate-500 dark:text-gray-400 line-through text-[11px]">
                    {diff.oldValue}
                  </div>
                  <div className={`col-span-4 text-right font-bold flex items-center justify-end gap-1.5 ${
                    diff.isHighRisk ? "text-rose-600 dark:text-rose-400" : "text-emerald-600 dark:text-emerald-400"
                  }`}>
                    <span>➔</span>
                    <span>{diff.newValue}</span>
                  </div>
                </div>
              ))}
            </div>

            {/* Action Buttons */}
            <div className="flex items-center justify-end gap-3 pt-3 border-t border-border-subtle">
              <button
                onClick={() => setShowConfirmModal(false)}
                className="px-5 py-2.5 rounded-xl text-xs font-semibold bg-slate-200 dark:bg-white/10 hover:bg-slate-300 dark:hover:bg-white/15 text-slate-700 dark:text-white transition-all cursor-pointer"
              >
                Cancel & Keep Editing
              </button>
              <button
                onClick={handleConfirmAndSave}
                disabled={saving}
                className="px-6 py-2.5 rounded-xl bg-emerald-500 hover:bg-emerald-400 text-black text-xs font-bold transition-all shadow-lg shadow-emerald-500/25 disabled:opacity-50 flex items-center gap-2 cursor-pointer active:scale-95"
              >
                {saving ? "⏳ Applying Changes..." : "✅ Confirm & Apply Changes"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Header Strip */}
      <div className="glass-card p-6 border-accent-blue/30 bg-gradient-to-r from-bg-card via-bg-card to-accent-blue/[0.04]">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-extrabold text-slate-900 dark:text-white tracking-tight">
              Quantitative System Settings
            </h1>
            <p className="text-xs text-slate-500 dark:text-gray-400 mt-1">
              Configure broker gateways, risk sentinels, quant engines, alerts, and system operations.
            </p>
          </div>

          <div className="flex items-center gap-3">
            {isDirty && (
              <span className="text-xs text-amber-500 font-mono animate-pulse">● Unsaved changes</span>
            )}
            <button
              onClick={handleOpenSaveConfirmation}
              disabled={saving}
              className="px-6 py-2.5 rounded-xl bg-emerald-500 hover:bg-emerald-400 text-black text-xs font-bold transition-all shadow-lg shadow-emerald-500/20 disabled:opacity-50 flex items-center gap-2 cursor-pointer active:scale-95"
            >
              {saving ? "⏳ Saving..." : "💾 Save & Apply All Settings"}
            </button>
          </div>
        </div>
      </div>

      {/* Global Status Banner */}
      {message && (
        <div
          className={`p-4 rounded-xl text-xs font-mono flex items-center gap-2 border ${
            message.type === "success"
              ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-600 dark:text-emerald-400"
              : "bg-rose-500/10 border-rose-500/30 text-rose-600 dark:text-rose-400"
          }`}
        >
          <span>{message.type === "success" ? "✅" : "⚠️"}</span> {message.text}
          <button onClick={() => setMessage(null)} className="ml-auto text-xs opacity-50 hover:opacity-100 cursor-pointer">✕</button>
        </div>
      )}

      {/* 6 Tabs Navigation Strip */}
      <div className="flex items-center gap-1 bg-slate-200 dark:bg-bg-secondary p-1 rounded-2xl border border-border-subtle overflow-x-auto">
        {[
          { id: "BROKER", label: "🔌 Broker Gateways" },
          { id: "RISK", label: "🛡️ Risk & Capital" },
          { id: "ENGINES", label: "⚡ Quant Engines" },
          { id: "TIMING", label: "⏱️ Timing & Routing" },
          { id: "ALERTS", label: "🔔 Alerts & Webhooks" },
          { id: "MAINTENANCE", label: "🛠️ System Ops" },
        ].map((tab) => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id as any)}
            className={`px-4 py-2 rounded-xl text-xs font-bold whitespace-nowrap transition-all cursor-pointer ${
              activeTab === tab.id
                ? "bg-blue-600 text-white shadow-md shadow-blue-500/25"
                : "text-slate-600 dark:text-gray-400 hover:text-slate-900 dark:hover:text-white"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* ── TAB 1: BROKER GATEWAYS ── */}
      {activeTab === "BROKER" && (
        <div className="space-y-6">
          <div className="glass-card p-6 space-y-5">
            <div className="flex items-center justify-between border-b border-border-subtle pb-4">
              <div>
                <h2 className="text-base font-bold text-slate-900 dark:text-white">Active Broker Bridge</h2>
                <p className="text-xs text-slate-500 dark:text-gray-400">
                  Select execution route. Paper mode uses simulated fills. Live modes route to real exchanges.
                </p>
              </div>
              <button
                onClick={handleTestBroker}
                disabled={testingBroker}
                className="px-4 py-2 rounded-xl bg-blue-500/10 hover:bg-blue-500/20 text-blue-600 dark:text-blue-400 border border-blue-500/25 text-xs font-mono font-bold transition-all cursor-pointer"
              >
                {testingBroker ? "⏳ Probing Bridge..." : "🔗 Test Live Connection"}
              </button>
            </div>

            {/* Active Broker Mode Indicator */}
            <div className="p-3 rounded-xl bg-emerald-500/5 border border-emerald-500/20 flex items-center gap-3">
              <span className="w-2.5 h-2.5 rounded-full bg-emerald-500 animate-pulse" />
              <span className="text-xs font-bold text-emerald-600 dark:text-emerald-400">
                Currently Active: {brokerMode === "aliceblue" ? "Alice Blue ANT API (Direct)" :
                  brokerMode === "paper" ? "Paper Trading (Simulated)" :
                  brokerMode === "openalgo" ? "OpenAlgo Bridge" :
                  brokerMode === "kite" ? "Zerodha Kite Connect" : brokerMode.toUpperCase()}
              </span>
              <span className="ml-auto text-[10px] text-slate-500 dark:text-gray-500 font-mono">
                {brokerMode === "paper" ? "NO REAL MONEY" : "⚡ LIVE ORDERS"}
              </span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              {[
                { id: "aliceblue", name: "Alice Blue ANT API (Direct)", desc: "Direct REST v2 connection · Flat ₹15 brokerage · Zero API fees", badge: "RECOMMENDED" },
                { id: "paper", name: "Paper Simulator (Virtual Money)", desc: "Simulated fills with NSE tick feeds, STT + slippage deductions", badge: "SAFE" },
                { id: "openalgo", name: "OpenAlgo Self-Hosted Bridge", desc: "Open-source gateway supporting Alice Blue + 30 Indian brokers", badge: "" },
                { id: "kite", name: "Zerodha Kite Connect (Direct)", desc: "Official Kite Connect REST API for Zerodha trading accounts", badge: "" },
              ].map((b) => (
                <div
                  key={b.id}
                  onClick={() => { setBrokerMode(b.id); markDirty(); }}
                  className={`p-4 rounded-xl border cursor-pointer transition-all ${
                    brokerMode === b.id
                      ? "border-emerald-500 bg-emerald-500/5 ring-1 ring-emerald-500/30 shadow-lg shadow-emerald-500/10"
                      : "border-border-subtle bg-slate-100 dark:bg-bg-secondary hover:border-slate-400 dark:hover:border-gray-600"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-bold text-slate-900 dark:text-white">{b.name}</span>
                      {b.badge && (
                        <span className={`px-1.5 py-0.5 rounded text-[9px] font-bold ${
                          b.badge === "RECOMMENDED" ? "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400" :
                          "bg-blue-500/15 text-blue-600 dark:text-blue-400"
                        }`}>{b.badge}</span>
                      )}
                    </div>
                    <input type="radio" checked={brokerMode === b.id} onChange={() => { setBrokerMode(b.id); markDirty(); }} className="accent-emerald-500" />
                  </div>
                  <p className="text-[11px] text-slate-500 dark:text-gray-400 mt-1">{b.desc}</p>
                </div>
              ))}
            </div>

            {/* Alice Blue Credentials Box */}
            {brokerMode === "aliceblue" && (
              <div className="p-4 rounded-xl bg-slate-100 dark:bg-bg-secondary border border-border-subtle space-y-4">
                <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 dark:text-gray-400">
                  Alice Blue ANT API v2 Credentials
                </h3>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                  <div>
                    <label className="text-xs font-mono text-slate-600 dark:text-gray-300 block mb-1">User ID / Client Code</label>
                    <input
                      type="text"
                      placeholder="e.g. AB123456"
                      value={aliceUserId}
                      onChange={(e) => { setAliceUserId(e.target.value); markDirty(); }}
                      className="w-full px-3.5 py-2 rounded-xl bg-white dark:bg-bg-primary border border-border-subtle text-xs font-mono text-slate-900 dark:text-white focus:ring-1 focus:ring-blue-500 outline-none"
                    />
                  </div>
                  <div>
                    <label className="text-xs font-mono text-slate-600 dark:text-gray-300 block mb-1">API Key / Secret</label>
                    <input
                      type="password"
                      placeholder="Enter Alice Blue API Key"
                      value={aliceApiKey}
                      onChange={(e) => { setAliceApiKey(e.target.value); markDirty(); }}
                      className="w-full px-3.5 py-2 rounded-xl bg-white dark:bg-bg-primary border border-border-subtle text-xs font-mono text-slate-900 dark:text-white focus:ring-1 focus:ring-blue-500 outline-none"
                    />
                  </div>
                  <div>
                    <label className="text-xs font-mono text-slate-600 dark:text-gray-300 block mb-1">TOTP Secret (pyotp)</label>
                    <input
                      type="password"
                      placeholder="Enter 2FA TOTP Secret"
                      value={aliceTotp}
                      onChange={(e) => { setAliceTotp(e.target.value); markDirty(); }}
                      className="w-full px-3.5 py-2 rounded-xl bg-white dark:bg-bg-primary border border-border-subtle text-xs font-mono text-slate-900 dark:text-white focus:ring-1 focus:ring-blue-500 outline-none"
                    />
                  </div>
                </div>
                <p className="text-[10px] text-slate-400 dark:text-gray-500">
                  Credentials are stored in the server config. TOTP secret is used for auto-login at 9:00 AM IST.
                </p>
              </div>
            )}

            {/* OpenAlgo Credentials Box */}
            {brokerMode === "openalgo" && (
              <div className="p-4 rounded-xl bg-slate-100 dark:bg-bg-secondary border border-border-subtle space-y-4">
                <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 dark:text-gray-400">
                  OpenAlgo Bridge Host & Key
                </h3>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div>
                    <label className="text-xs font-mono text-slate-600 dark:text-gray-300 block mb-1">OpenAlgo Server URL</label>
                    <input
                      type="text"
                      value={openalgoUrl}
                      onChange={(e) => { setOpenalgoUrl(e.target.value); markDirty(); }}
                      className="w-full px-3.5 py-2 rounded-xl bg-white dark:bg-bg-primary border border-border-subtle text-xs font-mono text-slate-900 dark:text-white focus:ring-1 focus:ring-blue-500 outline-none"
                    />
                  </div>
                  <div>
                    <label className="text-xs font-mono text-slate-600 dark:text-gray-300 block mb-1">OpenAlgo API Key</label>
                    <input
                      type="password"
                      placeholder="Enter OpenAlgo API Key"
                      value={openalgoKey}
                      onChange={(e) => { setOpenalgoKey(e.target.value); markDirty(); }}
                      className="w-full px-3.5 py-2 rounded-xl bg-white dark:bg-bg-primary border border-border-subtle text-xs font-mono text-slate-900 dark:text-white focus:ring-1 focus:ring-blue-500 outline-none"
                    />
                  </div>
                </div>
              </div>
            )}

            {/* Kite Credentials Box */}
            {brokerMode === "kite" && (
              <div className="p-4 rounded-xl bg-slate-100 dark:bg-bg-secondary border border-border-subtle space-y-4">
                <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 dark:text-gray-400">
                  Zerodha Kite Connect Credentials
                </h3>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div>
                    <label className="text-xs font-mono text-slate-600 dark:text-gray-300 block mb-1">Kite API Key</label>
                    <input
                      type="password"
                      placeholder="Enter Kite API Key"
                      value={kiteApiKey}
                      onChange={(e) => { setKiteApiKey(e.target.value); markDirty(); }}
                      className="w-full px-3.5 py-2 rounded-xl bg-white dark:bg-bg-primary border border-border-subtle text-xs font-mono text-slate-900 dark:text-white focus:ring-1 focus:ring-blue-500 outline-none"
                    />
                  </div>
                  <div>
                    <label className="text-xs font-mono text-slate-600 dark:text-gray-300 block mb-1">Kite API Secret</label>
                    <input
                      type="password"
                      placeholder="Enter Kite Secret"
                      value={kiteSecret}
                      onChange={(e) => { setKiteSecret(e.target.value); markDirty(); }}
                      className="w-full px-3.5 py-2 rounded-xl bg-white dark:bg-bg-primary border border-border-subtle text-xs font-mono text-slate-900 dark:text-white focus:ring-1 focus:ring-blue-500 outline-none"
                    />
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* ── TAB 2: RISK & CAPITAL ── */}
      {activeTab === "RISK" && (
        <div className="space-y-6">
          <BudgetPlannerCard />
          <div className="glass-card p-6 space-y-6">
            <div>
              <h2 className="text-base font-bold text-slate-900 dark:text-white">Quantitative Risk Sentinel Thresholds</h2>
              <p className="text-xs text-slate-500 dark:text-gray-400">
                Hard capital limits enforced before orders reach the broker API. Changes apply immediately on save.
              </p>
            </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6 font-mono text-xs">
            {/* Capital Slider */}
            <div className="p-4 rounded-xl bg-slate-100 dark:bg-bg-secondary border border-border-subtle space-y-2">
              <div className="flex justify-between">
                <span className="font-bold text-slate-900 dark:text-white">Total Allocated Capital</span>
                <span className="text-blue-600 dark:text-blue-400 font-bold">{formatCurrency(capital)}</span>
              </div>
              <input
                type="range"
                min={200000}
                max={10000000}
                step={100000}
                value={capital}
                onChange={(e) => { setCapital(Number(e.target.value)); markDirty(); }}
                className="w-full accent-blue-600 cursor-pointer"
              />
              <div className="flex justify-between text-[10px] text-slate-400 dark:text-gray-500">
                <span>₹2L</span>
                <span>Base margin for ATR sizing and risk budgets</span>
                <span>₹1Cr</span>
              </div>
            </div>

            {/* Risk Per Trade */}
            <div className="p-4 rounded-xl bg-slate-100 dark:bg-bg-secondary border border-border-subtle space-y-2">
              <div className="flex justify-between">
                <span className="font-bold text-slate-900 dark:text-white">Risk Per Trade (%)</span>
                <span className="text-emerald-600 dark:text-emerald-400 font-bold">
                  {(riskPerTrade * 100).toFixed(1)}% ({formatCurrency(capital * riskPerTrade)} per trade)
                </span>
              </div>
              <input
                type="range"
                min={0.005}
                max={0.03}
                step={0.001}
                value={riskPerTrade}
                onChange={(e) => { setRiskPerTrade(Number(e.target.value)); markDirty(); }}
                className="w-full accent-emerald-500 cursor-pointer"
              />
              <div className="flex justify-between text-[10px] text-slate-400 dark:text-gray-500">
                <span>0.5% (Conservative)</span>
                <span>ATR Equal Dollar Risk per position</span>
                <span>3.0% (Aggressive)</span>
              </div>
            </div>

            {/* Daily Loss Circuit Breaker */}
            <div className="p-4 rounded-xl bg-slate-100 dark:bg-bg-secondary border border-border-subtle space-y-2">
              <div className="flex justify-between">
                <span className="font-bold text-slate-900 dark:text-white">Daily Loss Circuit Breaker</span>
                <span className="text-rose-600 dark:text-rose-400 font-bold">
                  -{(dailyLossLimit * 100).toFixed(1)}% ({formatCurrency(capital * dailyLossLimit)})
                </span>
              </div>
              <input
                type="range"
                min={0.01}
                max={0.05}
                step={0.005}
                value={dailyLossLimit}
                onChange={(e) => { setDailyLossLimit(Number(e.target.value)); markDirty(); }}
                className="w-full accent-rose-500 cursor-pointer"
              />
              <span className="text-[10px] text-slate-400 dark:text-gray-500 block">
                Halts ALL algorithmic entries for the day if breached. Resets at 5:00 AM IST.
              </span>
            </div>

            {/* Max Concurrent Positions */}
            <div className="p-4 rounded-xl bg-slate-100 dark:bg-bg-secondary border border-border-subtle space-y-2">
              <div className="flex justify-between">
                <span className="font-bold text-slate-900 dark:text-white">Max Open Positions</span>
                <span className="text-purple-600 dark:text-purple-400 font-bold">{maxPositions} Active</span>
              </div>
              <input
                type="range"
                min={1}
                max={15}
                step={1}
                value={maxPositions}
                onChange={(e) => { setMaxPositions(Number(e.target.value)); markDirty(); }}
                className="w-full accent-purple-500 cursor-pointer"
              />
              <span className="text-[10px] text-slate-400 dark:text-gray-500 block">
                Global limit across all strategies. Per-strategy limits configured in Strategy Lab.
              </span>
            </div>

            {/* Max Sector Exposure */}
            <div className="p-4 rounded-xl bg-slate-100 dark:bg-bg-secondary border border-border-subtle space-y-2">
              <div className="flex justify-between">
                <span className="font-bold text-slate-900 dark:text-white">Max Sector Exposure</span>
                <span className="text-amber-600 dark:text-amber-400 font-bold">{(maxSectorCap * 100).toFixed(0)}% ({formatCurrency(capital * maxSectorCap)})</span>
              </div>
              <input
                type="range"
                min={0.15}
                max={0.50}
                step={0.05}
                value={maxSectorCap}
                onChange={(e) => { setMaxSectorCap(Number(e.target.value)); markDirty(); }}
                className="w-full accent-amber-500 cursor-pointer"
              />
              <span className="text-[10px] text-slate-400 dark:text-gray-500 block">
                No single sector (IT, Banking, Energy, etc.) can exceed this % of portfolio value.
              </span>
            </div>

            {/* Min Risk:Reward */}
            <div className="p-4 rounded-xl bg-slate-100 dark:bg-bg-secondary border border-border-subtle space-y-2">
              <div className="flex justify-between">
                <span className="font-bold text-slate-900 dark:text-white">Min Risk:Reward Ratio</span>
                <span className="text-cyan-600 dark:text-cyan-400 font-bold">1:{minRR.toFixed(1)}</span>
              </div>
              <input
                type="range"
                min={1.0}
                max={3.0}
                step={0.1}
                value={minRR}
                onChange={(e) => { setMinRR(Number(e.target.value)); markDirty(); }}
                className="w-full accent-cyan-500 cursor-pointer"
              />
              <span className="text-[10px] text-slate-400 dark:text-gray-500 block">
                Signals with R:R below this threshold are rejected. Higher = fewer but better trades.
              </span>
            </div>

            {/* ML Gate Threshold */}
            <div className="p-4 rounded-xl bg-slate-100 dark:bg-bg-secondary border border-border-subtle space-y-2 md:col-span-2">
              <div className="flex justify-between">
                <span className="font-bold text-slate-900 dark:text-white">ML Confidence Gate</span>
                <span className="text-indigo-600 dark:text-indigo-400 font-bold">{(mlGate * 100).toFixed(0)}%</span>
              </div>
              <input
                type="range"
                min={0.45}
                max={0.80}
                step={0.01}
                value={mlGate}
                onChange={(e) => { setMlGate(Number(e.target.value)); markDirty(); }}
                className="w-full accent-indigo-500 cursor-pointer"
              />
              <span className="text-[10px] text-slate-400 dark:text-gray-500 block">
                LightGBM model score minimum to pass a signal through. Lower = more trades; Higher = higher precision.
              </span>
            </div>
          </div>
        </div>
      </div>
      )}

      {/* ── TAB 3: QUANT ENGINES ── */}
      {activeTab === "ENGINES" && (
        <div className="glass-card p-6 space-y-5">
          <div>
            <h2 className="text-base font-bold text-slate-900 dark:text-white">Institutional Quant Engines</h2>
            <p className="text-xs text-slate-500 dark:text-gray-400">
              Toggle specific mathematical and volatility sub-systems. Changes take effect on next scan cycle.
            </p>
          </div>

          <div className="space-y-3">
            {[
              { id: "atr", title: "ATR Volatility-Parity Position Sizer", desc: "Sizes quantities dynamically as (Capital × 1%) / (2 × ATR-14) so every stock carries equal dollar risk.", state: atrSizing, set: setAtrSizing },
              { id: "trailing", title: "Chandelier 2.5x ATR Trailing Stop Runner", desc: "Locks in 50% partial profit at target and trails a 2.5x ATR dynamic runner stop for multi-day moves.", state: trailingStop, set: setTrailingStop },
              { id: "alpha", title: "Cross-Sectional Alpha Ranker Filter", desc: "Restricts daily long entries strictly to top-decile momentum and volume score leaders in Nifty 50.", state: alphaFilter, set: setAlphaFilter },
              { id: "sector", title: "Sector Concentration Shield", desc: "Enforces max 2 concurrent positions per NSE sector and caps sector capital at configurable %.", state: sectorShield, set: setSectorShield },
              { id: "regime", title: "HMM + EMA 200 Market Regime Filter", desc: "Uses Hidden Markov Model on Nifty returns + volatility to detect 4 market states. Disables trend strategies in bearish/ranging regimes.", state: regimeFilter, set: setRegimeFilter },
            ].map((eng) => (
              <div
                key={eng.id}
                className={`p-4 rounded-xl border flex items-center justify-between transition-all ${
                  eng.state
                    ? "bg-emerald-500/[0.03] border-emerald-500/20 dark:bg-emerald-500/[0.03]"
                    : "bg-slate-100 dark:bg-bg-secondary border-border-subtle"
                }`}
              >
                <div className="flex-1">
                  <h3 className="text-xs font-bold text-slate-900 dark:text-white">{eng.title}</h3>
                  <p className="text-[11px] text-slate-500 dark:text-gray-400 mt-0.5">{eng.desc}</p>
                </div>
                <button
                  onClick={() => { eng.set(!eng.state); markDirty(); }}
                  className={`ml-4 px-4 py-2 rounded-lg text-xs font-mono font-bold transition-all cursor-pointer min-w-[70px] ${
                    eng.state
                      ? "bg-emerald-500 text-black shadow-md shadow-emerald-500/20"
                      : "bg-slate-300 dark:bg-white/10 text-slate-600 dark:text-gray-400 hover:bg-slate-400 dark:hover:bg-white/20"
                  }`}
                >
                  {eng.state ? "ARMED" : "OFF"}
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* ── TAB 4: TIMING & ROUTING ── */}
      {activeTab === "TIMING" && (
        <div className="glass-card p-6 space-y-5">
          <div>
            <h2 className="text-base font-bold text-slate-900 dark:text-white">NSE Market Hours & Order Routing</h2>
            <p className="text-xs text-slate-500 dark:text-gray-400">
              Execution schedules, intraday square-off safeguards, and execution buffers.
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 font-mono text-xs">
            <div className="p-4 rounded-xl bg-slate-100 dark:bg-bg-secondary border border-border-subtle flex items-center justify-between">
              <div>
                <span className="font-bold text-slate-900 dark:text-white block">Auto 3:15 PM MIS Square-Off</span>
                <span className="text-[11px] text-slate-500 dark:text-gray-400">Auto-close intraday positions before broker penalty</span>
              </div>
              <button
                onClick={() => { setAutoSquareOff(!autoSquareOff); markDirty(); }}
                className={`px-3 py-1.5 rounded-lg text-xs font-mono font-bold transition-all cursor-pointer ${
                  autoSquareOff ? "bg-emerald-500 text-black" : "bg-slate-300 dark:bg-white/10 text-slate-600"
                }`}
              >
                {autoSquareOff ? "ON" : "OFF"}
              </button>
            </div>

            <div className="p-4 rounded-xl bg-slate-100 dark:bg-bg-secondary border border-border-subtle flex items-center justify-between">
              <div>
                <span className="font-bold text-slate-900 dark:text-white block">Order Execution Type</span>
                <span className="text-[11px] text-slate-500 dark:text-gray-400">
                  {orderType === "MARKET" ? "Immediate fill at best available price" : "Limit order at signal entry price"}
                </span>
              </div>
              <button
                onClick={() => { setOrderType(orderType === "MARKET" ? "LIMIT" : "MARKET"); markDirty(); }}
                className={`px-3 py-1.5 rounded-lg text-xs font-mono font-bold transition-all cursor-pointer ${
                  orderType === "MARKET" ? "bg-blue-500 text-white" : "bg-amber-500 text-black"
                }`}
              >
                {orderType}
              </button>
            </div>

            <div className="p-4 rounded-xl bg-slate-100 dark:bg-bg-secondary border border-border-subtle space-y-2 sm:col-span-2">
              <div className="flex justify-between">
                <span className="font-bold text-slate-900 dark:text-white">Slippage Tolerance</span>
                <span className="text-blue-600 dark:text-blue-400 font-bold">{slippageBps} bps (₹{(slippageBps * 0.01).toFixed(2)} / ₹100)</span>
              </div>
              <input
                type="range"
                min={1}
                max={20}
                value={slippageBps}
                onChange={(e) => { setSlippageBps(Number(e.target.value)); markDirty(); }}
                className="w-full accent-blue-600 cursor-pointer"
              />
              <div className="flex justify-between text-[10px] text-slate-400 dark:text-gray-500">
                <span>1 bps (Low)</span>
                <span>Accounts for market impact on order execution</span>
                <span>20 bps (High)</span>
              </div>
            </div>

            {/* Market Schedule Reference */}
            <div className="p-4 rounded-xl bg-slate-100 dark:bg-bg-secondary border border-border-subtle space-y-2 sm:col-span-2">
              <span className="font-bold text-slate-900 dark:text-white block">NSE Market Schedule</span>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-[11px]">
                <div className="text-center p-2 rounded-lg bg-white dark:bg-bg-primary">
                  <span className="block text-slate-500 dark:text-gray-400">Pre-Market</span>
                  <span className="font-bold text-slate-900 dark:text-white">09:00 - 09:15</span>
                </div>
                <div className="text-center p-2 rounded-lg bg-emerald-500/5 border border-emerald-500/20">
                  <span className="block text-emerald-600 dark:text-emerald-400">Trading Active</span>
                  <span className="font-bold text-emerald-700 dark:text-emerald-300">09:15 - 15:30</span>
                </div>
                <div className="text-center p-2 rounded-lg bg-amber-500/5 border border-amber-500/20">
                  <span className="block text-amber-600 dark:text-amber-400">Square-Off</span>
                  <span className="font-bold text-amber-700 dark:text-amber-300">15:15</span>
                </div>
                <div className="text-center p-2 rounded-lg bg-white dark:bg-bg-primary">
                  <span className="block text-slate-500 dark:text-gray-400">Post-Market</span>
                  <span className="font-bold text-slate-900 dark:text-white">15:30 - 15:40</span>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* ── TAB 5: ALERTS & NOTIFICATIONS ── */}
      {activeTab === "ALERTS" && (
        <div className="glass-card p-6 space-y-5">
          <div className="flex items-center justify-between border-b border-border-subtle pb-4">
            <div>
              <h2 className="text-base font-bold text-slate-900 dark:text-white">Real-Time Telegram & Webhook Alerts</h2>
              <p className="text-xs text-slate-500 dark:text-gray-400">
                Receive instant phone alerts for signal generation, fill confirmations, and circuit breaker warnings.
              </p>
            </div>
            <button
              onClick={handleTestTelegram}
              disabled={testingTg || !tgBotToken || !tgChatId}
              className="px-4 py-2 rounded-xl bg-purple-500/10 hover:bg-purple-500/20 text-purple-600 dark:text-purple-400 border border-purple-500/25 text-xs font-mono font-bold transition-all cursor-pointer disabled:opacity-50"
            >
              {testingTg ? "⏳ Sending..." : "🔔 Send Test Alert"}
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="text-xs font-mono text-slate-600 dark:text-gray-300 block mb-1">Telegram Bot Token</label>
              <input
                type="password"
                placeholder="e.g. 123456789:ABCdefGhIJKlmNoPQRstuVWxyz"
                value={tgBotToken}
                onChange={(e) => { setTgBotToken(e.target.value); markDirty(); }}
                className="w-full px-3.5 py-2 rounded-xl bg-slate-100 dark:bg-bg-secondary border border-border-subtle text-xs font-mono text-slate-900 dark:text-white focus:ring-1 focus:ring-purple-500 outline-none"
              />
            </div>
            <div>
              <label className="text-xs font-mono text-slate-600 dark:text-gray-300 block mb-1">Telegram Chat ID</label>
              <input
                type="text"
                placeholder="e.g. 987654321"
                value={tgChatId}
                onChange={(e) => { setTgChatId(e.target.value); markDirty(); }}
                className="w-full px-3.5 py-2 rounded-xl bg-slate-100 dark:bg-bg-secondary border border-border-subtle text-xs font-mono text-slate-900 dark:text-white focus:ring-1 focus:ring-purple-500 outline-none"
              />
            </div>
          </div>

          {/* Alert types preview */}
          <div className="p-4 rounded-xl bg-slate-100 dark:bg-bg-secondary border border-border-subtle space-y-2">
            <span className="text-xs font-bold text-slate-900 dark:text-white">Alert Types You'll Receive:</span>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 text-[11px]">
              {["🟢 Signal Generated", "✅ Order Filled", "🔴 Stop Loss Hit", "🎯 Target Hit", "⚠️ Circuit Breaker", "📊 Daily P&L Summary"].map((a) => (
                <span key={a} className="px-2 py-1.5 rounded-lg bg-white dark:bg-bg-primary text-slate-700 dark:text-gray-300 text-center">{a}</span>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* ── TAB 6: SYSTEM OPERATIONS & MAINTENANCE ── */}
      {activeTab === "MAINTENANCE" && (
        <div className="glass-card p-6 space-y-5">
          <div>
            <h2 className="text-base font-bold text-slate-900 dark:text-white">System Operations & Maintenance</h2>
            <p className="text-xs text-slate-500 dark:text-gray-400">
              Execute low-level database backups, memory cache purges, and portfolio rebalances.
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div className="p-4 rounded-xl bg-slate-100 dark:bg-bg-secondary border border-border-subtle space-y-3 flex flex-col justify-between">
              <div>
                <h3 className="text-xs font-bold text-slate-900 dark:text-white">In-Memory Cache Purge</h3>
                <p className="text-[11px] text-slate-500 dark:text-gray-400 mt-1">
                  Purges in-memory equity curve and alpha ranker caches to force a fresh scan.
                </p>
              </div>
              <button
                onClick={handleClearCache}
                disabled={maintenanceLoading}
                className="w-full py-2 rounded-xl bg-amber-500/10 hover:bg-amber-500/20 text-amber-600 dark:text-amber-400 border border-amber-500/25 text-xs font-mono font-bold transition-all cursor-pointer"
              >
                🧹 Purge Cache
              </button>
            </div>

            <div className="p-4 rounded-xl bg-slate-100 dark:bg-bg-secondary border border-border-subtle space-y-3 flex flex-col justify-between">
              <div>
                <h3 className="text-xs font-bold text-slate-900 dark:text-white">SQLite Database Backup</h3>
                <p className="text-[11px] text-slate-500 dark:text-gray-400 mt-1">
                  Creates a timestamped snapshot copy of profitmax.db containing all trade history.
                </p>
              </div>
              <button
                onClick={handleBackupDB}
                disabled={maintenanceLoading}
                className="w-full py-2 rounded-xl bg-blue-500/10 hover:bg-blue-500/20 text-blue-600 dark:text-blue-400 border border-blue-500/25 text-xs font-mono font-bold transition-all cursor-pointer"
              >
                💾 Backup DB
              </button>
            </div>

            <div className="p-4 rounded-xl bg-slate-100 dark:bg-bg-secondary border border-border-subtle space-y-3 flex flex-col justify-between">
              <div>
                <h3 className="text-xs font-bold text-slate-900 dark:text-white">PyPortfolioOpt HRP Rebalance</h3>
                <p className="text-[11px] text-slate-500 dark:text-gray-400 mt-1">
                  Recomputes covariance clusters and updates per-strategy risk budgets.
                </p>
              </div>
              <button
                onClick={async () => {
                  setMaintenanceLoading(true);
                  try {
                    const res = await api.optimizePortfolioHRP(true, capital);
                    const count = res?.allocations ? Object.keys(res.allocations).length : 0;
                    setMessage({ type: "success", text: `HRP weights recalculated and applied for ${count} strategies with ₹${(capital/100000).toFixed(1)}L capital.` });
                  } catch (e: any) {
                    setMessage({ type: "error", text: `HRP rebalance failed: ${e.message}` });
                  } finally {
                    setMaintenanceLoading(false);
                  }
                }}
                disabled={maintenanceLoading}
                className="w-full py-2 rounded-xl bg-purple-500/10 hover:bg-purple-500/20 text-purple-600 dark:text-purple-400 border border-purple-500/25 text-xs font-mono font-bold transition-all cursor-pointer"
              >
                🧠 Run HRP Rebalance
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

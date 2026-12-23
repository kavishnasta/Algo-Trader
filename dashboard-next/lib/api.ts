/**
 * ProfitMax v5 — API Client
 * Typed fetch wrappers for all FastAPI endpoints.
 */

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

async function fetchAPI<T>(endpoint: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${endpoint}`, {
    headers: { "Content-Type": "application/json", ...options?.headers },
    ...options,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || `API error: ${res.status}`);
  }
  return res.json();
}

// ── Types ──

export interface SystemStatus {
  status: string;
  regime: string;
  circuit_breaker: {
    daily_loss: number;
    weekly_loss: number;
    can_trade: boolean;
    reason: string;
  };
  active_strategies: number;
  total_strategies: number;
  broker_mode: string;
  capital: number;
  timestamp: string;
}

export interface Trade {
  id?: number | string;
  timestamp?: string;
  symbol: string;
  action?: string;
  direction?: string;
  strategy?: string;
  strategy_name?: string;
  entry?: number;
  entry_price?: number;
  stop_loss?: number;
  target?: number;
  target_price?: number;
  fill_price?: number | null;
  exit_price?: number | null;
  qty?: number | null;
  quantity?: number | null;
  ml_score?: number | null;
  status?: string;
  pnl?: number | null;
  pnl_pct?: number | null;
  fees?: number;
  exit_reason?: string | null;
  exit_date?: string;
  entry_date?: string;
  regime: string | null;
}

export interface StrategyBacktestMetrics {
  verdict?: string;
  total_trades?: number;
  win_rate?: number;
  profit_factor?: number;
  total_pnl?: number;
  avg_sharpe?: number;
  max_consecutive_losses?: number;
}

export interface Strategy {
  name: string;
  code: string;
  category: string;
  direction: string;
  timeframe: string;
  optimal_regimes: string[];
  sl_pct: number;
  tp_pct: number;
  enabled?: boolean;
  budget?: number;
  max_positions?: number;
  verdict?: string;
  backtest?: StrategyBacktestMetrics;
}

export interface RankedStock {
  symbol: string;
  raw_symbol: string;
  score: number;
  momentum: number;
  vol_ratio: number;
  rsi: number;
  current_price: number;
  rank: number;
  is_top_decile: boolean;
  tier: "PRIME" | "TIER-1" | "NEUTRAL" | "LAGGING";
}

export interface VolatilitySizingResult {
  symbol: string;
  qty: number;
  entry_price: number;
  stop_loss: number;
  stop_distance: number;
  stop_distance_pct: number;
  dollar_risk: number;
  position_value: number;
  position_pct: number;
}

export interface BrokerOption {
  value: string;
  label: string;
  description: string;
}

export interface TradingStatus {
  broker_mode: string;
  broker_options: BrokerOption[];
  enabled_strategies: number;
  total_allocated: number;
  capital: number;
  is_trading: boolean;
  strategy_states: Record<string, { enabled: boolean; budget: number; max_positions: number }>;
}

export interface HRPOptimizationResult {
  success: boolean;
  applied: boolean;
  total_capital: number;
  allocations: Record<string, { strategy_name: string; weight: number; allocated_budget: number; method: string }>;
  weights?: Record<string, number>;
  error?: string;
}

export interface Performance {
  total_trades: number;
  win_rate: number;
  total_pnl: number;
  avg_pnl?: number;
  avg_win: number;
  avg_loss: number;
  profit_factor: number;
  max_win?: number;
  max_loss?: number;
}

export interface MLStatus {
  is_trained: boolean;
  model_features: number;
  feature_names: string[];
  base_rates: Record<string, number>;
  accuracy?: number;
  score_threshold?: number;
}

export interface Settings {
  CAPITAL: number;
  RISK_PER_TRADE: number;
  MAX_POSITIONS: number;
  MAX_SECTOR_EXPOSURE: number;
  MIN_RR: number;
  BROKER_MODE: string;
  WATCHLIST: string[];
  [key: string]: unknown;
}

// ── API Functions ──

export const api = {
  getStatus: () => fetchAPI<SystemStatus>("/api/status"),

  getPositions: () =>
    fetchAPI<{ positions: Trade[] }>("/api/positions"),

  closePosition: (tradeId: number | string) =>
    fetchAPI<{ success: boolean; trade_id?: number; message?: string; exit_price?: number }>(
      `/api/positions/${tradeId}/close`,
      { method: "POST" }
    ),

  getTrades: (status?: string, limit = 50, offset = 0) =>
    fetchAPI<{ trades: Trade[]; total: number }>(
      `/api/trades?limit=${limit}&offset=${offset}${status ? `&status=${status}` : ""}`
    ),

  getStrategies: () =>
    fetchAPI<{ strategies: Strategy[]; total: number }>("/api/strategies"),

  toggleStrategy: (code: string, enabled?: boolean) =>
    fetchAPI<{ code: string; enabled: boolean; success: boolean }>(
      `/api/strategies/${encodeURIComponent(code)}/toggle${enabled !== undefined ? `?enabled=${enabled}` : ""}`,
      { method: "PUT" }
    ),

  setStrategyBudget: (code: string, budget: number) =>
    fetchAPI<{ code: string; budget: number; success: boolean }>(
      `/api/strategies/${encodeURIComponent(code)}/budget?budget=${budget}`,
      { method: "PUT" }
    ),

  updateStrategyConfig: (code: string, data: { max_positions?: number; sl_override?: number; tp_override?: number }) =>
    fetchAPI<{ code: string; state: unknown; success: boolean }>(
      `/api/strategies/${encodeURIComponent(code)}/config`,
      { method: "PUT", body: JSON.stringify(data) }
    ),

  bulkStrategyAction: (action: "enable_keep" | "disable_all" | "enable_all") =>
    fetchAPI<{ action: string; success: boolean; enabled: number }>(
      `/api/strategies/bulk?action=${action}`,
      { method: "POST" }
    ),

  // ── Live Trading & Execution ──
  getTradingStatus: () => fetchAPI<TradingStatus>("/api/trading/status"),

  setBrokerMode: (mode: string) =>
    fetchAPI<{ broker_mode: string; success: boolean; message: string }>(
      `/api/trading/set-broker?mode=${encodeURIComponent(mode)}`,
      { method: "POST" }
    ),

  startTrading: () =>
    fetchAPI<{ status: string; enabled_strategies: number; message: string }>(
      "/api/trading/start",
      { method: "POST" }
    ),

  stopTrading: () =>
    fetchAPI<{ status: string; message: string }>("/api/trading/stop", { method: "POST" }),

  squareOffAllPositions: () =>
    fetchAPI<{ status: string; result?: unknown; error?: string }>("/api/trading/squareoff", { method: "POST" }),

  squareOff: () =>
    fetchAPI<{ status: string; result?: unknown; error?: string }>("/api/trading/squareoff", { method: "POST" }),

  // ── Open Source & Analytics ──
  optimizePortfolioHRP: (apply = false, total_capital = 1400000) =>
    fetchAPI<HRPOptimizationResult>(
      `/api/portfolio/optimize-hrp?apply=${apply}&total_capital=${total_capital}`,
      { method: "POST" }
    ),

  getSensitivityReport: () =>
    fetchAPI<Record<string, unknown>>("/api/portfolio/sensitivity"),

  planBudget: (params: {
    mode: "paper" | "live";
    capital: number;
    method: "hrp" | "equal" | "sharpe_weighted";
    risk_per_trade_pct?: number;
    apply?: boolean;
  }) =>
    fetchAPI<{
      success: boolean;
      mode: string;
      capital: number;
      method: string;
      enabled_count: number;
      total_allocated: number;
      free_margin: number;
      max_risk_per_trade: number;
      allocations: Record<string, {
        strategy_name: string;
        code: string;
        weight: number;
        weight_pct: number;
        allocated_budget: number;
        max_positions: number;
        max_risk_inr: number;
        method: string;
      }>;
      error?: string;
    }>("/api/portfolio/plan-budget", {
      method: "POST",
      body: JSON.stringify(params),
    }),

  generateTearsheets: () =>
    fetchAPI<{ success: boolean; metrics?: unknown; error?: string }>(
      "/api/analytics/generate-tearsheets",
      { method: "POST" }
    ),

  // ── Institutional Quant Models ──
  getMarketTicker: () =>
    fetchAPI<{ success: boolean; ticker: Array<{ symbol: string; price: number; chg: number }> }>(
      "/api/market/ticker"
    ),

  getQuantRankedUniverse: () =>
    fetchAPI<{ success: boolean; total_ranked: number; top_decile_count: number; universe: RankedStock[] }>(
      "/api/quant/rank-universe"
    ),

  calculateVolatilitySize: (symbol: string, entry_price: number, stop_loss?: number, atr_14?: number) =>
    fetchAPI<{ success: boolean; sizing: VolatilitySizingResult }>(
      `/api/quant/volatility-size?symbol=${encodeURIComponent(symbol)}&entry_price=${entry_price}${stop_loss ? `&stop_loss=${stop_loss}` : ""}${atr_14 ? `&atr_14=${atr_14}` : ""}`,
      { method: "POST" }
    ),

  getPortfolioEquity: () =>
    fetchAPI<{ success: boolean; starting_capital: number; final_equity: number; total_pnl: number; points_count: number; equity_curve: Array<{ date: string; equity: number }> }>(
      "/api/portfolio/equity"
    ),

  getBrokerHealth: () =>
    fetchAPI<{ success: boolean; broker_mode: string; health: { broker: string; status: string; connected: boolean; message: string } }>(
      "/api/trading/broker-health"
    ),

  getSectorBreakdown: () =>
    fetchAPI<{ success: boolean; sector_map: Record<string, string>; active_sector_positions: Record<string, number>; max_per_sector: number; max_sector_exposure_pct: number }>(
      "/api/quant/sectors"
    ),

  getMarketNews: () =>
    fetchAPI<{ success: boolean; count: number; news: Array<{ id: string; symbol: string; title: string; summary: string; pub_date: string; publisher: string; url: string; sentiment: string }>; cached: boolean }>(
      "/api/news"
    ),

  getNotifications: () =>
    fetchAPI<{ success: boolean; count: number; notifications: any[] }>(
      "/api/notifications"
    ),

  getRegime: () =>
    fetchAPI<{ regime: string; regime_dict: Record<string, unknown> }>("/api/regime"),

  getPerformance: () => fetchAPI<Performance>("/api/performance"),

  getMLStatus: () => fetchAPI<MLStatus>("/api/ml/status"),

  getSettings: () =>
    fetchAPI<{ settings: Settings }>("/api/settings"),

  updateSettings: (updates: Partial<Settings>) =>
    fetchAPI<{ success: boolean; changes?: unknown[]; errors?: string[] }>(
      "/api/settings",
      { method: "PUT", body: JSON.stringify(updates) }
    ),

  triggerScan: () =>
    fetchAPI<{ status: string }>("/api/actions/scan", { method: "POST" }),

  triggerSquareOff: () =>
    fetchAPI<{ status: string }>("/api/actions/squareoff", { method: "POST" }),

  triggerRetrain: () =>
    fetchAPI<{ success: boolean; message: string }>("/api/ml/retrain", { method: "POST" }),

  testBroker: (broker_mode?: string) =>
    fetchAPI<{ success: boolean; result: { broker: string; status: string; connected: boolean; message: string } }>(
      "/api/settings/test-broker",
      { method: "POST", body: JSON.stringify({ broker_mode }) }
    ),

  testTelegram: (bot_token: string, chat_id: string) =>
    fetchAPI<{ success: boolean; message?: string; error?: string }>(
      "/api/settings/test-telegram",
      { method: "POST", body: JSON.stringify({ bot_token, chat_id }) }
    ),

  clearCache: () =>
    fetchAPI<{ success: boolean; message: string }>("/api/actions/cache-clear", { method: "POST" }),

  backupDB: () =>
    fetchAPI<{ success: boolean; backup_path?: string; message: string }>("/api/actions/db-backup", { method: "POST" }),

  // ── Backtest ──
  runBacktest: (config: {
    period?: string;
    capital?: number;
    max_positions?: number;
    risk_per_trade?: number;
    regime_filter?: boolean;
    ml_gate?: number;
    fee_segment?: string;
    stocks_limit?: number;
    strategy_codes?: string[];
  }) =>
    fetchAPI<{ status: string; message: string }>("/api/backtest/run", {
      method: "POST",
      body: JSON.stringify(config),
    }),

  getBacktestStatus: () =>
    fetchAPI<{ running: boolean; progress: string }>("/api/backtest/status"),

  getBacktestResults: () =>
    fetchAPI<BacktestResults>("/api/backtest/results"),

  getStrategyReport: () =>
    fetchAPI<StrategyReport>("/api/backtest/strategies"),
};

// ── Strategy Report Types ──

export interface StrategyReport {
  report_type: string;
  generated_at: string;
  config: {
    capital_per_strategy: number;
    data_period: string;
    total_strategies: number;
    total_stocks: number;
    data_range: { start: string; end: string };
  };
  summary: {
    strategies_kept: number;
    strategies_killed: number;
    total_combined_pnl: number;
    best_strategy: string;
    best_strategy_pnl: number;
  };
  benchmark: {
    total_return_pct: number;
    cagr: number;
    max_drawdown: number;
    start_date: string;
    end_date: string;
    years: number;
  };
  strategies: StrategyResult[];
  error?: string;
}

export interface StrategyResult {
  code: string;
  name: string;
  category: string;
  direction: string;
  timeframe?: string;
  optimal_regimes?: string[];
  sl_pct: number;
  tp_pct: number;
  verdict: string;
  metrics: {
    total_trades: number;
    win_rate: number;
    total_pnl: number;
    avg_pnl: number;
    avg_win: number;
    avg_loss: number;
    profit_factor: number;
    expectancy: number;
    avg_sharpe: number;
    max_consecutive_losses: number;
    total_fees: number;
    avg_bars_held: number;
    best_stock: { symbol: string; pnl: number };
    worst_stock: { symbol: string; pnl: number };
    sl_exits: number;
    tp_exits: number;
    signal_exits: number;
  };
  monte_carlo: {
    prob_profitable?: number;
    final_equity_p50?: number;
    final_equity_p5?: number;
    max_dd_p95?: number;
  };
  trades: Array<{
    symbol: string;
    entry_date: string;
    exit_date: string;
    entry_price: number;
    exit_price: number;
    direction: string;
    exit_reason: string;
    pnl: number;
    pnl_pct: number;
    fees: number;
    bars_held: number;
  }>;
  equity_curve: Array<{ date: string; equity: number }>;
  per_stock: Array<{ symbol: string; trades: number; win_rate: number; total_return_pct: number; sharpe: number }>;
}

// ── Backtest Types ──

export interface BacktestResults {
  trades: BacktestTrade[];
  equity_curve: EquityPoint[];
  metrics: BacktestMetrics;
  monthly_returns: Record<string, number>;
  per_strategy: StrategyBreakdown[];
  regime_performance: RegimeBreakdown[];
  benchmark_metrics: { cagr: number; total_return_pct: number; max_drawdown: number };
  config: Record<string, unknown>;
  timestamp?: string;
  error?: string;
}

export interface BacktestTrade {
  trade_id: number;
  symbol: string;
  strategy: string;
  strategy_code: string;
  direction: string;
  entry_date: string;
  entry_price: number;
  stop_loss: number;
  target: number;
  qty: number;
  entry_value: number;
  ml_score: number;
  regime: string;
  confidence: number;
  reason: string;
  exit_date: string;
  exit_price: number;
  exit_reason: string;
  pnl: number;
  pnl_pct: number;
  fees: number;
  bars_held: number;
  sector: string;
}

export interface EquityPoint {
  date: string;
  equity: number;
  drawdown_pct: number;
  benchmark: number;
}

export interface BacktestMetrics {
  total_trades: number;
  win_rate: number;
  cagr: number;
  sharpe: number;
  sortino: number;
  calmar: number;
  max_drawdown: number;
  profit_factor: number;
  total_return_pct: number;
  total_pnl?: number;
  expectancy: number;
  recovery_factor: number;
  max_consecutive_losses: number;
  max_consecutive_wins: number;
  avg_pnl: number;
  avg_win: number;
  avg_loss: number;
  payoff_ratio: number;
  total_fees: number;
  avg_bars_held: number;
  sl_exits: number;
  tp_exits: number;
  signal_exits: number;
  monthly_returns: Record<string, number>;
}

export interface StrategyBreakdown {
  strategy: string;
  code: string;
  total_trades: number;
  wins: number;
  win_rate: number;
  total_pnl: number;
  avg_pnl: number;
}

export interface RegimeBreakdown {
  regime: string;
  total_trades: number;
  wins: number;
  win_rate: number;
  total_pnl: number;
}

// ── Formatting Helpers ──

export function formatCurrency(value: number): string {
  const abs = Math.abs(value);
  if (abs >= 10000000) return `₹${(value / 10000000).toFixed(2)}Cr`;
  if (abs >= 100000) return `₹${(value / 100000).toFixed(2)}L`;
  if (abs >= 1000) return `₹${(value / 1000).toFixed(1)}K`;
  return `₹${value.toFixed(0)}`;
}

export function formatPrice(value: number | null | undefined): string {
  if (value === null || value === undefined || isNaN(value)) return "—";
  return `₹${value.toLocaleString("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

export function formatPercent(value: number): string {
  const sign = value >= 0 ? "+" : "";
  return `${sign}${value.toFixed(2)}%`;
}

export function pnlColor(value: number): string {
  if (value > 0) return "text-profit";
  if (value < 0) return "text-loss";
  return "text-gray-400";
}

export function regimeBadge(regime: string): { label: string; color: string } {
  const map: Record<string, { label: string; color: string }> = {
    trending_up: { label: "🟢 Bullish", color: "badge-profit" },
    trending_down: { label: "🔴 Bearish", color: "badge-loss" },
    ranging: { label: "🟡 Ranging", color: "badge-warning" },
    high_vol: { label: "⚡ High Vol", color: "badge-loss" },
  };
  return map[regime] || { label: regime, color: "badge-neutral" };
}

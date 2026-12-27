import type {
  AblationResponse,
  BacktestResponse,
  ConfigResponse,
  CostSweepRow,
  FactorSeriesPoint,
  HealthResponse,
  LatestDecisionResponse,
  MarketOverview,
  OhlcvPoint,
  SplitType,
  WalkForwardResponse,
} from '../types/api'

const BASE = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, '') ?? ''

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
    ...init,
  })
  if (!res.ok) {
    let msg = `HTTP ${res.status}`
    try {
      const err = await res.json()
      msg = err.detail || err.message || msg
    } catch {
      /* ignore parse error */
    }
    throw new Error(msg)
  }
  return res.json() as Promise<T>
}

export const api = {
  health: () => request<HealthResponse>('/health'),
  overview: () => request<MarketOverview>('/api/v1/market/overview'),
  ohlcv: (start = '2020-01-02', end?: string) =>
    request<{ snapshot_hash: string; count: number; series: OhlcvPoint[] }>(
      `/api/v1/market/ohlcv?start=${encodeURIComponent(start)}${end ? `&end=${encodeURIComponent(end)}` : ''}`,
    ),
  factorSeries: (start = '2020-01-02', end?: string) =>
    request<{ snapshot_hash: string; count: number; series: FactorSeriesPoint[] }>(
      `/api/v1/factors/series?start=${encodeURIComponent(start)}${end ? `&end=${encodeURIComponent(end)}` : ''}`,
    ),
  latestDecision: (asOf?: string) =>
    request<LatestDecisionResponse>(
      `/api/v1/decisions/latest${asOf ? `?as_of=${encodeURIComponent(asOf)}` : ''}`,
    ),
  configDefault: () => request<ConfigResponse>('/api/v1/config/default'),
  runBacktest: (body: {
    split: SplitType
    unlock_holdout?: boolean
    strategy_override?: Record<string, unknown>
    flat_round_trip_bps?: number
    include_benchmarks?: boolean
  }) => request<BacktestResponse>('/api/v1/backtest/run', { method: 'POST', body: JSON.stringify(body) }),
  runAblation: (split: SplitType, unlock_holdout = false) =>
    request<AblationResponse>('/api/v1/backtest/ablation', {
      method: 'POST',
      body: JSON.stringify({ split, unlock_holdout }),
    }),
  runWalkForward: (mode: 'prior' | 'equal' | 'adaptive' = 'prior') =>
    request<WalkForwardResponse>('/api/v1/backtest/walk-forward', {
      method: 'POST',
      body: JSON.stringify({ mode, train_years: 2, oos_months: 6 }),
    }),
  runCostSweep: (split: SplitType = 'full', unlock_holdout = false) =>
    request<{ snapshot_hash: string; split: string; rows: CostSweepRow[] }>('/api/v1/backtest/cost-sweep', {
      method: 'POST',
      body: JSON.stringify({ split, unlock_holdout, bps_list: [0, 2, 5, 10, 20] }),
    }),
  exportUrl: (format: 'md' | 'json' | 'csv', split: SplitType = 'full', unlockHoldout = false) =>
    `${BASE}/api/v1/reports/export?format=${format}&split=${split}&unlock_holdout=${unlockHoldout}`,
}

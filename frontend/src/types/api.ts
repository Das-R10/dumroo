export type DecisionType = 'BUY' | 'SELL' | 'STAY OUT'
export type SplitType = 'train' | 'val' | 'holdout' | 'full'

export interface FactorContribution {
  factor_id: string
  short_code: string
  name: string
  dimension: string
  is_original: boolean
  raw_score: number
  weight: number
  contribution: number
  status: 'ok' | 'warmup' | 'stale_neutral'
  note: string
}

export interface DecisionPayload {
  date: string
  decision: DecisionType
  action: string
  raw_score: number
  conflict_multiplier: number
  opposing_weight: number
  adjusted_score: number
  agreement: number
  confidence: number
  regime_conflict: boolean
  vix_backwardation_veto: boolean
  stale_factors: string[]
  warmup_factors: string[]
  buy_threshold_used: number
  gates_triggered: string[]
  summary_reason: string
  factor_contributions: FactorContribution[]
}

export interface PositionPlan {
  hypothetical_equity: number
  shares: number
  notional: number
  pct_equity: number
  initial_stop_price: number
  take_profit_price: number | null
  dollar_risk_at_stop: number
  risk_pct_equity: number
  n_risk_cap: number
  n_vol_cap: number
  n_notional_cap: number
  conviction_mult: number
  binding_cap: string
}

export interface HealthResponse {
  status: string
  symbol?: string
  snapshot_hash?: string
  date_range?: { start: string; end: string }
  news_coverage_pct?: number
  news_source_mode?: string
  holdout_unlocked_count?: number
  message?: string
}

export interface MarketOverview {
  symbol: string
  market: string
  position_mode: string
  snapshot_hash: string
  latest_date: string
  close: number
  raw_close: number
  daily_change_pct: number
  atr_14: number | null
  realized_vol_20_pct: number | null
  ema_50: number | null
  ema_200: number | null
  vix: number | null
  vix3m: number | null
  vix_term_ratio: number | null
  hyg_ief_ratio: number | null
  news_staleness_days: number
  splits: Record<string, string>
  data_quality: {
    spy_rows: number
    date_start: string
    date_end: string
    aux_coverage: Record<string, { raw_missing_on_spy_days: number; coverage_pct: number }>
    news_uncertainty: { present: boolean; series_id?: string; raw_rows?: number; fresh_coverage_pct: number; source_mode: string }
  }
}

export interface LatestDecisionResponse {
  snapshot_hash: string
  symbol: string
  close_price: number
  atr_14: number
  vix_term_ratio: number | null
  aadi_detail: {
    source_date: string | null
    staleness_days: number
    epu_index: number | null
    attention_surge_z: number | null
    adopted_uncertainty_ewma: number | null
    velocity_term: number | null
    divergence_term: number | null
  }
  decision: DecisionPayload
  position_plan: PositionPlan
}

export interface OhlcvPoint {
  date: string
  open: number
  high: number
  low: number
  close: number
  volume: number
  ema_50: number | null
  ema_200: number | null
  atr_14: number | null
  vix: number | null
  vix3m: number | null
  hyg_ief_ratio: number | null
}

export interface FactorSeriesPoint {
  date: string
  close: number
  f1: number
  f2: number
  f3: number
  f4: number
  f5: number
  f5_status: string
  f5_attention_z: number | null
  f5_adopted_tone: number | null
  vix_term_ratio: number | null
  raw_score: number
  adjusted_score: number
  confidence: number
  decision: DecisionType
  action: string
}

export interface Metrics {
  initial_capital: number
  end_equity: number
  total_return_pct: number
  cagr_pct: number
  annualized_vol_pct: number
  sharpe_ratio: number
  sortino_ratio: number
  calmar_ratio: number
  max_drawdown_pct: number
  max_drawdown_duration_days: number
  trading_days: number
  num_trades?: number
  win_count?: number
  loss_count?: number
  win_rate_pct?: number
  profit_factor?: number | null
  avg_win_usd?: number
  avg_loss_usd?: number
  expectancy_usd?: number
  avg_r_multiple?: number
  avg_hold_days?: number
  total_costs_usd?: number
}

export interface TradeRecord {
  trade_id: number
  direction: 'LONG' | 'SHORT'
  entry_date: string
  exit_date: string
  shares: number
  entry_ref_price: number
  entry_fill_price: number
  exit_ref_price: number
  exit_fill_price: number
  gross_pnl: number
  net_pnl: number
  return_pct: number
  r_multiple: number
  total_cost: number
  commission_and_fees: number
  slippage_cost: number
  hold_days: number
  exit_reason: string
  entry_reason: string
  binding_cap: string
}

export interface EquityPoint {
  date: string
  equity: number
  cash: number
  position_shares: number
  exposure_pct: number
  close: number
  daily_return: number
  drawdown: number
  decision: DecisionType
  action: string
  trade_event: string | null
  adjusted_score: number
  stop_price: number | null
}

export interface PeriodicRow {
  year: number
  month?: number
  period?: string
  return_pct: number
  end_equity: number
  pnl_usd: number
}

export interface BacktestResponse {
  snapshot_hash: string
  config_hash: string
  is_exploratory_override: boolean
  split: SplitType
  start_date: string
  end_date: string
  holdout_start: string
  metrics: Metrics
  benchmark_metrics: Record<string, Metrics>
  summary: {
    start_date: string
    end_date: string
    trading_days: number
    initial_capital: number
    end_equity: number
    closed_net_pnl: number
    open_unrealized_pnl: number
    total_trading_costs: number
    accounting_reconcile_diff: number
    days_invested: number
    exposure_pct_avg: number
    decision_counts: Record<string, number>
  }
  target_audit: {
    daily_target_pct: number
    daily_hits: number
    daily_total: number
    daily_hit_rate_pct: number
    weekly_target_pct: number
    weekly_hits: number
    weekly_total: number
    weekly_hit_rate_pct: number
    monthly_target_pct: number
    monthly_hits: number
    monthly_total: number
    monthly_hit_rate_pct: number
    monthly_protection_days: number
    monthly_cap_days: number
    soft_dd_throttle_days: number
    hard_dd_halt_events: number
  }
  open_position: Record<string, unknown> | null
  periodic: { monthly: PeriodicRow[]; yearly: PeriodicRow[] }
  equity_curve: EquityPoint[]
  benchmarks: Record<string, { date: string; equity: number }[]>
  trades: TradeRecord[]
}

export interface AblationResponse {
  snapshot_hash: string
  split: SplitType
  start_date: string
  end_date: string
  variants: {
    label: string
    variant_type: string
    target: string
    metrics: Metrics
    delta_sharpe: number
    delta_cagr_pct: number
    delta_max_dd_pct: number
    delta_total_return_pct: number
  }[]
  correlation: {
    sample_size: number
    labels: string[]
    names: Record<string, string>
    pearson: Record<string, Record<string, number>>
    spearman: Record<string, Record<string, number>>
    vif: Record<string, number | null>
  }
}

export interface WalkForwardResponse {
  snapshot_hash: string
  walk_forward: {
    mode: string
    train_years: number
    oos_months: number
    folds: {
      fold: number
      train_window: string
      oos_window: string
      weights: Record<string, number>
      total_return_pct: number
      sharpe_ratio: number
      max_drawdown_pct: number
      num_trades: number
      win_rate_pct: number
    }[]
    aggregate_oos: {
      total_return_pct: number
      sharpe_ratio: number
      max_drawdown_pct: number
      total_trades: number
      positive_folds: number
      total_folds: number
    }
  }
  random_entry_null: {
    n_trials: number
    observed_sharpe: number
    null_mean_sharpe: number
    null_median_sharpe: number
    null_p95_sharpe: number
    percentile_rank: number | null
    note: string
  }
}

export interface CostSweepRow {
  round_trip_bps: number
  total_return_pct: number
  cagr_pct: number
  sharpe_ratio: number
  max_drawdown_pct: number
  profit_factor: number | null
  num_trades: number
  total_costs_usd: number
}

export interface ConfigResponse {
  default_config: Record<string, any>
  locked_config: { config_hash: string; rationale: string; validation_summary: Metrics; config: Record<string, any> } | null
  factor_metadata: {
    factor_id: string
    short_code: string
    name: string
    dimension: string
    data_source: string
    is_original: boolean
    description: string
  }[]
}

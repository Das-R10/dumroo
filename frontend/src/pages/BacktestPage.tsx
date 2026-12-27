import React, { useEffect, useState } from 'react'
import {
  Area,
  AreaChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { Download, Lock, Unlock } from 'lucide-react'
import { api } from '../api/client'
import type { BacktestResponse, SplitType } from '../types/api'
import { KpiCard } from '../components/cards/KpiCard'
import { MonthlyReturnsHeatmap } from '../components/charts/MonthlyReturnsHeatmap'
import { TradeHistoryTable } from '../components/tables/TradeHistoryTable'

export const BacktestPage: React.FC = () => {
  const [split, setSplit] = useState<SplitType>('full')
  const [unlockHoldout, setUnlockHoldout] = useState<boolean>(false)
  const [data, setData] = useState<BacktestResponse | null>(null)
  const [loading, setLoading] = useState<boolean>(false)
  const [error, setError] = useState<string | null>(null)

  const load = (sp: SplitType, unlock: boolean) => {
    setLoading(true)
    setError(null)
    api
      .runBacktest({ split: sp, unlock_holdout: unlock, include_benchmarks: true })
      .then((res) => setData(res))
      .catch((e: Error) => {
        setData(null)
        setError(e.message)
      })
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    load(split, unlockHoldout)
  }, [split, unlockHoldout])

  const chartRows =
    data?.equity_curve.map((pt, i) => ({
      date: pt.date,
      strategy: pt.equity,
      spy: data.benchmarks.spy_buy_hold?.[i]?.equity ?? null,
      b6040: data.benchmarks.portfolio_60_40?.[i]?.equity ?? null,
      sma: data.benchmarks.sma_50_200?.[i]?.equity ?? null,
      drawdown_pct: Number((pt.drawdown * 100).toFixed(2)),
    })) ?? []

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">Backtest Engine & Performance</h1>
          <p className="text-xs text-slate-500">
            Next-day Open fills · Dynamic ATR slippage · IBKR Pro-style commissions & regulatory fees · Idle cash 0%
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center bg-white border border-slate-200 rounded-lg p-0.5 text-xs">
            {(['train', 'val', 'holdout', 'full'] as SplitType[]).map((s) => (
              <button
                key={s}
                onClick={() => setSplit(s)}
                className={`px-3 py-1.5 rounded-md font-medium capitalize transition-colors ${
                  split === s ? 'bg-slate-900 text-white' : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {s === 'val' ? 'Validation' : s === 'holdout' ? 'Holdout (OOS)' : s === 'full' ? 'Full (7y)' : 'Train'}
              </button>
            ))}
          </div>

          {split === 'holdout' && (
            <button
              onClick={() => setUnlockHoldout((v) => !v)}
              className={`inline-flex items-center gap-1.5 text-xs px-3 py-2 rounded-lg border font-medium ${
                unlockHoldout
                  ? 'bg-amber-50 border-amber-300 text-amber-800'
                  : 'bg-white border-slate-200 text-slate-700'
              }`}
            >
              {unlockHoldout ? <Unlock className="h-3.5 w-3.5" /> : <Lock className="h-3.5 w-3.5" />}
              {unlockHoldout ? 'Holdout Unlocked (Logged)' : 'Unlock Holdout'}
            </button>
          )}

          <a
            href={api.exportUrl('csv', split, unlockHoldout)}
            className="inline-flex items-center gap-1.5 text-xs px-3 py-2 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 font-medium"
          >
            <Download className="h-3.5 w-3.5" /> Trades CSV
          </a>
        </div>
      </div>

      {loading && <div className="py-12 text-center text-sm text-slate-500">Running causal backtest…</div>}
      {error && (
        <div className="card p-5 border-amber-200 bg-amber-50 text-amber-900 text-sm flex items-center justify-between gap-4">
          <span>{error}</span>
          {split === 'holdout' && !unlockHoldout && (
            <button
              onClick={() => setUnlockHoldout(true)}
              className="px-3 py-1.5 rounded-lg bg-amber-700 text-white text-xs font-medium shrink-0"
            >
              Explicitly Unlock (Audit Logged)
            </button>
          )}
        </div>
      )}

      {data && !loading && (
        <>
          <div className="grid grid-cols-2 lg:grid-cols-4 xl:grid-cols-8 gap-3">
            <KpiCard
              label="Total Return"
              value={`${data.metrics.total_return_pct >= 0 ? '+' : ''}${data.metrics.total_return_pct.toFixed(2)}%`}
              sub={`End $${data.metrics.end_equity.toLocaleString()}`}
              tone={data.metrics.total_return_pct >= 0 ? 'positive' : 'negative'}
            />
            <KpiCard
              label="CAGR"
              value={`${data.metrics.cagr_pct >= 0 ? '+' : ''}${data.metrics.cagr_pct.toFixed(2)}%`}
              sub={`Vol ${data.metrics.annualized_vol_pct.toFixed(1)}%`}
            />
            <KpiCard
              label="Sharpe (rf=0)"
              value={data.metrics.sharpe_ratio.toFixed(2)}
              sub={`Sortino ${data.metrics.sortino_ratio.toFixed(2)}`}
            />
            <KpiCard
              label="Max Drawdown"
              value={`${data.metrics.max_drawdown_pct.toFixed(2)}%`}
              sub={`Longest ${data.metrics.max_drawdown_duration_days}d`}
              tone="negative"
            />
            <KpiCard
              label="Win Rate"
              value={`${(data.metrics.win_rate_pct ?? 0).toFixed(1)}%`}
              sub={`${data.metrics.win_count ?? 0}W / ${data.metrics.loss_count ?? 0}L`}
            />
            <KpiCard
              label="Profit Factor"
              value={data.metrics.profit_factor !== null && data.metrics.profit_factor !== undefined ? data.metrics.profit_factor.toFixed(2) : 'N/A'}
              sub={`Avg ${(data.metrics.avg_r_multiple ?? 0).toFixed(2)}R`}
            />
            <KpiCard
              label="Trades / Exp."
              value={`${data.metrics.num_trades ?? 0}`}
              sub={`${data.summary.exposure_pct_avg.toFixed(1)}% avg · ~${
                data.summary.days_invested > 0
                  ? (data.summary.exposure_pct_avg / (data.summary.days_invested / data.summary.trading_days)).toFixed(0)
                  : 0
              }% in trade`}
            />
            <KpiCard
              label="Costs / Diff"
              value={`$${data.summary.total_trading_costs.toFixed(0)}`}
              sub={`Recon $${data.summary.accounting_reconcile_diff.toFixed(2)}`}
            />
          </div>

          <div className="card p-5">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
              <div>
                <h2 className="text-sm font-semibold text-slate-900">Equity Curve vs. Benchmarks ($)</h2>
                <p className="text-xs text-slate-500">
                  {data.start_date} → {data.end_date} · config {data.config_hash}
                </p>
              </div>
              {split === 'full' && (
                <span className="text-[11px] font-medium px-2 py-0.5 rounded bg-amber-50 text-amber-800 border border-amber-200">
                  Vertical line marks locked Holdout start ({data.holdout_start})
                </span>
              )}
            </div>
            <div className="h-80 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={chartRows} margin={{ top: 8, right: 16, left: 4, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                  <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#64748b' }} minTickGap={60} />
                  <YAxis
                    tick={{ fontSize: 11, fill: '#64748b' }}
                    domain={['auto', 'auto']}
                    tickFormatter={(v) => `$${Math.round(v / 1000)}k`}
                  />
                  <Tooltip
                    formatter={(v: number, name: string) => [`$${Number(v).toLocaleString()}`, name]}
                    contentStyle={{ fontSize: 12, borderRadius: 8, borderColor: '#e2e8f0' }}
                  />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  {split === 'full' && (
                    <ReferenceLine x={data.holdout_start} stroke="#d97706" strokeDasharray="4 4" />
                  )}
                  <Line type="monotone" dataKey="strategy" name="FactorLens 5F" stroke="#0f172a" strokeWidth={2.2} dot={false} />
                  <Line type="monotone" dataKey="spy" name="SPY Buy & Hold" stroke="#64748b" strokeWidth={1.4} dot={false} />
                  <Line type="monotone" dataKey="b6040" name="60/40 SPY-IEF" stroke="#059669" strokeWidth={1.3} strokeDasharray="4 3" dot={false} />
                  <Line type="monotone" dataKey="sma" name="SMA 50/200" stroke="#6366f1" strokeWidth={1.3} strokeDasharray="2 2" dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>

            <div className="h-36 w-full mt-4 pt-3 border-t border-slate-100">
              <div className="text-[11px] font-medium text-slate-500 mb-1">Underwater Drawdown (%)</div>
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={chartRows} margin={{ top: 2, right: 16, left: 4, bottom: 0 }}>
                  <XAxis dataKey="date" hide />
                  <YAxis tick={{ fontSize: 10, fill: '#64748b' }} tickFormatter={(v) => `${v}%`} />
                  <Tooltip
                    formatter={(v: number) => [`${v}%`, 'Drawdown']}
                    contentStyle={{ fontSize: 12, borderRadius: 8, borderColor: '#e2e8f0' }}
                  />
                  <ReferenceLine y={-10} stroke="#e11d48" strokeDasharray="3 3" />
                  <Area type="monotone" dataKey="drawdown_pct" stroke="#e11d48" fill="#ffe4e6" strokeWidth={1.3} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <div className="card p-5">
              <h3 className="text-sm font-semibold text-slate-900 mb-3">Results vs. Profit Targets & Risk Limits</h3>
              <div className="grid grid-cols-3 gap-3 text-xs font-mono">
                <div className="p-3 rounded-lg bg-slate-50 border border-slate-100">
                  <div className="font-sans text-[11px] text-slate-500">Daily Target +{data.target_audit.daily_target_pct}%</div>
                  <div className="text-lg font-semibold text-slate-900 mt-0.5">{data.target_audit.daily_hit_rate_pct}%</div>
                  <div className="text-[10px] text-slate-500">{data.target_audit.daily_hits}/{data.target_audit.daily_total} days</div>
                </div>
                <div className="p-3 rounded-lg bg-slate-50 border border-slate-100">
                  <div className="font-sans text-[11px] text-slate-500">Weekly +{data.target_audit.weekly_target_pct}%</div>
                  <div className="text-lg font-semibold text-slate-900 mt-0.5">{data.target_audit.weekly_hit_rate_pct}%</div>
                  <div className="text-[10px] text-slate-500">{data.target_audit.weekly_hits}/{data.target_audit.weekly_total} wks</div>
                </div>
                <div className="p-3 rounded-lg bg-slate-50 border border-slate-100">
                  <div className="font-sans text-[11px] text-slate-500">Monthly +{data.target_audit.monthly_target_pct}%</div>
                  <div className="text-lg font-semibold text-slate-900 mt-0.5">{data.target_audit.monthly_hit_rate_pct}%</div>
                  <div className="text-[10px] text-slate-500">{data.target_audit.monthly_hits}/{data.target_audit.monthly_total} mos</div>
                </div>
              </div>
              <div className="mt-3 text-[11px] text-slate-600 grid grid-cols-2 gap-2 font-mono">
                <span>Profit-prot days: {data.target_audit.monthly_protection_days}</span>
                <span>Monthly-cap days: {data.target_audit.monthly_cap_days}</span>
                <span>Soft-DD days (−6%): {data.target_audit.soft_dd_throttle_days}</span>
                <span>Hard-DD halts (−10%): {data.target_audit.hard_dd_halt_events}</span>
              </div>
            </div>

            <div className="card p-5 overflow-x-auto">
              <h3 className="text-sm font-semibold text-slate-900 mb-3">Benchmark Comparison</h3>
              <table className="w-full text-xs font-mono tabular-nums">
                <thead className="text-slate-500 text-[11px] border-b border-slate-200">
                  <tr>
                    <th className="py-1.5 text-left font-sans font-medium">System</th>
                    <th className="py-1.5 text-right font-medium">Return</th>
                    <th className="py-1.5 text-right font-medium">CAGR</th>
                    <th className="py-1.5 text-right font-medium">Sharpe</th>
                    <th className="py-1.5 text-right font-medium">Max DD</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  <tr className="font-semibold text-slate-900 bg-slate-50/70">
                    <td className="py-2 font-sans">FactorLens (5F)</td>
                    <td className="py-2 text-right">{data.metrics.total_return_pct >= 0 ? '+' : ''}{data.metrics.total_return_pct.toFixed(2)}%</td>
                    <td className="py-2 text-right">{data.metrics.cagr_pct.toFixed(2)}%</td>
                    <td className="py-2 text-right">{data.metrics.sharpe_ratio.toFixed(3)}</td>
                    <td className="py-2 text-right text-rose-700">{data.metrics.max_drawdown_pct.toFixed(2)}%</td>
                  </tr>
                  {Object.entries(data.benchmark_metrics).map(([k, m]) => (
                    <tr key={k} className="text-slate-600">
                      <td className="py-2 font-sans">
                        {k === 'spy_buy_hold' ? 'SPY Buy & Hold' : k === 'portfolio_60_40' ? '60/40 SPY-IEF' : k === 'sma_50_200' ? 'SMA 50/200' : 'Flat Cash (0%)'}
                      </td>
                      <td className="py-2 text-right">{m.total_return_pct >= 0 ? '+' : ''}{m.total_return_pct.toFixed(2)}%</td>
                      <td className="py-2 text-right">{m.cagr_pct.toFixed(2)}%</td>
                      <td className="py-2 text-right">{m.sharpe_ratio.toFixed(3)}</td>
                      <td className="py-2 text-right">{m.max_drawdown_pct.toFixed(2)}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <MonthlyReturnsHeatmap monthly={data.periodic.monthly} yearly={data.periodic.yearly} />
          <TradeHistoryTable trades={data.trades} />
        </>
      )}
    </div>
  )
}

import React, { useEffect, useState } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api } from '../api/client'
import type { AblationResponse, CostSweepRow, SplitType, WalkForwardResponse } from '../types/api'
import { CorrelationMatrix } from '../components/charts/CorrelationMatrix'
import { KpiCard } from '../components/cards/KpiCard'

export const ValidationPage: React.FC = () => {
  const [split, setSplit] = useState<SplitType>('val')
  const [ablation, setAblation] = useState<AblationResponse | null>(null)
  const [wf, setWf] = useState<WalkForwardResponse | null>(null)
  const [wfMode, setWfMode] = useState<'prior' | 'equal' | 'adaptive'>('prior')
  const [costSweep, setCostSweep] = useState<CostSweepRow[]>([])

  useEffect(() => {
    api.runAblation(split).then(setAblation).catch(() => setAblation(null))
  }, [split])

  useEffect(() => {
    api.runWalkForward(wfMode).then(setWf).catch(() => setWf(null))
  }, [wfMode])

  useEffect(() => {
    api.runCostSweep('full').then((r) => setCostSweep(r.rows)).catch(() => setCostSweep([]))
  }, [])

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">Validation, Ablation & Stress Testing</h1>
          <p className="text-xs text-slate-500">
            Empirical proof of whether each factor adds value, avoids redundancy, and survives higher transaction costs
          </p>
        </div>

        <div className="flex items-center bg-white border border-slate-200 rounded-lg p-0.5 text-xs">
          {(['train', 'val', 'full'] as SplitType[]).map((s) => (
            <button
              key={s}
              onClick={() => setSplit(s)}
              className={`px-3 py-1.5 rounded-md font-medium capitalize ${
                split === s ? 'bg-slate-900 text-white' : 'text-slate-600'
              }`}
            >
              {s === 'val' ? 'Validation' : s === 'full' ? 'Full (7y)' : 'Train'}
            </button>
          ))}
        </div>
      </div>

      {ablation && (
        <>
          <div className="card p-5 overflow-x-auto">
            <h2 className="text-sm font-semibold text-slate-900 mb-1">Leave-One-Out & Single-Factor Ablation ({ablation.split})</h2>
            <p className="text-xs text-slate-500 mb-3">
              A negative Δ Sharpe when dropping a factor means that factor <strong>helped</strong> the full 5-factor model.
            </p>
            <table className="w-full text-xs font-mono tabular-nums">
              <thead className="text-slate-500 text-[11px] border-b border-slate-200">
                <tr>
                  <th className="py-2 text-left font-sans font-medium">Variant</th>
                  <th className="py-2 text-right font-medium">Return</th>
                  <th className="py-2 text-right font-medium">CAGR</th>
                  <th className="py-2 text-right font-medium">Sharpe</th>
                  <th className="py-2 text-right font-medium">Δ Sharpe</th>
                  <th className="py-2 text-right font-medium">Max DD</th>
                  <th className="py-2 text-right font-medium">Trades</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {ablation.variants.map((v) => (
                  <tr
                    key={v.label}
                    className={
                      v.variant_type === 'baseline'
                        ? 'bg-slate-50 font-semibold text-slate-900'
                        : 'text-slate-700'
                    }
                  >
                    <td className="py-2 font-sans">{v.label}</td>
                    <td className="py-2 text-right">{v.metrics.total_return_pct >= 0 ? '+' : ''}{v.metrics.total_return_pct.toFixed(2)}%</td>
                    <td className="py-2 text-right">{v.metrics.cagr_pct.toFixed(2)}%</td>
                    <td className="py-2 text-right">{v.metrics.sharpe_ratio.toFixed(3)}</td>
                    <td
                      className={`py-2 text-right font-semibold ${
                        v.delta_sharpe < -0.02
                          ? 'text-emerald-700'
                          : v.delta_sharpe > 0.02
                          ? 'text-rose-700'
                          : 'text-slate-400'
                      }`}
                    >
                      {v.delta_sharpe >= 0 ? '+' : ''}
                      {v.delta_sharpe.toFixed(3)}
                    </td>
                    <td className="py-2 text-right">{v.metrics.max_drawdown_pct.toFixed(2)}%</td>
                    <td className="py-2 text-right">{v.metrics.num_trades}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <CorrelationMatrix
            labels={ablation.correlation.labels}
            names={ablation.correlation.names}
            pearson={ablation.correlation.pearson}
            vif={ablation.correlation.vif}
            sampleSize={ablation.correlation.sample_size}
          />
        </>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
        <div className="card p-5">
          <div className="flex items-center justify-between mb-3">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">Walk-Forward OOS Folds (2y → 6m)</h3>
              <p className="text-xs text-slate-500">Compare static prior, equal weight, and adaptive shrinkage</p>
            </div>
            <select
              value={wfMode}
              onChange={(e) => setWfMode(e.target.value as 'prior' | 'equal' | 'adaptive')}
              className="text-xs px-2 py-1 rounded border border-slate-200 bg-white"
            >
              <option value="prior">Prior Weights</option>
              <option value="equal">Equal Weight (1/5)</option>
              <option value="adaptive">Adaptive IC Shrinkage</option>
            </select>
          </div>
          {wf && (
            <>
              <div className="grid grid-cols-3 gap-2 mb-3">
                <KpiCard label="Stitched OOS Ret" value={`${wf.walk_forward.aggregate_oos.total_return_pct >= 0 ? '+' : ''}${wf.walk_forward.aggregate_oos.total_return_pct.toFixed(1)}%`} />
                <KpiCard label="OOS Sharpe" value={wf.walk_forward.aggregate_oos.sharpe_ratio.toFixed(2)} />
                <KpiCard label="Pos. Folds" value={`${wf.walk_forward.aggregate_oos.positive_folds}/${wf.walk_forward.aggregate_oos.total_folds}`} />
              </div>
              <div className="h-56 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={wf.walk_forward.folds} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                    <XAxis dataKey="fold" tickFormatter={(f) => `F${f}`} tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => `${v}%`} />
                    <Tooltip
                      formatter={(v: number) => [`${v >= 0 ? '+' : ''}${v.toFixed(2)}%`, 'OOS Return']}
                      labelFormatter={(f) => wf.walk_forward.folds.find((x) => x.fold === f)?.oos_window ?? ''}
                      contentStyle={{ fontSize: 12, borderRadius: 8 }}
                    />
                    <ReferenceLine y={0} stroke="#94a3b8" />
                    <Bar dataKey="total_return_pct" radius={[4, 4, 0, 0]}>
                      {wf.walk_forward.folds.map((f) => (
                        <Cell key={f.fold} fill={f.total_return_pct >= 0 ? '#10b981' : '#f43f5e'} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </>
          )}
        </div>

        <div className="card p-5 space-y-4">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">Cost Sensitivity Sweep (0 → 20 bps RT, Full Period)</h3>
            <p className="text-xs text-slate-500">Stress-tests robustness up to Indian-delivery-style friction (~20 bps)</p>
          </div>
          <div className="h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={costSweep} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                <XAxis dataKey="round_trip_bps" tickFormatter={(v) => `${v}bp`} tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip contentStyle={{ fontSize: 12, borderRadius: 8 }} />
                <Line type="monotone" dataKey="sharpe_ratio" name="Sharpe Ratio" stroke="#0f172a" strokeWidth={2} dot />
              </LineChart>
            </ResponsiveContainer>
          </div>

          {wf && (
            <div className="p-3.5 rounded-lg bg-slate-50 border border-slate-200/80 text-xs space-y-1">
              <div className="font-semibold text-slate-900">Random-Entry Null Timing Test ({wf.random_entry_null.n_trials} trials)</div>
              <div className="font-mono text-slate-700">
                Observed Sharpe: <strong>{wf.random_entry_null.observed_sharpe}</strong> · Null Median: {wf.random_entry_null.null_median_sharpe} · P95: {wf.random_entry_null.null_p95_sharpe} · Rank: <strong>{wf.random_entry_null.percentile_rank ?? 'N/A'}%</strong>
              </div>
              <div className="text-[11px] text-slate-500">{wf.random_entry_null.note}</div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

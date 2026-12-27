import React, { useEffect, useState } from 'react'
import {
  Area,
  CartesianGrid,
  Line,
  ComposedChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { Sparkles } from 'lucide-react'
import { api } from '../api/client'
import type { LatestDecisionResponse, MarketOverview, OhlcvPoint } from '../types/api'
import { DecisionBanner } from '../components/cards/DecisionBanner'
import { FactorScorecard } from '../components/cards/FactorScorecard'
import { KpiCard } from '../components/cards/KpiCard'
import { FactorContributionBar } from '../components/charts/FactorContributionBar'

export const OverviewPage: React.FC = () => {
  const [overview, setOverview] = useState<MarketOverview | null>(null)
  const [latest, setLatest] = useState<LatestDecisionResponse | null>(null)
  const [ohlcv, setOhlcv] = useState<OhlcvPoint[]>([])
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    Promise.all([api.overview(), api.latestDecision(), api.ohlcv('2023-01-01')])
      .then(([ov, ld, oh]) => {
        setOverview(ov)
        setLatest(ld)
        setOhlcv(oh.series)
      })
      .catch((e: Error) => setError(e.message))
  }, [])

  if (error) {
    return (
      <div className="card p-6 border-rose-200 bg-rose-50 text-rose-800 text-sm">
        Failed to load market overview: {error}
      </div>
    )
  }

  if (!overview || !latest) {
    return <div className="py-16 text-center text-sm text-slate-500">Loading frozen SPY snapshot…</div>
  }

  const p = latest.position_plan

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">Market Overview & Latest Decision</h1>
          <p className="text-xs text-slate-500">
            {overview.symbol} · {overview.market} · Mode: <span className="font-mono">{overview.position_mode}</span> ·
            Data through <span className="font-mono">{overview.latest_date}</span>
          </p>
        </div>
        <div className="text-[11px] font-mono text-slate-500 bg-white px-3 py-1.5 rounded-lg border border-slate-200">
          snapshot {overview.snapshot_hash} · {overview.data_quality.spy_rows} bars
        </div>
      </div>

      <DecisionBanner symbol={overview.symbol} closePrice={latest.close_price} decision={latest.decision} />

      <div className="grid grid-cols-2 lg:grid-cols-6 gap-3">
        <KpiCard
          label="SPY Adj. Close"
          value={`$${overview.close.toFixed(2)}`}
          sub={`${overview.daily_change_pct >= 0 ? '+' : ''}${overview.daily_change_pct.toFixed(2)}% day`}
          tone={overview.daily_change_pct >= 0 ? 'positive' : 'negative'}
        />
        <KpiCard
          label="ATR (14)"
          value={overview.atr_14 ? `$${overview.atr_14.toFixed(2)}` : '—'}
          sub={`RVol20: ${overview.realized_vol_20_pct ?? '—'}%`}
        />
        <KpiCard
          label="VIX / VIX3M"
          value={overview.vix_term_ratio ? overview.vix_term_ratio.toFixed(2) : '—'}
          sub={`VIX ${overview.vix ?? '—'} · 3M ${overview.vix3m ?? '—'}`}
          tone={(overview.vix_term_ratio ?? 0) > 1.05 ? 'negative' : 'default'}
        />
        <KpiCard
          label="HYG / IEF"
          value={overview.hyg_ief_ratio ? overview.hyg_ief_ratio.toFixed(3) : '—'}
          sub="Credit appetite ratio"
        />
        <KpiCard
          label="Plan Position"
          value={`${p.shares} sh`}
          sub={`${p.pct_equity.toFixed(1)}% · cap: ${p.binding_cap}`}
        />
        <KpiCard
          label="Stop / Max Risk"
          value={`$${p.initial_stop_price.toFixed(2)}`}
          sub={`$${p.dollar_risk_at_stop.toFixed(0)} (${p.risk_pct_equity.toFixed(2)}%)`}
        />
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-5">
        <div className="xl:col-span-2">
          <FactorScorecard items={latest.decision.factor_contributions} />
        </div>
        <div className="card p-5 flex flex-col justify-between">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">Weighted Contribution Breakdown</h2>
            <p className="text-xs text-slate-500 mb-2">
              Sum = {latest.decision.raw_score >= 0 ? '+' : ''}
              {latest.decision.raw_score.toFixed(3)} · × κ={latest.decision.conflict_multiplier.toFixed(2)}
            </p>
            <FactorContributionBar items={latest.decision.factor_contributions} />
          </div>

          <div className="mt-4 pt-3 border-t border-slate-100 space-y-1.5 text-[11px]">
            <div className="flex items-center gap-1.5 font-semibold text-indigo-700">
              <Sparkles className="h-3.5 w-3.5" /> Original Factor: AADI (FRED USEPUINDXD, t−1)
            </div>
            <div className="grid grid-cols-2 gap-x-4 gap-y-1 font-mono text-slate-600">
              <span>EPU date: {latest.aadi_detail.source_date ?? 'N/A'}</span>
              <span>EPU idx: {latest.aadi_detail.epu_index ?? 'N/A'}</span>
              <span>S_attn z: {latest.aadi_detail.attention_surge_z ?? 'N/A'}</span>
              <span>A_adopt: {latest.aadi_detail.adopted_uncertainty_ewma ?? 'N/A'}</span>
            </div>
          </div>
        </div>
      </div>

      <div className="card p-5">
        <div className="mb-3 flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">SPY Price & Trend Anchors (2023–Present)</h2>
            <p className="text-xs text-slate-500">Adjusted close with causal EMA(50) and EMA(200)</p>
          </div>
        </div>
        <div className="h-72 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={ohlcv} margin={{ top: 8, right: 16, left: -4, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
              <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#64748b' }} minTickGap={50} />
              <YAxis
                tick={{ fontSize: 11, fill: '#64748b' }}
                domain={['auto', 'auto']}
                tickFormatter={(v) => `$${v}`}
              />
              <Tooltip
                contentStyle={{ fontSize: 12, borderRadius: 8, borderColor: '#e2e8f0' }}
                formatter={(val: number, name: string) => [`$${Number(val).toFixed(2)}`, name]}
              />
              <Area
                type="monotone"
                dataKey="close"
                name="SPY Adj Close"
                stroke="#0f172a"
                fill="#e2e8f0"
                fillOpacity={0.35}
                strokeWidth={1.7}
                dot={false}
              />
              <Line
                type="monotone"
                dataKey="ema_50"
                name="EMA 50"
                stroke="#059669"
                strokeWidth={1.3}
                dot={false}
              />
              <Line
                type="monotone"
                dataKey="ema_200"
                name="EMA 200"
                stroke="#d97706"
                strokeWidth={1.3}
                strokeDasharray="4 3"
                dot={false}
              />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  )
}

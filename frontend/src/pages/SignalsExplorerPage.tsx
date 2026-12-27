import React, { useEffect, useState } from 'react'
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api } from '../api/client'
import type { FactorSeriesPoint, LatestDecisionResponse } from '../types/api'
import { DecisionBanner } from '../components/cards/DecisionBanner'
import { FactorScorecard } from '../components/cards/FactorScorecard'

const PRESET_DATES = [
  { label: 'COVID Crash (2020-03-16)', date: '2020-03-16' },
  { label: '2022 Bear Low (2022-10-12)', date: '2022-10-12' },
  { label: '2023 Rally (2023-07-19)', date: '2023-07-19' },
  { label: 'Aug 2024 Vol Spike (2024-08-05)', date: '2024-08-05' },
  { label: 'Latest Snapshot', date: '' },
]

export const SignalsExplorerPage: React.FC = () => {
  const [series, setSeries] = useState<FactorSeriesPoint[]>([])
  const [selectedDate, setSelectedDate] = useState<string>('')
  const [detail, setDetail] = useState<LatestDecisionResponse | null>(null)
  const [windowStart, setWindowStart] = useState<string>('2024-01-01')

  useEffect(() => {
    api.factorSeries(windowStart).then((r) => setSeries(r.series)).catch(() => setSeries([]))
  }, [windowStart])

  useEffect(() => {
    api
      .latestDecision(selectedDate || undefined)
      .then(setDetail)
      .catch(() => setDetail(null))
  }, [selectedDate])

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">Signals & Explainability Explorer</h1>
          <p className="text-xs text-slate-500">
            Inspect the exact five-factor reasoning, conflict penalty, and AADI media divergence on any historical date
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {PRESET_DATES.map((p) => (
            <button
              key={p.label}
              onClick={() => setSelectedDate(p.date)}
              className={`text-[11px] px-2.5 py-1.5 rounded-lg border font-medium transition-colors ${
                selectedDate === p.date
                  ? 'bg-slate-900 text-white border-slate-900'
                  : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
              }`}
            >
              {p.label}
            </button>
          ))}
          <input
            type="date"
            value={selectedDate}
            onChange={(e) => setSelectedDate(e.target.value)}
            className="text-xs font-mono px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white"
          />
        </div>
      </div>

      {detail && (
        <>
          <DecisionBanner symbol={detail.symbol} closePrice={detail.close_price} decision={detail.decision} />
          <FactorScorecard items={detail.decision.factor_contributions} />
        </>
      )}

      <div className="card p-5">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">Composite Adjusted Score History</h2>
            <p className="text-xs text-slate-500">Dotted lines mark BUY entry (+0.18) and long exit (−0.05) hysteresis band</p>
          </div>
          <select
            value={windowStart}
            onChange={(e) => setWindowStart(e.target.value)}
            className="text-xs px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white"
          >
            <option value="2020-01-02">Since 2020</option>
            <option value="2022-01-01">Since 2022</option>
            <option value="2024-01-01">Since 2024</option>
            <option value="2025-07-01">Holdout (2025-07+)</option>
          </select>
        </div>
        <div className="h-64 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={series} margin={{ top: 8, right: 16, left: -12, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
              <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#64748b' }} minTickGap={50} />
              <YAxis domain={[-1, 1]} tick={{ fontSize: 11, fill: '#64748b' }} />
              <Tooltip contentStyle={{ fontSize: 12, borderRadius: 8, borderColor: '#e2e8f0' }} />
              <ReferenceLine y={0.18} stroke="#059669" strokeDasharray="4 3" label={{ value: '+0.18 BUY', position: 'insideTopRight', fontSize: 10, fill: '#059669' }} />
              <ReferenceLine y={0} stroke="#94a3b8" />
              <ReferenceLine y={-0.05} stroke="#e11d48" strokeDasharray="4 3" label={{ value: '-0.05 EXIT', position: 'insideBottomRight', fontSize: 10, fill: '#e11d48' }} />
              <Line type="monotone" dataKey="adjusted_score" name="Adjusted Score" stroke="#0f172a" strokeWidth={1.6} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="card p-5">
        <div className="mb-3">
          <h2 className="text-sm font-semibold text-slate-900">Original Factor F5 (AADI): Uncertainty Surge vs. Adopted Regime</h2>
          <p className="text-xs text-slate-500">
            Visualizes fast newspaper policy-uncertainty buzz (S_attn z-score) vs. fatigue-decayed adoption (A_adopt EWMA, FRED USEPUINDXD t−1)
          </p>
        </div>
        <div className="h-60 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={series} margin={{ top: 8, right: 16, left: -12, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
              <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#64748b' }} minTickGap={50} />
              <YAxis tick={{ fontSize: 11, fill: '#64748b' }} />
              <Tooltip contentStyle={{ fontSize: 12, borderRadius: 8, borderColor: '#e2e8f0' }} />
              <ReferenceLine y={0} stroke="#94a3b8" />
              <Line type="monotone" dataKey="f5_attention_z" name="Uncertainty Surge (S_attn)" stroke="#6366f1" strokeWidth={1.3} dot={false} />
              <Line type="monotone" dataKey="f5_adopted_tone" name="Adopted Regime (A_adopt)" stroke="#0ea5e9" strokeWidth={1.6} dot={false} />
              <Line type="monotone" dataKey="f5" name="F5 Score" stroke="#0f172a" strokeWidth={1.2} strokeDasharray="3 2" dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  )
}

import React from 'react'
import { Sparkles } from 'lucide-react'
import type { FactorContribution } from '../../types/api'

export const FactorScorecard: React.FC<{ items: FactorContribution[] }> = ({ items }) => {
  return (
    <div className="card p-5">
      <div className="flex items-center justify-between mb-4">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">Five-Factor Scorecard</h2>
          <p className="text-xs text-slate-500">Normalized scores in [−1, +1] · strictly causal inputs</p>
        </div>
        <div className="flex items-center gap-3 text-[11px] text-slate-500">
          <span className="inline-flex items-center gap-1">
            <span className="h-2 w-2 rounded-full bg-rose-500" /> Bearish
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2 w-2 rounded-full bg-emerald-500" /> Bullish
          </span>
        </div>
      </div>

      <div className="space-y-4">
        {items.map((f) => {
          const pct = Math.abs(f.raw_score) * 50
          const isPos = f.raw_score >= 0
          return (
            <div key={f.factor_id} className="space-y-1.5">
              <div className="flex items-center justify-between gap-3">
                <div className="flex items-center gap-2 min-w-0">
                  <span className="font-mono text-[11px] font-semibold px-1.5 py-0.5 rounded bg-slate-100 text-slate-700">
                    {f.short_code}
                  </span>
                  <span className="text-[13px] font-medium text-slate-900 truncate">{f.name}</span>
                  {f.is_original && (
                    <span className="inline-flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wide px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-700 border border-indigo-200/70">
                      <Sparkles className="h-2.5 w-2.5" /> Original
                    </span>
                  )}
                  {f.status !== 'ok' && (
                    <span className="text-[10px] font-medium px-1.5 py-0.5 rounded bg-amber-50 text-amber-700 border border-amber-200">
                      {f.status}
                    </span>
                  )}
                </div>
                <div className="flex items-center gap-4 shrink-0 font-mono text-xs tabular-nums">
                  <span className="text-slate-400">w={Math.round(f.weight * 100)}%</span>
                  <span className={isPos ? 'text-emerald-700 font-semibold' : 'text-rose-700 font-semibold'}>
                    {f.raw_score >= 0 ? '+' : ''}
                    {f.raw_score.toFixed(2)}
                  </span>
                  <span className="text-slate-600 w-16 text-right">
                    {f.contribution >= 0 ? '+' : ''}
                    {f.contribution.toFixed(3)}
                  </span>
                </div>
              </div>

              <div className="relative h-2 bg-slate-100 rounded-full overflow-hidden">
                <div className="absolute left-1/2 top-0 bottom-0 w-px bg-slate-300 z-10" />
                <div
                  className={`absolute top-0 bottom-0 transition-all ${
                    f.status !== 'ok' ? 'bg-amber-300' : isPos ? 'bg-emerald-500' : 'bg-rose-500'
                  }`}
                  style={{
                    left: isPos ? '50%' : `${50 - pct}%`,
                    width: `${pct}%`,
                  }}
                />
              </div>

              <div className="flex items-center justify-between text-[11px] text-slate-500">
                <span>{f.dimension}</span>
                <span className="truncate max-w-[65%] text-right">{f.note}</span>
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}

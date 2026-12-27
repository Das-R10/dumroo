import React from 'react'
import { AlertTriangle, ShieldAlert, TrendingDown, TrendingUp, PauseCircle } from 'lucide-react'
import type { DecisionPayload } from '../../types/api'

export const DecisionBanner: React.FC<{
  symbol: string
  closePrice: number
  decision: DecisionPayload
}> = ({ symbol, closePrice, decision }) => {
  const styles =
    decision.decision === 'BUY'
      ? {
          bg: 'bg-emerald-50/70 border-emerald-200',
          badge: 'bg-emerald-600 text-white',
          Icon: TrendingUp,
        }
      : decision.decision === 'SELL'
      ? {
          bg: 'bg-rose-50/70 border-rose-200',
          badge: 'bg-rose-600 text-white',
          Icon: TrendingDown,
        }
      : {
          bg: 'bg-slate-50 border-slate-200',
          badge: 'bg-slate-700 text-white',
          Icon: PauseCircle,
        }

  const { Icon } = styles

  return (
    <div className={`rounded-xl border p-5 ${styles.bg}`}>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-2 max-w-3xl">
          <div className="flex flex-wrap items-center gap-2.5">
            <span className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-md text-xs font-bold tracking-wide ${styles.badge}`}>
              <Icon className="h-3.5 w-3.5" />
              {decision.decision}
            </span>
            <span className="font-mono text-xs px-2 py-0.5 rounded bg-white/80 border border-slate-200 text-slate-700">
              {decision.action}
            </span>
            <span className="text-xs text-slate-500 font-mono">
              {symbol} @ ${closePrice.toFixed(2)} · {decision.date}
            </span>
            {decision.regime_conflict && (
              <span className="inline-flex items-center gap-1 text-[11px] font-medium px-2 py-0.5 rounded bg-amber-100 text-amber-800">
                <AlertTriangle className="h-3 w-3" /> F1 vs F3 conflict veto
              </span>
            )}
            {decision.vix_backwardation_veto && (
              <span className="inline-flex items-center gap-1 text-[11px] font-medium px-2 py-0.5 rounded bg-rose-100 text-rose-800">
                <ShieldAlert className="h-3 w-3" /> VIX backwardation veto
              </span>
            )}
          </div>
          <p className="text-[13.5px] leading-relaxed text-slate-800">{decision.summary_reason}</p>
        </div>

        <div className="flex items-center gap-5 shrink-0 font-mono tabular-nums">
          <div className="text-right">
            <div className="text-[10px] uppercase tracking-wide text-slate-500 font-sans">Adj. Score</div>
            <div className="text-2xl font-bold text-slate-900">
              {decision.adjusted_score >= 0 ? '+' : ''}
              {decision.adjusted_score.toFixed(3)}
            </div>
            <div className="text-[10px] text-slate-500">
              raw {decision.raw_score >= 0 ? '+' : ''}
              {decision.raw_score.toFixed(3)} × κ={decision.conflict_multiplier.toFixed(2)}
            </div>
          </div>
          <div className="h-10 w-px bg-slate-300/70" />
          <div className="text-right">
            <div className="text-[10px] uppercase tracking-wide text-slate-500 font-sans">Signal Strength</div>
            <div className="text-2xl font-bold text-slate-900">
              {Math.round(decision.confidence * 100)}%
            </div>
            <div className="text-[10px] text-slate-500">
              agree {Math.round(decision.agreement * 100)}%
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

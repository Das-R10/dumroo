import React from 'react'

interface KpiCardProps {
  label: string
  value: string
  sub?: string
  tone?: 'default' | 'positive' | 'negative' | 'warning'
}

export const KpiCard: React.FC<KpiCardProps> = ({ label, value, sub, tone = 'default' }) => {
  const toneClass =
    tone === 'positive'
      ? 'text-emerald-700'
      : tone === 'negative'
      ? 'text-rose-700'
      : tone === 'warning'
      ? 'text-amber-700'
      : 'text-slate-900'

  return (
    <div className="card px-4 py-3.5">
      <div className="text-[11px] font-medium uppercase tracking-wide text-slate-500">{label}</div>
      <div className={`mt-1 text-xl font-semibold tabular-nums font-mono tracking-tight ${toneClass}`}>
        {value}
      </div>
      {sub && <div className="mt-0.5 text-[11px] text-slate-500 tabular-nums">{sub}</div>}
    </div>
  )
}

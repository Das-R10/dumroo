import React from 'react'

interface Props {
  labels: string[]
  names: Record<string, string>
  pearson: Record<string, Record<string, number>>
  vif: Record<string, number | null>
  sampleSize: number
}

function corrColor(v: number): string {
  const a = Math.abs(v)
  if (a >= 0.99) return 'bg-slate-200 text-slate-700'
  if (v >= 0.5) return 'bg-rose-500 text-white'
  if (v >= 0.25) return 'bg-rose-100 text-rose-900'
  if (v <= -0.5) return 'bg-indigo-500 text-white'
  if (v <= -0.25) return 'bg-indigo-100 text-indigo-900'
  return 'bg-emerald-50 text-emerald-900'
}

export const CorrelationMatrix: React.FC<Props> = ({ labels, names, pearson, vif, sampleSize }) => {
  if (!labels.length) return null
  return (
    <div className="card p-5">
      <div className="flex items-start justify-between mb-3 gap-4">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">Factor Correlation Matrix (Pearson) & VIF</h3>
          <p className="text-xs text-slate-500">
            Empirical check against redundancy · N={sampleSize} valid trading days · target |r| &lt; 0.60, VIF &lt; 2.5
          </p>
        </div>
      </div>

      <table className="w-full text-xs font-mono tabular-nums border-separate border-spacing-1">
        <thead>
          <tr className="text-slate-500">
            <th className="text-left font-sans font-medium pr-2">Factor</th>
            {labels.map((c) => (
              <th key={c} className="text-center font-medium">
                {c}
              </th>
            ))}
            <th className="text-right font-sans font-medium pl-2">VIF</th>
          </tr>
        </thead>
        <tbody>
          {labels.map((r) => (
            <tr key={r}>
              <td className="pr-2 font-sans text-slate-700 whitespace-nowrap">
                <span className="font-mono font-semibold mr-1.5">{r}</span>
                <span className="text-[11px] text-slate-500">{names[r]}</span>
              </td>
              {labels.map((c) => {
                const val = pearson[r]?.[c] ?? 0
                return (
                  <td key={c} className={`text-center py-2 px-2 rounded ${corrColor(val)}`}>
                    {val.toFixed(2)}
                  </td>
                )
              })}
              <td className="text-right pl-2 font-semibold">
                <span
                  className={`px-2 py-0.5 rounded ${
                    (vif[r] ?? 99) < 2.5
                      ? 'bg-emerald-50 text-emerald-700'
                      : 'bg-amber-50 text-amber-700'
                  }`}
                >
                  {vif[r] !== null && vif[r] !== undefined ? vif[r]!.toFixed(2) : 'N/A'}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

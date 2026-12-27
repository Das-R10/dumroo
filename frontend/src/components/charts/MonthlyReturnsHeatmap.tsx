import React from 'react'
import type { PeriodicRow } from '../../types/api'

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

function cellColor(val: number | undefined): string {
  if (val === undefined) return 'bg-slate-50 text-slate-300'
  if (val >= 3) return 'bg-emerald-600 text-white'
  if (val >= 1.5) return 'bg-emerald-200 text-emerald-950'
  if (val > 0) return 'bg-emerald-50 text-emerald-800'
  if (val === 0) return 'bg-slate-50 text-slate-500'
  if (val > -1.5) return 'bg-rose-50 text-rose-800'
  if (val > -3) return 'bg-rose-200 text-rose-950'
  return 'bg-rose-600 text-white'
}

export const MonthlyReturnsHeatmap: React.FC<{
  monthly: PeriodicRow[]
  yearly: PeriodicRow[]
}> = ({ monthly, yearly }) => {
  const years = Array.from(new Set(monthly.map((r) => r.year))).sort((a, b) => a - b)
  const map = new Map<string, number>()
  monthly.forEach((r) => map.set(`${r.year}-${r.month}`, r.return_pct))
  const yearMap = new Map<number, number>()
  yearly.forEach((r) => yearMap.set(r.year, r.return_pct))

  if (years.length === 0) return null

  return (
    <div className="card p-5 overflow-x-auto">
      <div className="mb-3">
        <h3 className="text-sm font-semibold text-slate-900">Periodic Returns Heatmap (%)</h3>
        <p className="text-xs text-slate-500">Compounded monthly and full-year net equity returns after costs</p>
      </div>
      <table className="w-full text-[11px] font-mono tabular-nums border-separate border-spacing-1">
        <thead>
          <tr className="text-slate-500">
            <th className="text-left font-sans font-medium pr-2">Year</th>
            {MONTHS.map((m) => (
              <th key={m} className="text-center font-sans font-medium px-1">
                {m}
              </th>
            ))}
            <th className="text-right font-sans font-semibold pl-2">YTD / Yr</th>
          </tr>
        </thead>
        <tbody>
          {years.map((yr) => {
            const yrVal = yearMap.get(yr)
            return (
              <tr key={yr}>
                <td className="font-semibold text-slate-700 pr-2">{yr}</td>
                {MONTHS.map((_, i) => {
                  const v = map.get(`${yr}-${i + 1}`)
                  return (
                    <td
                      key={i}
                      className={`text-center py-1.5 px-1 rounded ${cellColor(v)}`}
                    >
                      {v !== undefined ? `${v >= 0 ? '+' : ''}${v.toFixed(1)}` : '·'}
                    </td>
                  )
                })}
                <td
                  className={`text-right py-1.5 px-2 rounded font-semibold ${cellColor(yrVal)}`}
                >
                  {yrVal !== undefined ? `${yrVal >= 0 ? '+' : ''}${yrVal.toFixed(1)}%` : '·'}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

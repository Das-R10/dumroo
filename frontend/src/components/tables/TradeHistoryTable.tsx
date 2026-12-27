import React, { useState } from 'react'
import { ChevronDown, ChevronRight } from 'lucide-react'
import type { TradeRecord } from '../../types/api'

export const TradeHistoryTable: React.FC<{ trades: TradeRecord[] }> = ({ trades }) => {
  const [expanded, setExpanded] = useState<number | null>(null)
  const [filter, setFilter] = useState<'ALL' | 'WIN' | 'LOSS'>('ALL')

  const filtered = trades.filter((t) => {
    if (filter === 'WIN') return t.net_pnl > 0
    if (filter === 'LOSS') return t.net_pnl <= 0
    return true
  })

  return (
    <div className="card p-5">
      <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">Trade Ledger ({filtered.length})</h3>
          <p className="text-xs text-slate-500">Click any row to inspect the exact entry decision reasoning</p>
        </div>
        <div className="flex items-center gap-1 bg-slate-100 p-0.5 rounded-lg text-xs">
          {(['ALL', 'WIN', 'LOSS'] as const).map((f) => (
            <button
              key={f}
              onClick={() => setFilter(f)}
              className={`px-2.5 py-1 rounded-md font-medium transition-colors ${
                filter === f ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              {f}
            </button>
          ))}
        </div>
      </div>

      <div className="overflow-x-auto max-h-[420px] overflow-y-auto">
        <table className="w-full text-xs">
          <thead className="sticky top-0 bg-white border-b border-slate-200 text-slate-500 text-[11px]">
            <tr>
              <th className="py-2 text-left font-medium w-6" />
              <th className="py-2 text-left font-medium">#</th>
              <th className="py-2 text-left font-medium">Entry</th>
              <th className="py-2 text-left font-medium">Exit</th>
              <th className="py-2 text-right font-medium">Shares</th>
              <th className="py-2 text-right font-medium">In Fill</th>
              <th className="py-2 text-right font-medium">Out Fill</th>
              <th className="py-2 text-right font-medium">Costs</th>
              <th className="py-2 text-right font-medium">Net PnL</th>
              <th className="py-2 text-right font-medium">R-Mult</th>
              <th className="py-2 text-left font-medium pl-3">Exit Reason</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 font-mono tabular-nums">
            {filtered.length === 0 ? (
              <tr>
                <td colSpan={11} className="py-6 text-center font-sans text-slate-400">
                  No closed trades match filter.
                </td>
              </tr>
            ) : (
              filtered.map((t) => {
                const isOpen = expanded === t.trade_id
                const isWin = t.net_pnl > 0
                return (
                  <React.Fragment key={t.trade_id}>
                    <tr
                      onClick={() => setExpanded(isOpen ? null : t.trade_id)}
                      className="hover:bg-slate-50 cursor-pointer transition-colors"
                    >
                      <td className="py-2 text-slate-400">
                        {isOpen ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
                      </td>
                      <td className="py-2 text-slate-500">{t.trade_id}</td>
                      <td className="py-2 text-slate-800">{t.entry_date}</td>
                      <td className="py-2 text-slate-800">{t.exit_date}</td>
                      <td className="py-2 text-right">{t.shares}</td>
                      <td className="py-2 text-right">${t.entry_fill_price.toFixed(2)}</td>
                      <td className="py-2 text-right">${t.exit_fill_price.toFixed(2)}</td>
                      <td className="py-2 text-right text-slate-500">${t.total_cost.toFixed(2)}</td>
                      <td className={`py-2 text-right font-semibold ${isWin ? 'text-emerald-700' : 'text-rose-700'}`}>
                        {isWin ? '+' : ''}${t.net_pnl.toFixed(2)}
                      </td>
                      <td className={`py-2 text-right ${t.r_multiple >= 0 ? 'text-emerald-700' : 'text-rose-700'}`}>
                        {t.r_multiple >= 0 ? '+' : ''}
                        {t.r_multiple.toFixed(2)}R
                      </td>
                      <td className="py-2 pl-3 font-sans">
                        <span className="text-[11px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-700">
                          {t.exit_reason}
                        </span>
                      </td>
                    </tr>
                    {isOpen && (
                      <tr className="bg-slate-50/80">
                        <td colSpan={11} className="px-6 py-3 font-sans text-xs text-slate-700 space-y-1">
                          <div>
                            <span className="font-semibold text-slate-900">Entry rationale:</span> {t.entry_reason}
                          </div>
                          <div className="text-[11px] text-slate-500 font-mono">
                            Hold: {t.hold_days}d · Return: {t.return_pct >= 0 ? '+' : ''}
                            {t.return_pct.toFixed(2)}% · Sizing cap: {t.binding_cap} · Comm/fees: ${t.commission_and_fees.toFixed(2)} · Slippage: ${t.slippage_cost.toFixed(2)}
                          </div>
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                )
              })
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}

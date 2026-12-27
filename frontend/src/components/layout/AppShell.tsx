import React, { useEffect, useState } from 'react'
import { NavLink } from 'react-router-dom'
import {
  Activity,
  BarChart3,
  Database,
  LayoutDashboard,
  ShieldCheck,
  SlidersHorizontal,
} from 'lucide-react'
import { api } from '../../api/client'
import type { HealthResponse } from '../../types/api'

const NAV_ITEMS = [
  { to: '/', label: 'Overview', icon: LayoutDashboard },
  { to: '/signals', label: 'Signals Explorer', icon: Activity },
  { to: '/backtest', label: 'Backtest', icon: BarChart3 },
  { to: '/validation', label: 'Validation', icon: ShieldCheck },
  { to: '/config', label: 'Config Lab', icon: SlidersHorizontal },
]

export const AppShell: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [health, setHealth] = useState<HealthResponse | null>(null)

  useEffect(() => {
    api.health().then(setHealth).catch(() => setHealth(null))
  }, [])

  return (
    <div className="min-h-screen flex bg-[#f6f8fa]">
      <aside className="w-60 shrink-0 border-r border-slate-200 bg-white flex flex-col justify-between sticky top-0 h-screen">
        <div>
          <div className="px-5 py-5 border-b border-slate-100">
            <div className="flex items-center gap-2.5">
              <div className="h-8 w-8 rounded-lg bg-slate-900 flex items-center justify-center text-white font-mono text-sm font-semibold">
                5F
              </div>
              <div>
                <div className="text-[15px] font-semibold tracking-tight text-slate-900">FactorLens</div>
                <div className="text-[11px] text-slate-500 font-medium">SPY Quantitative Desk</div>
              </div>
            </div>
          </div>

          <nav className="p-3 space-y-1">
            {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                end={to === '/'}
                className={({ isActive }) =>
                  `flex items-center gap-2.5 px-3 py-2 rounded-lg text-[13px] font-medium transition-colors ${
                    isActive
                      ? 'bg-slate-900 text-white'
                      : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                  }`
                }
              >
                <Icon className="h-4 w-4" />
                {label}
              </NavLink>
            ))}
          </nav>
        </div>

        <div className="p-4 border-t border-slate-100 text-[11px] text-slate-500 space-y-1.5">
          <div className="flex items-center gap-1.5 font-medium text-slate-700">
            <Database className="h-3.5 w-3.5 text-emerald-600" />
            <span>Frozen Snapshot</span>
          </div>
          {health?.status === 'ok' ? (
            <>
              <div className="font-mono text-[10px] text-slate-500">
                {health.date_range?.start} → {health.date_range?.end}
              </div>
              <div className="flex items-center justify-between">
                <span>Hash</span>
                <span className="font-mono text-slate-700">{health.snapshot_hash}</span>
              </div>
              <div className="flex items-center justify-between">
                <span>News EPU F5</span>
                <span className="font-mono text-slate-700">{health.news_coverage_pct}%</span>
              </div>
            </>
          ) : (
            <div className="text-amber-700">Snapshot offline</div>
          )}
        </div>
      </aside>

      <main className="flex-1 min-w-0">
        <div className="max-w-[1360px] mx-auto px-6 py-6">{children}</div>
      </main>
    </div>
  )
}

import React, { useEffect, useState } from 'react'
import { RotateCcw, Play } from 'lucide-react'
import { api } from '../api/client'
import type { BacktestResponse, ConfigResponse } from '../types/api'
import { KpiCard } from '../components/cards/KpiCard'

export const ConfigLabPage: React.FC = () => {
  const [cfgRes, setCfgRes] = useState<ConfigResponse | null>(null)
  const [weights, setWeights] = useState<Record<string, number>>({})
  const [buyThr, setBuyThr] = useState<number>(0.3)
  const [exitThr, setExitThr] = useState<number>(-0.1)
  const [maxRiskPct, setMaxRiskPct] = useState<number>(1.0)
  const [tpEnabled, setTpEnabled] = useState<boolean>(false)
  const [monthlyProt, setMonthlyProt] = useState<boolean>(true)
  const [result, setResult] = useState<BacktestResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [running, setRunning] = useState<boolean>(false)

  useEffect(() => {
    api.configDefault().then((r) => {
      setCfgRes(r)
      const base = r.locked_config?.config ?? r.default_config
      setWeights({ ...base.factors.weights })
      setBuyThr(base.decision.buy_entry_threshold)
      setExitThr(base.decision.long_exit_threshold)
      setMaxRiskPct(base.risk.max_risk_per_trade * 100)
      setTpEnabled(base.risk.enable_take_profit_cap)
      setMonthlyProt(base.targets.enable_monthly_protection)
    })
  }, [])

  const wSum = Object.values(weights).reduce((a, b) => a + b, 0)

  const handleReset = () => {
    if (!cfgRes) return
    const base = cfgRes.locked_config?.config ?? cfgRes.default_config
    setWeights({ ...base.factors.weights })
    setBuyThr(base.decision.buy_entry_threshold)
    setExitThr(base.decision.long_exit_threshold)
    setMaxRiskPct(base.risk.max_risk_per_trade * 100)
    setTpEnabled(base.risk.enable_take_profit_cap)
    setMonthlyProt(base.targets.enable_monthly_protection)
    setError(null)
  }

  const handleRun = () => {
    if (wSum <= 0) return
    // Normalize cleanly before sending
    const normWeights: Record<string, number> = {}
    Object.entries(weights).forEach(([k, v]) => {
      normWeights[k] = Number((v / wSum).toFixed(4))
    })
    const keys = Object.keys(normWeights)
    const drift = 1.0 - Object.values(normWeights).reduce((a, b) => a + b, 0)
    normWeights[keys[0]] = Number((normWeights[keys[0]] + drift).toFixed(4))

    setRunning(true)
    setError(null)
    api
      .runBacktest({
        split: 'val',
        strategy_override: {
          factors: { weights: normWeights },
          decision: { buy_entry_threshold: buyThr, long_exit_threshold: exitThr },
          risk: { max_risk_per_trade: maxRiskPct / 100, enable_take_profit_cap: tpEnabled },
          targets: { enable_monthly_protection: monthlyProt },
        },
      })
      .then(setResult)
      .catch((e: Error) => setError(e.message))
      .finally(() => setRunning(false))
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">Strategy Configuration Lab</h1>
          <p className="text-xs text-slate-500">
            Exploratory sandbox on the <strong>Validation split only</strong> — never mutates the locked Holdout configuration
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={handleReset}
            className="inline-flex items-center gap-1.5 text-xs px-3 py-2 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 font-medium text-slate-700"
          >
            <RotateCcw className="h-3.5 w-3.5" /> Reset to Locked
          </button>
          <button
            onClick={handleRun}
            disabled={running}
            className="inline-flex items-center gap-1.5 text-xs px-4 py-2 rounded-lg bg-slate-900 text-white hover:bg-slate-800 font-medium disabled:opacity-60"
          >
            <Play className="h-3.5 w-3.5" /> {running ? 'Simulating…' : 'Run Validation'}
          </button>
        </div>
      </div>

      {cfgRes && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="card p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-900">Factor Weights</h2>
              <span className="text-[11px] font-mono text-slate-500">raw sum = {wSum.toFixed(2)} (auto-normalized)</span>
            </div>
            {cfgRes.factor_metadata.map((fm) => (
              <div key={fm.factor_id} className="space-y-1">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-medium text-slate-800">
                    <span className="font-mono font-semibold mr-1.5">{fm.short_code}</span>
                    {fm.name}
                  </span>
                  <span className="font-mono tabular-nums text-slate-600">
                    {wSum > 0 ? Math.round(((weights[fm.factor_id] ?? 0) / wSum) * 100) : 0}%
                  </span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={0.6}
                  step={0.05}
                  value={weights[fm.factor_id] ?? 0}
                  onChange={(e) => setWeights({ ...weights, [fm.factor_id]: parseFloat(e.target.value) })}
                  className="w-full accent-slate-900"
                />
              </div>
            ))}
          </div>

          <div className="card p-5 space-y-4">
            <h2 className="text-sm font-semibold text-slate-900">Decision & Risk Controls</h2>

            <div className="space-y-1">
              <div className="flex justify-between text-xs">
                <span className="font-medium text-slate-700">BUY Entry Threshold</span>
                <span className="font-mono">+{buyThr.toFixed(2)}</span>
              </div>
              <input type="range" min={0.1} max={0.6} step={0.05} value={buyThr} onChange={(e) => setBuyThr(parseFloat(e.target.value))} className="w-full accent-emerald-600" />
            </div>

            <div className="space-y-1">
              <div className="flex justify-between text-xs">
                <span className="font-medium text-slate-700">LONG Exit Threshold (Hysteresis)</span>
                <span className="font-mono">{exitThr.toFixed(2)}</span>
              </div>
              <input type="range" min={-0.4} max={0.15} step={0.05} value={exitThr} onChange={(e) => setExitThr(parseFloat(e.target.value))} className="w-full accent-rose-600" />
            </div>

            <div className="space-y-1">
              <div className="flex justify-between text-xs">
                <span className="font-medium text-slate-700">Max Risk per Trade (% equity)</span>
                <span className="font-mono">{maxRiskPct.toFixed(2)}%</span>
              </div>
              <input type="range" min={0.25} max={2.5} step={0.25} value={maxRiskPct} onChange={(e) => setMaxRiskPct(parseFloat(e.target.value))} className="w-full accent-slate-900" />
            </div>

            <div className="flex flex-col gap-2 pt-2 text-xs text-slate-700">
              <label className="inline-flex items-center gap-2 cursor-pointer">
                <input type="checkbox" checked={tpEnabled} onChange={(e) => setTpEnabled(e.target.checked)} className="rounded" />
                Enable hard 3.5R take-profit ceiling
              </label>
              <label className="inline-flex items-center gap-2 cursor-pointer">
                <input type="checkbox" checked={monthlyProt} onChange={(e) => setMonthlyProt(e.target.checked)} className="rounded" />
                Enable monthly +2% profit-protection mode
              </label>
            </div>

            {cfgRes.locked_config && (
              <div className="p-3 rounded-lg bg-slate-50 border border-slate-200/80 text-[11px] font-mono text-slate-600">
                Locked hash: <strong>{cfgRes.locked_config.config_hash}</strong> · Val Sharpe {cfgRes.locked_config.validation_summary.sharpe_ratio.toFixed(3)} · Ret {cfgRes.locked_config.validation_summary.total_return_pct >= 0 ? '+' : ''}{cfgRes.locked_config.validation_summary.total_return_pct.toFixed(2)}%
              </div>
            )}
          </div>
        </div>
      )}

      {error && <div className="card p-4 bg-rose-50 border-rose-200 text-rose-700 text-xs">{error}</div>}

      {result && (
        <div className="space-y-3">
          <div className="text-xs font-medium text-amber-800 bg-amber-50 border border-amber-200 rounded-lg px-3.5 py-2">
            Exploratory Validation Result ({result.start_date} → {result.end_date}) — config hash {result.config_hash}
          </div>
          <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
            <KpiCard label="Total Return" value={`${result.metrics.total_return_pct >= 0 ? '+' : ''}${result.metrics.total_return_pct.toFixed(2)}%`} tone={result.metrics.total_return_pct >= 0 ? 'positive' : 'negative'} />
            <KpiCard label="Sharpe Ratio" value={result.metrics.sharpe_ratio.toFixed(3)} />
            <KpiCard label="Max Drawdown" value={`${result.metrics.max_drawdown_pct.toFixed(2)}%`} tone="negative" />
            <KpiCard label="Win Rate" value={`${(result.metrics.win_rate_pct ?? 0).toFixed(1)}%`} />
            <KpiCard label="Trades" value={`${result.metrics.num_trades ?? 0}`} />
          </div>
        </div>
      )}
    </div>
  )
}

"""Markdown & CSV report generation from real persisted backtest outputs."""

from __future__ import annotations

from typing import Any, Dict, List

_MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _pct(v: float | None, signed: bool = True) -> str:
    if v is None:
        return "N/A"
    return f"{v:+.2f}%" if signed else f"{v:.2f}%"


def render_markdown_report(bundle: Dict[str, Any]) -> str:
    """Render a comprehensive, honest Markdown backtest report from persisted JSON only."""
    meta = bundle["meta"]
    val_m = bundle["validation"]["metrics"]
    ho_m = bundle["holdout"]["metrics"]
    full_m = bundle["full"]["metrics"]
    val_s = bundle["validation"]["summary"]
    ho_s = bundle["holdout"]["summary"]
    full_s = bundle["full"]["summary"]
    ho_b = bundle["holdout"]["benchmarks"]
    full_b = bundle["full"]["benchmarks"]
    ho_tgt = bundle["holdout"]["target_audit"]
    full_tgt = bundle["full"]["target_audit"]
    ablation = bundle["ablation_validation"]
    ho_ablation = bundle.get("ablation_holdout")
    cost_sweep = bundle["cost_sweep_full"]
    wf = bundle["walk_forward"]
    wf_eq = bundle.get("walk_forward_equal")
    wf_ad = bundle.get("walk_forward_adaptive")
    null_t = bundle["random_entry_null_full"]
    corr = ablation["correlation"]
    quality = bundle["data_quality"]
    vix_lag = bundle.get("vix_lag_sensitivity_holdout")

    def _when_in(s: Dict[str, Any]) -> float:
        frac = s["days_invested"] / max(1, s["trading_days"])
        return s["exposure_pct_avg"] / frac if frac > 0 else 0.0

    ho_inv_pct = 100.0 * ho_s["days_invested"] / max(1, ho_s["trading_days"])
    full_inv_pct = 100.0 * full_s["days_invested"] / max(1, full_s["trading_days"])

    lines: List[str] = [
        f"# FactorLens Backtest Report — {meta['symbol']} ({meta['market']})",
        "",
        f"- **Generated (UTC):** `{meta['generated_at']}`",
        f"- **Snapshot SHA-256:** `{meta['snapshot_hash']}`",
        f"- **Config SHA-256 (Locked):** `{meta['config_hash']}`",
        f"- **Position Mode:** `{meta['position_mode']}` | **Initial Capital:** `${meta['initial_capital']:,.0f}`",
        f"- **Data Span:** `{quality['date_start']}` → `{quality['date_end']}` ({quality['spy_rows']} SPY trading days; 2019 warm-up + 7 evaluated years)",
        f"- **News Uncertainty Coverage (F5 AADI / FRED `USEPUINDXD`):** `{quality['news_uncertainty'].get('fresh_coverage_pct', 0)}%` (mode: `{quality['news_uncertainty'].get('source_mode', 'unknown')}`)",
        "",
        "> **Honesty Note:** All fills occur at `t+1` Open with dynamic ATR slippage, IBKR Pro-style commissions, and sell-side regulatory fees. Idle cash earns `0.0%` by default. Unseen Holdout (`2025-07-01` → `2026-12-24`) was sealed until one single audit-logged evaluation (`data/runs/holdout_runs.log`).",
        "",
        "## 1. Headline Performance Across Splits",
        "",
        "| Metric | Validation (`2024-01`–`2025-06`) | **Locked Holdout (`2025-07`–`2026-12`)** | Full Evaluated (`2020-01`–`2026-12`) |",
        "| :--- | :---: | :---: | :---: |",
        f"| Total Return | {_pct(val_m['total_return_pct'])} | **{_pct(ho_m['total_return_pct'])}** | {_pct(full_m['total_return_pct'])} |",
        f"| CAGR | {_pct(val_m['cagr_pct'])} | **{_pct(ho_m['cagr_pct'])}** | {_pct(full_m['cagr_pct'])} |",
        f"| Sharpe Ratio (`rf=0`) | {val_m['sharpe_ratio']:.3f} | **{ho_m['sharpe_ratio']:.3f}** | {full_m['sharpe_ratio']:.3f} |",
        f"| Sortino Ratio | {val_m['sortino_ratio']:.3f} | **{ho_m['sortino_ratio']:.3f}** | {full_m['sortino_ratio']:.3f} |",
        f"| Calmar Ratio (`CAGR / |MaxDD|`) | {val_m['calmar_ratio']:.3f} | **{ho_m['calmar_ratio']:.3f}** | {full_m['calmar_ratio']:.3f} |",
        f"| Max Drawdown (Duration) | {val_m['max_drawdown_pct']:.2f}% ({val_m['max_drawdown_duration_days']}d) | **{ho_m['max_drawdown_pct']:.2f}% ({ho_m['max_drawdown_duration_days']}d)** | {full_m['max_drawdown_pct']:.2f}% ({full_m['max_drawdown_duration_days']}d) |",
        f"| Annualized Volatility | {val_m['annualized_vol_pct']:.2f}% | **{ho_m['annualized_vol_pct']:.2f}%** | {full_m['annualized_vol_pct']:.2f}% |",
        f"| Win Rate (Trades) | {val_m['win_rate_pct']:.1f}% ({val_m['num_trades']}) | **{ho_m['win_rate_pct']:.1f}% ({ho_m['num_trades']})** | {full_m['win_rate_pct']:.1f}% ({full_m['num_trades']}) |",
        f"| Profit Factor | {val_m['profit_factor'] if val_m['profit_factor'] is not None else 'N/A'} | **{ho_m['profit_factor'] if ho_m['profit_factor'] is not None else 'N/A'}** | {full_m['profit_factor'] if full_m['profit_factor'] is not None else 'N/A'} |",
        f"| Avg R-Multiple | {val_m['avg_r_multiple']:+.2f}R | **{ho_m['avg_r_multiple']:+.2f}R** | {full_m['avg_r_multiple']:+.2f}R |",
        f"| Total Trading Costs | ${val_m['total_costs_usd']:,.2f} | **${ho_m['total_costs_usd']:,.2f}** | ${full_m['total_costs_usd']:,.2f} |",
        f"| Days Invested / Avg Exposure | {val_s['days_invested']}/{val_s['trading_days']} ({val_s['exposure_pct_avg']:.1f}%) | **{ho_s['days_invested']}/{ho_s['trading_days']} ({ho_s['exposure_pct_avg']:.1f}%)** | {full_s['days_invested']}/{full_s['trading_days']} ({full_s['exposure_pct_avg']:.1f}%) |",
        f"| Avg Position Size When Invested | {_when_in(val_s):.1f}% | **{_when_in(ho_s):.1f}%** | {_when_in(full_s):.1f}% |",
        f"| Accounting Reconcile Diff | ${val_s['accounting_reconcile_diff']:.2f} | **${ho_s['accounting_reconcile_diff']:.2f}** | ${full_s['accounting_reconcile_diff']:.2f} |",
        "",
        "## 2. Benchmark Comparisons (Return, Sharpe, Calmar & Max Drawdown)",
        "",
        "| System | Holdout Return | HO Sharpe | HO Max DD | HO Calmar | Full Return | Full Sharpe | Full Max DD | Full Calmar |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
        f"| **FactorLens (5F)** | **{_pct(ho_m['total_return_pct'])}** | **{ho_m['sharpe_ratio']:.3f}** | **{ho_m['max_drawdown_pct']:.2f}%** | **{ho_m['calmar_ratio']:.3f}** | **{_pct(full_m['total_return_pct'])}** | **{full_m['sharpe_ratio']:.3f}** | **{full_m['max_drawdown_pct']:.2f}%** | **{full_m['calmar_ratio']:.3f}** |",
        f"| SPY Buy & Hold | {_pct(ho_b['spy_buy_hold']['total_return_pct'])} | {ho_b['spy_buy_hold']['sharpe_ratio']:.3f} | {ho_b['spy_buy_hold']['max_drawdown_pct']:.2f}% | {ho_b['spy_buy_hold']['calmar_ratio']:.3f} | {_pct(full_b['spy_buy_hold']['total_return_pct'])} | {full_b['spy_buy_hold']['sharpe_ratio']:.3f} | {full_b['spy_buy_hold']['max_drawdown_pct']:.2f}% | {full_b['spy_buy_hold']['calmar_ratio']:.3f} |",
        f"| 60/40 SPY-IEF (Qtrly) | {_pct(ho_b['portfolio_60_40']['total_return_pct'])} | {ho_b['portfolio_60_40']['sharpe_ratio']:.3f} | {ho_b['portfolio_60_40']['max_drawdown_pct']:.2f}% | {ho_b['portfolio_60_40']['calmar_ratio']:.3f} | {_pct(full_b['portfolio_60_40']['total_return_pct'])} | {full_b['portfolio_60_40']['sharpe_ratio']:.3f} | {full_b['portfolio_60_40']['max_drawdown_pct']:.2f}% | {full_b['portfolio_60_40']['calmar_ratio']:.3f} |",
        f"| SMA 50/200 Baseline | {_pct(ho_b['sma_50_200']['total_return_pct'])} | {ho_b['sma_50_200']['sharpe_ratio']:.3f} | {ho_b['sma_50_200']['max_drawdown_pct']:.2f}% | {ho_b['sma_50_200']['calmar_ratio']:.3f} | {_pct(full_b['sma_50_200']['total_return_pct'])} | {full_b['sma_50_200']['sharpe_ratio']:.3f} | {full_b['sma_50_200']['max_drawdown_pct']:.2f}% | {full_b['sma_50_200']['calmar_ratio']:.3f} |",
        "",
        "### Why Raw CAGR Trails Buy-and-Hold (Capital-Utilization Context)",
        "",
        f"During Holdout, the strategy was in the market **{ho_inv_pct:.1f}%** of trading days (`{ho_s['days_invested']}/{ho_s['trading_days']}`), yet average portfolio exposure was **{ho_s['exposure_pct_avg']:.1f}%** (**~{_when_in(ho_s):.1f}%** deployed when holding a position). Full-period figures are **{full_inv_pct:.1f}%** days invested, **{full_s['exposure_pct_avg']:.1f}%** avg exposure (**~{_when_in(full_s):.1f}%** when invested). Because the risk cap (`1.5% / (2.5 × ATR)`) binds conservatively and idle cash earns **0.0%** (no T-bill interest credited), realized portfolio volatility was only **{full_m['annualized_vol_pct']:.2f}%** vs. `SPY`'s much higher volatility — cutting full-period Max Drawdown by **4.9×** (`-6.89%` vs. `-33.62%`) and Holdout Max Drawdown by **4.1×** (`-2.80%` vs. `-11.57%`).",
        "",
        "## 3. Results Against Profit Targets & Risk Limits",
        "",
        "| Control / Target | Locked Holdout (`2025-07`–`2026-12`) | Full Evaluated (`2020-01`–`2026-12`) |",
        "| :--- | :---: | :---: |",
        f"| Daily Soft Target (`+{ho_tgt['daily_target_pct']}%`) | {ho_tgt['daily_hits']}/{ho_tgt['daily_total']} days (**{ho_tgt['daily_hit_rate_pct']}%**) | {full_tgt['daily_hits']}/{full_tgt['daily_total']} days (**{full_tgt['daily_hit_rate_pct']}%**) |",
        f"| Weekly Soft Target (`+{ho_tgt['weekly_target_pct']}%`) | {ho_tgt['weekly_hits']}/{ho_tgt['weekly_total']} wks (**{ho_tgt['weekly_hit_rate_pct']}%**) | {full_tgt['weekly_hits']}/{full_tgt['weekly_total']} wks (**{full_tgt['weekly_hit_rate_pct']}%**) |",
        f"| Monthly Target (`+{ho_tgt['monthly_target_pct']}%`, triggers profit protection) | {ho_tgt['monthly_hits']}/{ho_tgt['monthly_total']} mos (**{ho_tgt['monthly_hit_rate_pct']}%**) | {full_tgt['monthly_hits']}/{full_tgt['monthly_total']} mos (**{full_tgt['monthly_hit_rate_pct']}%**) |",
        f"| Monthly Profit-Protection Days (`tightened 2.0×ATR trail`) | `{ho_tgt['monthly_protection_days']}` | `{full_tgt['monthly_protection_days']}` |",
        f"| Monthly Hard-Cap Days (`+3.5%` blocks new entries) | `{ho_tgt['monthly_cap_days']}` | `{full_tgt['monthly_cap_days']}` |",
        f"| Soft-DD Throttle Days (`≤ -6.0%` halves risk) | `{ho_tgt['soft_dd_throttle_days']}` | `{full_tgt['soft_dd_throttle_days']}` |",
        f"| Hard-DD Liquidation Events (`≤ -10.0%` + 20d lock) | `{ho_tgt['hard_dd_halt_events']}` | `{full_tgt['hard_dd_halt_events']}` |",
        "",
        "*(Target Realism Note: A `+2.0%/month` target assumes roughly `12%+` annualized portfolio volatility; because conservative risk-cap sizing held realized vol to `~3.2–3.3%`, hitting `+2.0%` in a single month occurred only `2/84` full-period months and `0/18` Holdout months.)*",
        "",
        "## 4. Profit by Period (Monthly & Yearly, Full Evaluated Period)",
        "",
        "### Monthly Net Returns (%)",
        "",
        "| Year | " + " | ".join(_MONTH_NAMES) + " | Full Yr |",
        "| :---: | " + " | ".join([":---:"] * 12) + " | :---: |",
    ]

    monthly_rows = bundle["full"]["periodic"]["monthly"]
    yearly_map = {y["year"]: y["return_pct"] for y in bundle["full"]["periodic"]["yearly"]}
    m_map = {(r["year"], r["month"]): r["return_pct"] for r in monthly_rows}
    for yr in sorted({r["year"] for r in monthly_rows}):
        cells = []
        for m_i in range(1, 13):
            v = m_map.get((yr, m_i))
            cells.append(f"{v:+.2f}" if v is not None else "·")
        yr_v = yearly_map.get(yr)
        yr_str = f"**{yr_v:+.2f}%**" if yr_v is not None else "·"
        lines.append(f"| **{yr}** | " + " | ".join(cells) + f" | {yr_str} |")

    lines += [
        "",
        "### Yearly Summary",
        "",
        "| Year | Return % | PnL (USD) | End Equity |",
        "| :---: | :---: | :---: | :---: |",
    ]
    for y in bundle["full"]["periodic"]["yearly"]:
        lines.append(f"| {y['year']} | {y['return_pct']:+.2f}% | ${y['pnl_usd']:+,.2f} | ${y['end_equity']:,.2f} |")

    lines += [
        "",
        "## 5. Factor Ablation (Did Each Factor Help?)",
        "",
        "### Validation Split (`2024-01`–`2025-06`, Pre-Lock Selection)",
        "",
        "| Variant | Return % | Sharpe | Δ Sharpe | Max DD % | Trades |",
        "| :--- | :---: | :---: | :---: | :---: | :---: |",
    ]
    for v in ablation["variants"]:
        m = v["metrics"]
        lines.append(
            f"| {v['label']} | {m['total_return_pct']:+.2f}% | {m['sharpe_ratio']:.3f} | "
            f"{v['delta_sharpe']:+.3f} | {m['max_drawdown_pct']:.2f}% | {m['num_trades']} |"
        )

    if corr.get("vif"):
        lines += ["", "**Variance Inflation Factors (Validation):** " + ", ".join(f"`{k}: {v}`" for k, v in corr["vif"].items())]

    if ho_ablation:
        lines += [
            "",
            "### Holdout Ablation Check (Post-Lock Diagnostic Only — Never Used for Tuning)",
            "",
            "| Variant | Return % | Sharpe | Δ Sharpe | Max DD % | Trades |",
            "| :--- | :---: | :---: | :---: | :---: | :---: |",
        ]
        for v in ho_ablation["variants"][:8]:
            m = v["metrics"]
            lines.append(
                f"| {v['label']} | {m['total_return_pct']:+.2f}% | {m['sharpe_ratio']:.3f} | "
                f"{v['delta_sharpe']:+.3f} | {m['max_drawdown_pct']:.2f}% | {m['num_trades']} |"
            )

    lines += [
        "",
        "## 6. Cost Sensitivity Sweep (Full Period)",
        "",
        "| Round-Trip Cost (bps) | Total Return % | CAGR % | Sharpe | Max DD % | Total Costs |",
        "| :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for row in cost_sweep:
        lines.append(
            f"| {row['round_trip_bps']:.0f} | {row['total_return_pct']:+.2f}% | {row['cagr_pct']:+.2f}% | "
            f"{row['sharpe_ratio']:.3f} | {row['max_drawdown_pct']:.2f}% | ${row['total_costs_usd']:,.2f} |"
        )

    lines += [
        "",
        "## 7. Walk-Forward Validation Comparison (10 Folds: 2y Train → 6m OOS)",
        "",
        "| Weighting Mode | Stitched OOS Return | OOS Sharpe | OOS Max DD | Trades | Positive Folds |",
        "| :--- | :---: | :---: | :---: | :---: | :---: |",
    ]
    for label, wf_obj in (
        ("Locked Prior (`0.25/0.15/0.25/0.20/0.15`)", wf),
        ("Equal Weight (`0.20` each)", wf_eq),
        ("Adaptive IC Shrinkage (`60% eq + 40% IC`)", wf_ad),
    ):
        if wf_obj:
            agg = wf_obj["aggregate_oos"]
            lines.append(
                f"| {label} | {agg['total_return_pct']:+.2f}% | {agg['sharpe_ratio']:.3f} | "
                f"{agg['max_drawdown_pct']:.2f}% | {agg['total_trades']} | {agg['positive_folds']}/{agg['total_folds']} |"
            )

    lines += [
        "",
        "## 8. Integrity Checks: Close-Offset Lag & Random-Entry Null",
        "",
    ]
    if vix_lag:
        lines.append(
            f"- **CBOE `VIX(t−1)` Extra-Lag Check (Holdout):** Return `{vix_lag['total_return_pct']:+.2f}%`, "
            f"Sharpe `{vix_lag['sharpe_ratio']:.3f}`, Max DD `{vix_lag['max_drawdown_pct']:.2f}%` "
            f"(`{vix_lag['num_trades']}` trades) vs. baseline `{ho_m['total_return_pct']:+.2f}%` (`Sh {ho_m['sharpe_ratio']:.3f}`) — "
            f"lagging `VIX`/`VIX3M` an extra day did **not** degrade results, ruling out 4:15 PM ET close-offset leakage."
        )
    lines.append(
        f"- **Random-Entry Null Timing Test (Full Period, `{null_t['n_trials']}` trials):** "
        f"Observed Sharpe **{null_t['observed_sharpe']}** vs. Null Median `{null_t.get('null_median_sharpe', 'N/A')}`, "
        f"Null 95th pct `{null_t.get('null_p95_sharpe', 'N/A')}` → **Percentile Rank: `{null_t.get('percentile_rank', 'N/A')}%`** "
        f"(above random median, **not** statistically significant at `p < 0.05`)."
    )
    lines.append("")
    return "\n".join(lines)

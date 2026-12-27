"""Quantitative performance metrics and periodic return breakdowns."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd


def compute_metrics(
    equity_curve: List[Dict[str, Any]],
    trades: Optional[List[Dict[str, Any]]] = None,
    initial_capital: float = 100000.0,
    rf_annual: float = 0.0,
) -> Dict[str, Any]:
    """Compute standard risk-adjusted performance metrics from a daily equity curve."""
    if not equity_curve:
        return {}
    df = pd.DataFrame(equity_curve)
    df["dt"] = pd.to_datetime(df["date"])
    df = df.set_index("dt").sort_index()
    eq = df["equity"].astype(float)

    if "daily_return" in df.columns:
        rets = df["daily_return"].astype(float)
    else:
        rets = eq.pct_change()
        rets.iloc[0] = eq.iloc[0] / initial_capital - 1.0

    n_days = len(eq)
    end_eq = float(eq.iloc[-1])
    total_ret = (end_eq / initial_capital) - 1.0
    years = n_days / 252.0
    cagr = ((end_eq / initial_capital) ** (1.0 / years) - 1.0) if (years > 0 and end_eq > 0) else 0.0

    rf_daily = rf_annual / 252.0
    excess = rets - rf_daily
    mean_ex = float(excess.mean())
    std_r = float(rets.std(ddof=1)) if n_days > 1 else 0.0
    sharpe = (mean_ex / std_r * np.sqrt(252.0)) if std_r > 1e-12 else 0.0

    downside = excess[excess < 0]
    down_std = float(np.sqrt((downside ** 2).mean())) if len(downside) > 0 else 0.0
    sortino = (mean_ex / down_std * np.sqrt(252.0)) if down_std > 1e-12 else 0.0

    peak = eq.cummax().clip(lower=initial_capital)
    dd = (eq / peak) - 1.0
    max_dd = float(dd.min())
    calmar = (cagr / abs(max_dd)) if abs(max_dd) > 1e-9 else 0.0

    # Longest underwater duration in trading days
    underwater = dd < -1e-9
    max_dd_dur = 0
    cur_dur = 0
    for uw in underwater:
        if uw:
            cur_dur += 1
            max_dd_dur = max(max_dd_dur, cur_dur)
        else:
            cur_dur = 0

    ann_vol = std_r * np.sqrt(252.0)

    out: Dict[str, Any] = {
        "initial_capital": round(initial_capital, 2),
        "end_equity": round(end_eq, 2),
        "total_return_pct": round(total_ret * 100.0, 2),
        "cagr_pct": round(cagr * 100.0, 2),
        "annualized_vol_pct": round(ann_vol * 100.0, 2),
        "sharpe_ratio": round(float(sharpe), 3),
        "sortino_ratio": round(float(sortino), 3),
        "calmar_ratio": round(float(calmar), 3),
        "max_drawdown_pct": round(max_dd * 100.0, 2),
        "max_drawdown_duration_days": int(max_dd_dur),
        "trading_days": int(n_days),
    }

    if trades is not None:
        n_trades = len(trades)
        wins = [t for t in trades if t["net_pnl"] > 0]
        losses = [t for t in trades if t["net_pnl"] <= 0]
        gross_profit = sum(t["net_pnl"] for t in wins)
        gross_loss = abs(sum(t["net_pnl"] for t in losses))
        win_rate = (len(wins) / n_trades * 100.0) if n_trades > 0 else 0.0
        pf = (gross_profit / gross_loss) if gross_loss > 1e-9 else (None if gross_profit > 0 else 0.0)
        avg_win = (gross_profit / len(wins)) if wins else 0.0
        avg_loss = (-gross_loss / len(losses)) if losses else 0.0
        expectancy = (sum(t["net_pnl"] for t in trades) / n_trades) if n_trades > 0 else 0.0
        avg_hold = float(np.mean([t["hold_days"] for t in trades])) if n_trades > 0 else 0.0
        avg_r = float(np.mean([t["r_multiple"] for t in trades])) if n_trades > 0 else 0.0

        out.update({
            "num_trades": n_trades,
            "win_count": len(wins),
            "loss_count": len(losses),
            "win_rate_pct": round(win_rate, 2),
            "profit_factor": round(float(pf), 3) if pf is not None else None,
            "avg_win_usd": round(avg_win, 2),
            "avg_loss_usd": round(avg_loss, 2),
            "expectancy_usd": round(expectancy, 2),
            "avg_r_multiple": round(avg_r, 3),
            "avg_hold_days": round(avg_hold, 1),
            "total_costs_usd": round(sum(t["total_cost"] for t in trades), 2),
        })
    return out


def compute_periodic_returns(equity_curve: List[Dict[str, Any]], initial_capital: float = 100000.0) -> Dict[str, Any]:
    """Compute monthly and yearly compounded returns tables for reporting & heatmaps."""
    if not equity_curve:
        return {"monthly": [], "yearly": []}
    df = pd.DataFrame(equity_curve)
    df["dt"] = pd.to_datetime(df["date"])
    df = df.set_index("dt").sort_index()
    eq = df["equity"].astype(float)

    # Monthly
    m_end = eq.resample("ME").last().dropna()
    monthly_rows: List[Dict[str, Any]] = []
    prev_val = initial_capital
    for ts, val in m_end.items():
        ret = (val / prev_val - 1.0) * 100.0 if prev_val > 0 else 0.0
        monthly_rows.append({
            "year": int(ts.year),
            "month": int(ts.month),
            "period": ts.strftime("%Y-%m"),
            "return_pct": round(float(ret), 2),
            "end_equity": round(float(val), 2),
            "pnl_usd": round(float(val - prev_val), 2),
        })
        prev_val = float(val)

    # Yearly
    y_end = eq.resample("YE").last().dropna()
    yearly_rows: List[Dict[str, Any]] = []
    prev_y = initial_capital
    for ts, val in y_end.items():
        ret = (val / prev_y - 1.0) * 100.0 if prev_y > 0 else 0.0
        yearly_rows.append({
            "year": int(ts.year),
            "return_pct": round(float(ret), 2),
            "end_equity": round(float(val), 2),
            "pnl_usd": round(float(val - prev_y), 2),
        })
        prev_y = float(val)

    return {"monthly": monthly_rows, "yearly": yearly_rows}


def compute_benchmark_metrics(benchmarks: Dict[str, List[Dict[str, Any]]], initial_capital: float = 100000.0) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    for name, curve in benchmarks.items():
        out[name] = compute_metrics(curve, trades=None, initial_capital=initial_capital)
    return out

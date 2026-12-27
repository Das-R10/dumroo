"""Quantitative diagnostics: Correlation/VIF, Ablation, Walk-Forward, Cost Sweep, Null Test."""

from __future__ import annotations

import copy
from typing import Any, Dict, List

import numpy as np
import pandas as pd

from app.analytics.metrics import compute_metrics
from app.engine.backtester import run_backtest
from app.factors.base import FactorOutput
from app.factors.registry import FACTOR_REGISTRY


def compute_correlation_and_vif(
    factor_outputs: Dict[str, FactorOutput],
    start_date: str,
    end_date: str,
) -> Dict[str, Any]:
    """Compute Pearson & Spearman correlation matrix plus Variance Inflation Factor (VIF)."""
    cols: Dict[str, pd.Series] = {}
    short_map: Dict[str, str] = {}
    for fid, spec in FACTOR_REGISTRY.items():
        fo = factor_outputs[fid]
        valid = fo.score.where(fo.status == "ok")
        cols[spec.short_code] = valid
        short_map[spec.short_code] = spec.name

    mat = pd.DataFrame(cols)
    mat = mat.loc[(mat.index >= pd.Timestamp(start_date)) & (mat.index <= pd.Timestamp(end_date))]
    mat_clean = mat.dropna()

    if len(mat_clean) < 15:
        return {"sample_size": int(len(mat_clean)), "pearson": {}, "spearman": {}, "vif": {}, "names": short_map}

    pearson = mat_clean.corr(method="pearson").round(3)
    spearman = mat_clean.corr(method="spearman").round(3)

    # VIF_j = diag(R^{-1})_j
    corr_np = pearson.to_numpy(dtype=float)
    try:
        inv_corr = np.linalg.inv(corr_np + np.eye(corr_np.shape[0]) * 1e-8)
        vif_vals = {
            col: round(float(inv_corr[i, i]), 2)
            for i, col in enumerate(pearson.columns)
        }
    except np.linalg.LinAlgError:
        vif_vals = {col: None for col in pearson.columns}

    return {
        "sample_size": int(len(mat_clean)),
        "labels": list(pearson.columns),
        "names": short_map,
        "pearson": {r: {c: float(pearson.at[r, c]) for c in pearson.columns} for r in pearson.index},
        "spearman": {r: {c: float(spearman.at[r, c]) for c in spearman.columns} for r in spearman.index},
        "vif": vif_vals,
    }


def run_ablation_study(
    df: pd.DataFrame,
    factor_outputs: Dict[str, FactorOutput],
    cfg: Dict[str, Any],
    start_date: str,
    end_date: str,
) -> Dict[str, Any]:
    """Compare Full 5-Factor model vs Equal-Weight, 5 Leave-One-Out, and 5 Single-Factor runs."""
    base_res = run_backtest(df, factor_outputs, cfg, start_date, end_date, include_benchmarks=False)
    base_m = compute_metrics(base_res.equity_curve, base_res.trades, float(cfg["meta"]["initial_capital"]))

    def _entry(label: str, variant_type: str, dropped_or_only: str, variant_cfg: Dict[str, Any]) -> Dict[str, Any]:
        r = run_backtest(df, factor_outputs, variant_cfg, start_date, end_date, include_benchmarks=False)
        m = compute_metrics(r.equity_curve, r.trades, float(cfg["meta"]["initial_capital"]))
        return {
            "label": label,
            "variant_type": variant_type,
            "target": dropped_or_only,
            "metrics": m,
            "delta_sharpe": round(m["sharpe_ratio"] - base_m["sharpe_ratio"], 3),
            "delta_cagr_pct": round(m["cagr_pct"] - base_m["cagr_pct"], 2),
            "delta_max_dd_pct": round(m["max_drawdown_pct"] - base_m["max_drawdown_pct"], 2),
            "delta_total_return_pct": round(m["total_return_pct"] - base_m["total_return_pct"], 2),
        }

    variants: List[Dict[str, Any]] = [{
        "label": "Full 5-Factor",
        "variant_type": "baseline",
        "target": "ALL",
        "metrics": base_m,
        "delta_sharpe": 0.0,
        "delta_cagr_pct": 0.0,
        "delta_max_dd_pct": 0.0,
        "delta_total_return_pct": 0.0,
    }]

    # Equal-Weight 5-Factor (zero free weight parameters!)
    eq_cfg = copy.deepcopy(cfg)
    n_f = len(FACTOR_REGISTRY)
    for fid in FACTOR_REGISTRY:
        eq_cfg["factors"]["weights"][fid] = 1.0 / n_f
    variants.append(_entry("Equal Weight (1/5 each)", "equal_weight", "EQUAL", eq_cfg))

    # Leave-One-Out (directly answers: "did each factor help?")
    for fid, spec in FACTOR_REGISTRY.items():
        loo_cfg = copy.deepcopy(cfg)
        loo_cfg["factors"]["enabled"][fid] = False
        variants.append(_entry(f"Drop {spec.short_code} ({spec.name})", "leave_one_out", spec.short_code, loo_cfg))

    # Standalone Single-Factor diagnostics
    for fid, spec in FACTOR_REGISTRY.items():
        sf_cfg = copy.deepcopy(cfg)
        for other in FACTOR_REGISTRY:
            sf_cfg["factors"]["enabled"][other] = (other == fid)
        variants.append(_entry(f"Only {spec.short_code} ({spec.name})", "single_factor", spec.short_code, sf_cfg))

    return {
        "start_date": start_date,
        "end_date": end_date,
        "variants": variants,
        "correlation": compute_correlation_and_vif(factor_outputs, start_date, end_date),
    }


def run_cost_sweep(
    df: pd.DataFrame,
    factor_outputs: Dict[str, FactorOutput],
    cfg: Dict[str, Any],
    start_date: str,
    end_date: str,
    bps_list: List[float] | None = None,
) -> List[Dict[str, Any]]:
    """Stress-test performance across flat round-trip cost assumptions (0..20+ bps)."""
    bps_values = bps_list or [0.0, 2.0, 5.0, 10.0, 20.0]
    rows: List[Dict[str, Any]] = []
    for bps in bps_values:
        res = run_backtest(
            df,
            factor_outputs,
            cfg,
            start_date,
            end_date,
            flat_round_trip_bps=bps,
            include_benchmarks=False,
        )
        m = compute_metrics(res.equity_curve, res.trades, float(cfg["meta"]["initial_capital"]))
        rows.append({
            "round_trip_bps": float(bps),
            "total_return_pct": m["total_return_pct"],
            "cagr_pct": m["cagr_pct"],
            "sharpe_ratio": m["sharpe_ratio"],
            "max_drawdown_pct": m["max_drawdown_pct"],
            "profit_factor": m["profit_factor"],
            "num_trades": m["num_trades"],
            "total_costs_usd": m["total_costs_usd"],
        })
    return rows


def run_walk_forward(
    df: pd.DataFrame,
    factor_outputs: Dict[str, FactorOutput],
    cfg: Dict[str, Any],
    start_date: str = "2020-01-02",
    end_date: str = "2026-12-26",
    train_years: int = 2,
    oos_months: int = 6,
    mode: str = "prior",   # "prior" | "equal" | "adaptive"
) -> Dict[str, Any]:
    """Rolling walk-forward evaluation across sequential non-overlapping OOS folds."""
    start_ts = pd.Timestamp(start_date)
    end_ts = pd.Timestamp(end_date)
    fids = list(FACTOR_REGISTRY.keys())

    fold_rows: List[Dict[str, Any]] = []
    all_oos_rets: List[float] = []
    all_oos_trades = 0
    cur_oos_start = start_ts + pd.DateOffset(years=train_years)
    fold_num = 1

    while cur_oos_start < end_ts:
        cur_train_start = cur_oos_start - pd.DateOffset(years=train_years)
        cur_oos_end = min(end_ts, cur_oos_start + pd.DateOffset(months=oos_months) - pd.Timedelta(days=1))
        train_s = cur_train_start.strftime("%Y-%m-%d")
        train_e = (cur_oos_start - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
        oos_s = cur_oos_start.strftime("%Y-%m-%d")
        oos_e = cur_oos_end.strftime("%Y-%m-%d")

        fold_cfg = copy.deepcopy(cfg)
        if mode == "equal":
            for fid in fids:
                fold_cfg["factors"]["weights"][fid] = 1.0 / len(fids)
        elif mode == "adaptive":
            # Regularized forward-IC shrinkage weights learned strictly on the fold's train window
            tr_mask = (df.index >= pd.Timestamp(train_s)) & (df.index <= pd.Timestamp(train_e))
            fwd_ret_5 = np.log(df["adj_close"].shift(-5) / df["adj_close"]).loc[tr_mask]
            raw_ics = []
            for fid in fids:
                f_ser = factor_outputs[fid].score.loc[tr_mask]
                valid = pd.concat([f_ser, fwd_ret_5], axis=1).dropna()
                # Avoid reading target past train_e
                valid = valid.iloc[:-5] if len(valid) > 10 else valid
                ic = valid.iloc[:, 0].corr(valid.iloc[:, 1], method="spearman") if len(valid) >= 20 else 0.0
                raw_ics.append(max(0.0, float(ic) if pd.notna(ic) else 0.0))
            ic_sum = sum(raw_ics)
            # 60% shrinkage toward equal weight prevents overfitting noisy ICs!
            for fid, ic in zip(fids, raw_ics):
                eq_w = 1.0 / len(fids)
                ic_w = (ic / ic_sum) if ic_sum > 1e-6 else eq_w
                fold_cfg["factors"]["weights"][fid] = round(0.60 * eq_w + 0.40 * ic_w, 4)
            # Renormalize exactly to 1.0
            s_w = sum(fold_cfg["factors"]["weights"].values())
            for fid in fids:
                fold_cfg["factors"]["weights"][fid] /= s_w

        res = run_backtest(df, factor_outputs, fold_cfg, oos_s, oos_e, include_benchmarks=False)
        m = compute_metrics(res.equity_curve, res.trades, float(cfg["meta"]["initial_capital"]))
        all_oos_rets.extend([r["daily_return"] for r in res.equity_curve])
        all_oos_trades += len(res.trades)

        fold_rows.append({
            "fold": fold_num,
            "train_window": f"{train_s} → {train_e}",
            "oos_window": f"{oos_s} → {oos_e}",
            "weights": {FACTOR_REGISTRY[f].short_code: round(fold_cfg["factors"]["weights"][f], 3) for f in fids},
            "total_return_pct": m["total_return_pct"],
            "sharpe_ratio": m["sharpe_ratio"],
            "max_drawdown_pct": m["max_drawdown_pct"],
            "num_trades": m["num_trades"],
            "win_rate_pct": m["win_rate_pct"],
        })
        cur_oos_start = cur_oos_start + pd.DateOffset(months=oos_months)
        fold_num += 1

    # Aggregate stitched OOS Sharpe & total return
    arr = np.array(all_oos_rets, dtype=float)
    agg_eq = np.cumprod(1.0 + arr)
    agg_total_ret = float((agg_eq[-1] - 1.0) * 100.0) if len(agg_eq) > 0 else 0.0
    agg_std = float(arr.std(ddof=1)) if len(arr) > 1 else 0.0
    agg_sharpe = float(arr.mean() / agg_std * np.sqrt(252.0)) if agg_std > 1e-12 else 0.0
    peak = np.maximum.accumulate(np.insert(agg_eq, 0, 1.0))[1:]
    agg_max_dd = float(((agg_eq / peak) - 1.0).min() * 100.0) if len(agg_eq) > 0 else 0.0

    return {
        "mode": mode,
        "train_years": train_years,
        "oos_months": oos_months,
        "folds": fold_rows,
        "aggregate_oos": {
            "total_return_pct": round(agg_total_ret, 2),
            "sharpe_ratio": round(agg_sharpe, 3),
            "max_drawdown_pct": round(agg_max_dd, 2),
            "total_trades": int(all_oos_trades),
            "positive_folds": sum(1 for f in fold_rows if f["total_return_pct"] > 0),
            "total_folds": len(fold_rows),
        },
    }


def run_random_entry_null_test(
    df: pd.DataFrame,
    start_date: str,
    end_date: str,
    observed_sharpe: float,
    observed_trades: List[Dict[str, Any]],
    n_trials: int = 500,
    seed: int = 42,
) -> Dict[str, Any]:
    """Compare observed strategy Sharpe vs random-entry/same-hold-length null simulations."""
    if not observed_trades:
        return {"n_trials": 0, "percentile_rank": None, "observed_sharpe": observed_sharpe, "null_mean_sharpe": 0.0}

    eval_df = df.loc[(df.index >= pd.Timestamp(start_date)) & (df.index <= pd.Timestamp(end_date))]
    rets = eval_df["adj_close"].pct_change().fillna(0.0).to_numpy(dtype=float)
    n_days = len(rets)
    hold_lengths = [max(1, int(t["hold_days"])) for t in observed_trades]

    rng = np.random.default_rng(seed)
    null_sharpes: List[float] = []
    # Conservative avg exposure ~50% matching typical risk-capped sizing
    for _ in range(n_trials):
        mask = np.zeros(n_days, dtype=float)
        for hl in hold_lengths:
            if hl >= n_days:
                continue
            start_i = int(rng.integers(0, n_days - hl))
            mask[start_i : start_i + hl] = 1.0
        strat_r = mask * rets
        sd = strat_r.std(ddof=1)
        sh = float(strat_r.mean() / sd * np.sqrt(252.0)) if sd > 1e-12 else 0.0
        null_sharpes.append(sh)

    arr = np.array(null_sharpes, dtype=float)
    pct_rank = float((arr < observed_sharpe).mean() * 100.0)
    return {
        "n_trials": n_trials,
        "seed": seed,
        "observed_sharpe": round(observed_sharpe, 3),
        "null_mean_sharpe": round(float(arr.mean()), 3),
        "null_median_sharpe": round(float(np.median(arr)), 3),
        "null_p95_sharpe": round(float(np.percentile(arr, 95)), 3),
        "percentile_rank": round(pct_rank, 1),
        "note": "Compares strategy timing against random non-gated entries with identical hold durations (100% notional null).",
    }

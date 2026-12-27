"""Backtest, ablation, walk-forward, cost sweep, and config endpoints."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException

from app.analytics.diagnostics import (
    run_ablation_study,
    run_cost_sweep,
    run_random_entry_null_test,
    run_walk_forward,
)
from app.analytics.metrics import (
    compute_benchmark_metrics,
    compute_metrics,
    compute_periodic_returns,
)
from app.api.state import sanitize_json, workspace_state
from app.config_loader import (
    DATA_RUNS_DIR,
    HOLDOUT_LOG_PATH,
    canonical_hash,
    deep_merge,
    load_default_config,
    load_locked_config,
    validate_config,
)
from app.engine.backtester import run_backtest
from app.factors.registry import compute_all_factors, list_factor_metadata
from app.schemas import AblationRequest, BacktestRequest, CostSweepRequest, WalkForwardRequest

router = APIRouter(prefix="/api/v1", tags=["backtest"])


def _log_holdout_access(source: str, cfg_hash: str, snap_hash: str, window: str) -> None:
    DATA_RUNS_DIR.mkdir(parents=True, exist_ok=True)
    with open(HOLDOUT_LOG_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps({
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "source": source,
            "config_hash": cfg_hash,
            "snapshot_hash": snap_hash,
            "holdout_window": window,
        }) + "\n")


@router.get("/config/default")
def get_configs():
    default_cfg = load_default_config()
    locked = load_locked_config()
    return sanitize_json({
        "default_config": default_cfg,
        "locked_config": locked,
        "factor_metadata": list_factor_metadata(),
    })


@router.post("/backtest/run")
def post_backtest_run(req: BacktestRequest):
    ds, base_cfg, base_fos, _ = workspace_state.get_bundle()
    if req.split == "holdout" and not req.unlock_holdout:
        raise HTTPException(
            status_code=403,
            detail="Holdout split is locked to protect out-of-sample integrity. Set unlock_holdout=true explicitly.",
        )

    if req.strategy_override:
        try:
            cfg = deep_merge(base_cfg, req.strategy_override)
            validate_config(cfg)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        fos = compute_all_factors(ds.frame, cfg)
        is_exploratory = True
    else:
        cfg = base_cfg
        fos = base_fos
        is_exploratory = False

    start_d, end_d = workspace_state.resolve_split(cfg, ds.frame, req.split)
    if req.start_date:
        start_d = req.start_date
    if req.end_date:
        end_d = req.end_date

    cfg_hash = canonical_hash(cfg)
    if req.split == "holdout":
        _log_holdout_access("api_backtest_run", cfg_hash, ds.snapshot_hash, f"{start_d}..{end_d}")

    res = run_backtest(
        ds.frame,
        fos,
        cfg,
        start_date=start_d,
        end_date=end_d,
        flat_round_trip_bps=req.flat_round_trip_bps,
        include_benchmarks=req.include_benchmarks,
    )
    init_cap = float(cfg["meta"]["initial_capital"])
    metrics = compute_metrics(res.equity_curve, res.trades, init_cap)
    bench_metrics = compute_benchmark_metrics(res.benchmarks, init_cap) if req.include_benchmarks else {}
    periodic = compute_periodic_returns(res.equity_curve, init_cap)

    return sanitize_json({
        "snapshot_hash": ds.snapshot_hash,
        "config_hash": cfg_hash,
        "is_exploratory_override": is_exploratory,
        "split": req.split,
        "start_date": start_d,
        "end_date": end_d,
        "metrics": metrics,
        "benchmark_metrics": bench_metrics,
        "summary": res.summary_stats,
        "target_audit": res.target_audit,
        "open_position": res.open_position,
        "periodic": periodic,
        "equity_curve": res.equity_curve,
        "benchmarks": res.benchmarks,
        "trades": res.trades,
        "holdout_start": cfg["splits"]["holdout_start"],
    })


@router.post("/backtest/ablation")
def post_ablation(req: AblationRequest):
    ds, base_cfg, base_fos, _ = workspace_state.get_bundle()
    if req.split == "holdout" and not req.unlock_holdout:
        raise HTTPException(status_code=403, detail="Holdout split requires unlock_holdout=true.")
    cfg = deep_merge(base_cfg, req.strategy_override) if req.strategy_override else base_cfg
    validate_config(cfg)
    fos = compute_all_factors(ds.frame, cfg) if req.strategy_override else base_fos
    start_d, end_d = workspace_state.resolve_split(cfg, ds.frame, req.split)
    ab = run_ablation_study(ds.frame, fos, cfg, start_d, end_d)
    return sanitize_json({"snapshot_hash": ds.snapshot_hash, "split": req.split, **ab})


@router.post("/backtest/walk-forward")
def post_walk_forward(req: WalkForwardRequest):
    ds, cfg, fos, _ = workspace_state.get_bundle()
    sp = cfg["splits"]
    actual_end = ds.frame.index.max().strftime("%Y-%m-%d")
    wf = run_walk_forward(
        ds.frame,
        fos,
        cfg,
        start_date=sp["train_start"],
        end_date=min(sp["holdout_end"], actual_end),
        train_years=req.train_years,
        oos_months=req.oos_months,
        mode=req.mode,
    )
    # Also attach random-entry null check for full period once
    full_res = run_backtest(ds.frame, fos, cfg, sp["train_start"], actual_end, include_benchmarks=False)
    full_m = compute_metrics(full_res.equity_curve, full_res.trades, float(cfg["meta"]["initial_capital"]))
    null_test = run_random_entry_null_test(
        ds.frame, sp["train_start"], actual_end, full_m["sharpe_ratio"], full_res.trades, n_trials=400
    )
    return sanitize_json({"snapshot_hash": ds.snapshot_hash, "walk_forward": wf, "random_entry_null": null_test})


@router.post("/backtest/cost-sweep")
def post_cost_sweep(req: CostSweepRequest):
    ds, cfg, fos, _ = workspace_state.get_bundle()
    if req.split == "holdout" and not req.unlock_holdout:
        raise HTTPException(status_code=403, detail="Holdout split requires unlock_holdout=true.")
    start_d, end_d = workspace_state.resolve_split(cfg, ds.frame, req.split)
    rows = run_cost_sweep(ds.frame, fos, cfg, start_d, end_d, bps_list=req.bps_list)
    return sanitize_json({"snapshot_hash": ds.snapshot_hash, "split": req.split, "rows": rows})

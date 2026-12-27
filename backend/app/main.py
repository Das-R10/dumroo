"""FastAPI application entrypoint for FactorLens."""

from __future__ import annotations

import json

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes_backtest import router as backtest_router
from app.api.routes_decisions import router as decisions_router
from app.api.routes_market import router as market_router
from app.api.routes_reports import router as reports_router
from app.api.state import sanitize_json, workspace_state
from app.config_loader import HOLDOUT_LOG_PATH

app = FastAPI(
    title="FactorLens Quantitative Research API",
    version="1.0.0",
    description="Explainable 5-factor trading decision engine and causal backtesting backend for SPY.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(market_router)
app.include_router(decisions_router)
app.include_router(backtest_router)
app.include_router(reports_router)


@app.get("/health", tags=["system"])
def health():
    try:
        ds, cfg, _, _ = workspace_state.get_bundle()
        holdout_count = 0
        if HOLDOUT_LOG_PATH.exists():
            with open(HOLDOUT_LOG_PATH, "r", encoding="utf-8") as f:
                holdout_count = sum(1 for ln in f if ln.strip())
        return sanitize_json({
            "status": "ok",
            "symbol": cfg["meta"]["symbol"],
            "snapshot_hash": ds.snapshot_hash,
            "date_range": {
                "start": ds.quality_report["date_start"],
                "end": ds.quality_report["date_end"],
            },
            "news_coverage_pct": ds.quality_report["news_uncertainty"].get("fresh_coverage_pct", 0.0),
            "news_source_mode": ds.quality_report["news_uncertainty"].get("source_mode", "unknown"),
            "holdout_unlocked_count": holdout_count,
        })
    except FileNotFoundError as exc:
        return {"status": "missing_data", "message": str(exc)}

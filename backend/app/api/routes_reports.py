"""Exportable Markdown, CSV trade ledger, and JSON backtest reports."""

from __future__ import annotations

import csv
import io
import json

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import PlainTextResponse, Response

from app.api.state import workspace_state
from app.config_loader import DATA_RUNS_DIR, DOCS_DIR
from app.engine.backtester import run_backtest

router = APIRouter(prefix="/api/v1", tags=["reports"])


@router.get("/reports/export")
def export_report(
    format: str = Query(default="md", pattern="^(md|json|csv)$"),
    split: str = Query(default="full", pattern="^(train|val|full|holdout)$"),
    unlock_holdout: bool = Query(default=False),
):
    if format == "md":
        md_path = DOCS_DIR / "backtest_report.md"
        if not md_path.exists():
            raise HTTPException(status_code=404, detail="backtest_report.md not generated yet.")
        return PlainTextResponse(
            md_path.read_text(encoding="utf-8"),
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="factorlens_backtest_report.md"'},
        )
    if format == "json":
        j_path = DATA_RUNS_DIR / "final_report_bundle.json"
        if not j_path.exists():
            raise HTTPException(status_code=404, detail="final_report_bundle.json not generated yet.")
        return Response(
            j_path.read_text(encoding="utf-8"),
            media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="factorlens_report_bundle.json"'},
        )
    # CSV trade ledger for requested split
    if split == "holdout" and not unlock_holdout:
        raise HTTPException(status_code=403, detail="Holdout CSV export requires unlock_holdout=true.")
    ds, cfg, fos, _ = workspace_state.get_bundle()
    s_d, e_d = workspace_state.resolve_split(cfg, ds.frame, split)
    res = run_backtest(ds.frame, fos, cfg, s_d, e_d, include_benchmarks=False)
    buf = io.StringIO()
    if res.trades:
        writer = csv.DictWriter(buf, fieldnames=list(res.trades[0].keys()))
        writer.writeheader()
        writer.writerows(res.trades)
    else:
        buf.write("trade_id,direction,entry_date,exit_date,net_pnl\n")
    return PlainTextResponse(
        buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="factorlens_trades_{split}.csv"'},
    )

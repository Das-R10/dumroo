"""Latest & historical explainable decisions + position-sizing plan."""

from __future__ import annotations

from typing import Optional

import pandas as pd
from fastapi import APIRouter, HTTPException, Query

from app.api.state import sanitize_json, workspace_state
from app.engine.decision_engine import DecisionEngine
from app.engine.risk_engine import RiskEngine

router = APIRouter(prefix="/api/v1", tags=["decisions"])


@router.get("/decisions/latest")
def get_decision_latest(as_of: Optional[str] = Query(default=None)):
    ds, cfg, fos, ind = workspace_state.get_bundle()
    df = ds.frame
    if as_of:
        ts = pd.Timestamp(as_of)
        eligible = df.index[df.index <= ts]
        if len(eligible) == 0:
            raise HTTPException(status_code=404, detail=f"No trading date on or before {as_of}")
        dt = eligible[-1]
    else:
        dt = df.index[-1]

    eng = DecisionEngine(cfg)
    risk = RiskEngine(cfg["risk"], cfg["targets"])
    vix_ratios = fos["F3_vol_regime"].components.get("term_ratio")
    vr = float(vix_ratios.at[dt]) if (vix_ratios is not None and pd.notna(vix_ratios.at[dt])) else None
    scored = eng.score_bar(dt, fos, vix_term_ratio=vr)
    dec = eng.decide(scored, current_pos=0)

    close_px = float(df["adj_close"].at[dt])
    atr_14 = float(ind["atr_14"].at[dt]) if pd.notna(ind["atr_14"].at[dt]) else 0.0
    rvol_20 = float(ind["realized_vol_20"].at[dt]) if pd.notna(ind["realized_vol_20"].at[dt]) else 0.12
    equity = float(cfg["meta"]["initial_capital"])
    plan = risk.size_position(
        equity=equity,
        available_cash=equity,
        entry_price=close_px,
        atr_14=atr_14,
        realized_vol_20=rvol_20,
        adjusted_score=dec["adjusted_score"],
        direction=1,
    )

    f5_comp = fos["F5_aadi_divergence"].components
    return sanitize_json({
        "snapshot_hash": ds.snapshot_hash,
        "symbol": cfg["meta"]["symbol"],
        "close_price": round(close_px, 2),
        "atr_14": round(atr_14, 2),
        "vix_term_ratio": round(vr, 3) if vr is not None else None,
        "aadi_detail": {
            "source_date": df["epu_date"].at[dt].strftime("%Y-%m-%d") if pd.notna(df["epu_date"].at[dt]) else None,
            "staleness_days": int(df["epu_staleness_days"].at[dt]),
            "epu_index": round(float(f5_comp["epu"].at[dt]), 2) if pd.notna(f5_comp["epu"].at[dt]) else None,
            "attention_surge_z": round(float(f5_comp["attention_surge_z"].at[dt]), 3) if pd.notna(f5_comp["attention_surge_z"].at[dt]) else None,
            "adopted_uncertainty_ewma": round(float(f5_comp["adopted_tone_ewma"].at[dt]), 3) if pd.notna(f5_comp["adopted_tone_ewma"].at[dt]) else None,
            "velocity_term": round(float(f5_comp["velocity_term"].at[dt]), 3) if pd.notna(f5_comp["velocity_term"].at[dt]) else None,
            "divergence_term": round(float(f5_comp["divergence_term"].at[dt]), 3) if pd.notna(f5_comp["divergence_term"].at[dt]) else None,
        },
        "decision": dec,
        "position_plan": {
            "hypothetical_equity": equity,
            "shares": plan.shares,
            "notional": plan.notional,
            "pct_equity": plan.pct_equity,
            "initial_stop_price": plan.initial_stop_price,
            "take_profit_price": plan.take_profit_price,
            "dollar_risk_at_stop": plan.dollar_risk_at_stop,
            "risk_pct_equity": plan.risk_pct_equity,
            "n_risk_cap": plan.n_risk_cap,
            "n_vol_cap": plan.n_vol_cap,
            "n_notional_cap": plan.n_notional_cap,
            "conviction_mult": plan.conviction_mult,
            "binding_cap": plan.binding_cap,
        },
    })


@router.get("/decisions/history")
def get_decisions_history(
    start: Optional[str] = Query(default="2020-01-02"),
    end: Optional[str] = Query(default=None),
    decision: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=2000),
    offset: int = Query(default=0, ge=0),
):
    ds, cfg, fos, _ = workspace_state.get_bundle()
    df = ds.frame
    mask = pd.Series(True, index=df.index)
    if start:
        mask &= df.index >= pd.Timestamp(start)
    if end:
        mask &= df.index <= pd.Timestamp(end)
    sub = df.loc[mask]

    eng = DecisionEngine(cfg)
    vix_ratios = fos["F3_vol_regime"].components.get("term_ratio")
    items = []
    counts = {"BUY": 0, "SELL": 0, "STAY OUT": 0}
    for dt in reversed(sub.index):
        vr = float(vix_ratios.at[dt]) if (vix_ratios is not None and pd.notna(vix_ratios.at[dt])) else None
        d = eng.decide(eng.score_bar(dt, fos, vix_term_ratio=vr), current_pos=0)
        counts[d["decision"]] = counts.get(d["decision"], 0) + 1
        if decision and d["decision"] != decision:
            continue
        items.append({
            "date": d["date"],
            "close": round(float(sub["adj_close"].at[dt]), 2),
            "decision": d["decision"],
            "action": d["action"],
            "raw_score": d["raw_score"],
            "adjusted_score": d["adjusted_score"],
            "confidence": d["confidence"],
            "gates_triggered": d["gates_triggered"],
            "summary_reason": d["summary_reason"],
        })

    return sanitize_json({
        "snapshot_hash": ds.snapshot_hash,
        "total": len(items),
        "counts": counts,
        "items": items[offset : offset + limit],
    })

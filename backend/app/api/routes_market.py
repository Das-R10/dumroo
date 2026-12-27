"""Market overview, OHLCV history, and factor series endpoints."""

from __future__ import annotations

from typing import Optional

import pandas as pd
from fastapi import APIRouter, Query

from app.api.state import sanitize_json, workspace_state
from app.engine.decision_engine import DecisionEngine
from app.factors.registry import FACTOR_REGISTRY

router = APIRouter(prefix="/api/v1", tags=["market"])


@router.get("/market/overview")
def get_market_overview():
    ds, cfg, fos, ind = workspace_state.get_bundle()
    df = ds.frame
    dt = df.index[-1]
    prev_dt = df.index[-2] if len(df) > 1 else dt
    close_now = float(df["adj_close"].at[dt])
    close_prev = float(df["adj_close"].at[prev_dt])
    chg_pct = ((close_now / close_prev) - 1.0) * 100.0 if close_prev > 0 else 0.0
    vix = float(df["vix"].at[dt]) if pd.notna(df["vix"].at[dt]) else None
    vix3m = float(df["vix3m"].at[dt]) if pd.notna(df["vix3m"].at[dt]) else None
    hyg = float(df["hyg_adj_close"].at[dt]) if pd.notna(df["hyg_adj_close"].at[dt]) else None
    ief = float(df["ief_adj_close"].at[dt]) if pd.notna(df["ief_adj_close"].at[dt]) else None
    return sanitize_json({
        "symbol": cfg["meta"]["symbol"],
        "market": cfg["meta"]["market"],
        "position_mode": cfg["meta"]["position_mode"],
        "snapshot_hash": ds.snapshot_hash,
        "latest_date": dt.strftime("%Y-%m-%d"),
        "close": round(close_now, 2),
        "raw_close": round(float(df["close"].at[dt]), 2),
        "daily_change_pct": round(chg_pct, 2),
        "atr_14": round(float(ind["atr_14"].at[dt]), 2) if pd.notna(ind["atr_14"].at[dt]) else None,
        "realized_vol_20_pct": round(float(ind["realized_vol_20"].at[dt]) * 100.0, 2) if pd.notna(ind["realized_vol_20"].at[dt]) else None,
        "ema_50": round(float(ind["ema_50"].at[dt]), 2) if pd.notna(ind["ema_50"].at[dt]) else None,
        "ema_200": round(float(ind["ema_200"].at[dt]), 2) if pd.notna(ind["ema_200"].at[dt]) else None,
        "vix": round(vix, 2) if vix is not None else None,
        "vix3m": round(vix3m, 2) if vix3m is not None else None,
        "vix_term_ratio": round(vix / vix3m, 3) if (vix is not None and vix3m) else None,
        "hyg_ief_ratio": round(hyg / ief, 4) if (hyg is not None and ief) else None,
        "news_staleness_days": int(df["epu_staleness_days"].at[dt]),
        "splits": cfg["splits"],
        "data_quality": ds.quality_report,
    })


@router.get("/market/ohlcv")
def get_ohlcv(
    start: Optional[str] = Query(default="2020-01-02"),
    end: Optional[str] = Query(default=None),
    include_indicators: bool = Query(default=True),
):
    ds, cfg, fos, ind = workspace_state.get_bundle()
    df = ds.frame
    mask = pd.Series(True, index=df.index)
    if start:
        mask &= df.index >= pd.Timestamp(start)
    if end:
        mask &= df.index <= pd.Timestamp(end)
    sub = df.loc[mask]

    rows = []
    for dt in sub.index:
        item = {
            "date": dt.strftime("%Y-%m-%d"),
            "open": round(float(sub["adj_open"].at[dt]), 2),
            "high": round(float(sub["adj_high"].at[dt]), 2),
            "low": round(float(sub["adj_low"].at[dt]), 2),
            "close": round(float(sub["adj_close"].at[dt]), 2),
            "volume": int(sub["volume"].at[dt]),
        }
        if include_indicators:
            item.update({
                "ema_50": round(float(ind["ema_50"].at[dt]), 2) if pd.notna(ind["ema_50"].at[dt]) else None,
                "ema_200": round(float(ind["ema_200"].at[dt]), 2) if pd.notna(ind["ema_200"].at[dt]) else None,
                "atr_14": round(float(ind["atr_14"].at[dt]), 2) if pd.notna(ind["atr_14"].at[dt]) else None,
                "vix": round(float(sub["vix"].at[dt]), 2) if pd.notna(sub["vix"].at[dt]) else None,
                "vix3m": round(float(sub["vix3m"].at[dt]), 2) if pd.notna(sub["vix3m"].at[dt]) else None,
                "hyg_ief_ratio": round(float(sub["hyg_adj_close"].at[dt] / sub["ief_adj_close"].at[dt]), 4)
                if (pd.notna(sub["hyg_adj_close"].at[dt]) and pd.notna(sub["ief_adj_close"].at[dt]) and sub["ief_adj_close"].at[dt] > 0)
                else None,
            })
        rows.append(item)
    return sanitize_json({"snapshot_hash": ds.snapshot_hash, "count": len(rows), "series": rows})


@router.get("/factors/series")
def get_factors_series(
    start: Optional[str] = Query(default="2020-01-02"),
    end: Optional[str] = Query(default=None),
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
    f5_comp = fos["F5_aadi_divergence"].components

    rows = []
    for dt in sub.index:
        vr = float(vix_ratios.at[dt]) if (vix_ratios is not None and pd.notna(vix_ratios.at[dt])) else None
        scored = eng.score_bar(dt, fos, vix_term_ratio=vr)
        dec = eng.decide(scored, current_pos=0)
        rows.append({
            "date": dt.strftime("%Y-%m-%d"),
            "close": round(float(sub["adj_close"].at[dt]), 2),
            "f1": round(float(fos["F1_trend_efficiency"].score.at[dt]), 4),
            "f2": round(float(fos["F2_short_reversion"].score.at[dt]), 4),
            "f3": round(float(fos["F3_vol_regime"].score.at[dt]), 4),
            "f4": round(float(fos["F4_credit_appetite"].score.at[dt]), 4),
            "f5": round(float(fos["F5_aadi_divergence"].score.at[dt]), 4),
            "f5_status": str(fos["F5_aadi_divergence"].status.at[dt]),
            "f5_attention_z": round(float(f5_comp["attention_surge_z"].at[dt]), 3) if pd.notna(f5_comp["attention_surge_z"].at[dt]) else None,
            "f5_adopted_tone": round(float(f5_comp["adopted_tone_ewma"].at[dt]), 3) if pd.notna(f5_comp["adopted_tone_ewma"].at[dt]) else None,
            "vix_term_ratio": round(vr, 3) if vr is not None else None,
            "raw_score": dec["raw_score"],
            "adjusted_score": dec["adjusted_score"],
            "confidence": dec["confidence"],
            "decision": dec["decision"],
            "action": dec["action"],
        })
    return sanitize_json({"snapshot_hash": ds.snapshot_hash, "count": len(rows), "series": rows})

"""F4 — Cross-Asset Credit Appetite.

Tracks 20-day change in log(HYG / IEF) adjusted-close total-return ratio,
capturing corporate credit risk appetite vs. intermediate US Treasuries.
"""

from __future__ import annotations

from typing import Any, Dict

import numpy as np
import pandas as pd

from app.factors.base import EPS, FactorOutput, causal_zscore, make_status_series


def compute_credit_appetite(df: pd.DataFrame, params: Dict[str, Any]) -> FactorOutput:
    roc_w = int(params.get("roc_window", 20))
    z_w = int(params.get("z_window", 126))
    tanh_scale = float(params.get("tanh_scale", 1.50))

    hyg = df["hyg_adj_close"]
    ief = df["ief_adj_close"]
    missing_mask = hyg.isna() | ief.isna()

    log_ratio = np.log((hyg + EPS) / (ief + EPS))
    delta_ratio = log_ratio - log_ratio.shift(roc_w)
    z_credit = causal_zscore(delta_ratio, window=z_w)
    raw_score = np.tanh(z_credit / tanh_scale).clip(-1.0, 1.0).mask(missing_mask, np.nan)

    status = make_status_series(raw_score, stale_mask=missing_mask)
    first_valid = hyg.first_valid_index()
    if first_valid is not None:
        status = status.mask(missing_mask & (df.index >= first_valid), "stale_neutral")
    score = raw_score.fillna(0.0)

    notes = []
    for dt in df.index:
        st = status.at[dt]
        if st == "stale_neutral":
            notes.append("HYG/IEF unavailable (>3d gap): neutralized to 0.0")
            continue
        if st != "ok":
            notes.append("Warm-up: insufficient history for 126d HYG/IEF z-score")
            continue
        dc = delta_ratio.at[dt] * 100.0
        zc = z_credit.at[dt]
        tag = "credit risk-on" if zc > 0.5 else ("credit stress / flight-to-safety" if zc < -0.5 else "neutral credit impulse")
        notes.append(f"HYG/IEF 20d={dc:+.2f}%, z={zc:+.2f} ({tag})")

    return FactorOutput(
        factor_id="F4_credit_appetite",
        score=score,
        status=status,
        components={
            "hyg_ief_log_ratio": log_ratio,
            "hyg_ief_delta_20d": delta_ratio,
            "z_credit": z_credit,
        },
        notes=pd.Series(notes, index=df.index, dtype="object"),
    )

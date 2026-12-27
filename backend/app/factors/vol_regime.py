"""F3 — Volatility Regime & Implied Term Structure.

Uses CBOE ^VIX (30d implied vol) and ^VIX3M (3m implied vol) — forward-looking
options-market risk pricing orthogonal to SPY OHLCV.
"""

from __future__ import annotations

from typing import Any, Dict

import numpy as np
import pandas as pd

from app.factors.base import EPS, FactorOutput, causal_zscore, make_status_series


def compute_vol_regime(df: pd.DataFrame, params: Dict[str, Any]) -> FactorOutput:
    z_w = int(params.get("z_window", 252))
    ratio_mix = float(params.get("ratio_mix", 0.60))
    ratio_scale = float(params.get("ratio_scale", 0.80))
    level_scale = float(params.get("level_scale", 0.60))
    veto_ratio = float(params.get("backwardation_veto", 1.05))

    vix = df["vix"]
    vix3m = df["vix3m"]
    term_ratio = vix / (vix3m + EPS)

    z_ratio = causal_zscore(term_ratio, window=z_w)
    z_level = causal_zscore(vix, window=z_w)

    missing_mask = vix.isna() | vix3m.isna()
    raw_score = (
        -ratio_mix * np.tanh(ratio_scale * z_ratio)
        - (1.0 - ratio_mix) * np.tanh(level_scale * z_level)
    ).clip(-1.0, 1.0)
    raw_score = raw_score.mask(missing_mask, np.nan)

    status = make_status_series(raw_score, stale_mask=missing_mask)
    # Wait: distinguish stale missing vs pure warmup when series has started
    first_valid = vix.first_valid_index()
    if first_valid is not None:
        is_post_start_missing = missing_mask & (df.index >= first_valid)
        status = status.mask(is_post_start_missing, "stale_neutral")

    score = raw_score.fillna(0.0)
    backwardation_flag = (term_ratio > veto_ratio).fillna(False)

    notes = []
    for dt in df.index:
        st = status.at[dt]
        if st == "stale_neutral":
            notes.append("VIX/VIX3M unavailable (>3d gap): neutralized to 0.0")
            continue
        if st != "ok":
            notes.append("Warm-up: insufficient history for 252d VIX regime z-score")
            continue
        tr = term_ratio.at[dt]
        vx = vix.at[dt]
        if tr > veto_ratio:
            tag = "acute backwardation — VETO"
        elif tr >= 1.0:
            tag = "mild backwardation (stress)"
        elif tr <= 0.90:
            tag = "calm contango (risk-on)"
        else:
            tag = "normal contango"
        notes.append(f"VIX={vx:.1f}, VIX/VIX3M={tr:.2f} ({tag})")

    return FactorOutput(
        factor_id="F3_vol_regime",
        score=score,
        status=status,
        components={
            "vix": vix,
            "vix3m": vix3m,
            "term_ratio": term_ratio,
            "z_term_ratio": z_ratio,
            "z_vix_level": z_level,
            "backwardation_veto": backwardation_flag.astype(float),
        },
        notes=pd.Series(notes, index=df.index, dtype="object"),
    )

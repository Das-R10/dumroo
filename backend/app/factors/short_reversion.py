"""F2 — Short-Horizon Exhaustion / Mean-Reversion Z-Score.

Captures the empirical equity-index property of short-term mean reversion:
sharp 5-day selloffs produce positive timing scores; parabolic spikes reduce score.
"""

from __future__ import annotations

from typing import Any, Dict

import numpy as np
import pandas as pd

from app.factors.base import FactorOutput, causal_zscore, make_status_series


def compute_short_reversion(df: pd.DataFrame, params: Dict[str, Any]) -> FactorOutput:
    ret_w = int(params.get("return_window", 5))
    z_w = int(params.get("z_window", 60))
    tanh_scale = float(params.get("tanh_scale", 1.75))

    close = df["adj_close"]
    ret_n = np.log(close / close.shift(ret_w))
    z_ret = causal_zscore(ret_n, window=z_w)
    raw_score = (-np.tanh(z_ret / tanh_scale)).clip(-1.0, 1.0)
    status = make_status_series(raw_score)
    score = raw_score.fillna(0.0)

    notes = []
    for dt in df.index:
        if status.at[dt] != "ok":
            notes.append("Warm-up: insufficient history for 5d return z-score")
            continue
        zv = z_ret.at[dt]
        r5 = ret_n.at[dt] * 100.0
        if zv <= -1.25:
            tag = "oversold pullback (reversion tailwind)"
        elif zv >= 1.25:
            tag = "overextended rally (chasing caution)"
        else:
            tag = "neutral short-term extension"
        notes.append(f"5d ret={r5:+.2f}%, z={zv:+.2f} ({tag})")

    return FactorOutput(
        factor_id="F2_short_reversion",
        score=score,
        status=status,
        components={
            "ret_5d": ret_n,
            "z_ret_5d": z_ret,
        },
        notes=pd.Series(notes, index=df.index, dtype="object"),
    )

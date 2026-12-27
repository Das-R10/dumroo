"""F1 — Risk-Adjusted Trend Efficiency.

Combines structural moving-average separation normalized by ATR(14) with
the signed 20-day Kaufman Efficiency Ratio (net move / total path length).
"""

from __future__ import annotations

from typing import Any, Dict

import numpy as np
import pandas as pd

from app.factors.base import EPS, FactorOutput, make_status_series, wilder_atr


def compute_trend_efficiency(df: pd.DataFrame, params: Dict[str, Any]) -> FactorOutput:
    er_w = int(params.get("er_window", 20))
    ema_f = int(params.get("ema_fast", 50))
    ema_s = int(params.get("ema_slow", 200))
    atr_w = int(params.get("atr_window", 14))
    slope_scale = float(params.get("slope_scale", 4.0))
    trend_mix = float(params.get("trend_mix", 0.55))

    close = df["adj_close"]
    atr = wilder_atr(df["adj_high"], df["adj_low"], close, window=atr_w)
    ema_fast = close.ewm(span=ema_f, adjust=False, min_periods=ema_f).mean()
    ema_slow = close.ewm(span=ema_s, adjust=False, min_periods=ema_s).mean()

    net_move = close - close.shift(er_w)
    path_len = close.diff().abs().rolling(window=er_w, min_periods=er_w).sum()
    signed_er = (net_move / (path_len + EPS)).clip(-1.0, 1.0)

    norm_spread = (ema_fast - ema_slow) / (slope_scale * atr + EPS)
    trend_term = np.tanh(norm_spread)

    raw_score = (trend_mix * trend_term + (1.0 - trend_mix) * signed_er).clip(-1.0, 1.0)
    status = make_status_series(raw_score)
    score = raw_score.fillna(0.0)

    notes = []
    for dt in df.index:
        st = status.at[dt]
        if st != "ok":
            notes.append("Warm-up: insufficient history for EMA(200) trend efficiency")
            continue
        ef = ema_fast.at[dt]
        es = ema_slow.at[dt]
        ser = signed_er.at[dt]
        regime = "EMA50>EMA200" if ef >= es else "EMA50<EMA200"
        label = "clean uptrend" if ser > 0.35 else ("clean downtrend" if ser < -0.35 else "choppy/mixed")
        notes.append(f"{regime}, sER20={ser:+.2f} ({label})")

    return FactorOutput(
        factor_id="F1_trend_efficiency",
        score=score,
        status=status,
        components={
            "signed_er_20": signed_er,
            "trend_term": trend_term,
            "ema_spread_atr": norm_spread,
        },
        notes=pd.Series(notes, index=df.index, dtype="object"),
    )

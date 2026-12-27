"""F5 — Original Factor: Media Attention–Adoption Divergence Index (AADI).

Conceptually inspired by Butterfly's separation of fast viral Attention Buzz S(t)
from fatigue-decayed Active Adoption A(t) — rebuilt 100% deterministically on
point-in-time historical FRED USEPUINDXD (Baker-Bloom-Davis US Daily News-Based
Economic Policy Uncertainty Index, strictly lagged t - 1 calendar day) after live
testing confirmed GDELT DOC 2.0 returned HTTP 429 shared rate-limits.

Formulation:
  u_t        = ln(USEPUINDXD[t - 1])
  S_attn(t)  = clip(causal_zscore(u, 90), -3, +3)          [fast headline surge]
  A_adopt(t) = (1 - gamma) * A_adopt(t-1) + gamma * S_attn [fatigue-decayed regime]
  V_t        = -tanh(A_adopt(t) - A_adopt(t - 5))          [falling uncertainty = +]
  C_px(t)    = tanh(r_5d / (sigma_20d * sqrt(5)))          [realized price reaction]
  B_t        = +tanh(0.6 * (S_attn - A_adopt) * (1 - |C_px|))
               (transient headline spike without price breakdown -> absorption +;
                shuts off automatically as |C_px| -> 1 so crashes are NOT bought!)
  F5(t)      = clip(0.55 * V_t + 0.45 * B_t, -1, +1)
"""

from __future__ import annotations

from typing import Any, Dict

import numpy as np
import pandas as pd

from app.factors.base import EPS, FactorOutput, causal_zscore


def _ewma_adoption_state(z_series: pd.Series, gamma: float) -> pd.Series:
    """Discrete fatigue-decay relaxation A_t = (1 - gamma) * A_{t-1} + gamma * z_t."""
    vals = z_series.to_numpy(dtype=float)
    out = np.full_like(vals, np.nan)
    state = 0.0
    started = False
    for i, x in enumerate(vals):
        if np.isnan(x):
            if started:
                state = (1.0 - gamma) * state
                out[i] = state
            continue
        if not started:
            state = x
            started = True
        else:
            state = (1.0 - gamma) * state + gamma * x
        out[i] = state
    return pd.Series(out, index=z_series.index)


def compute_aadi_divergence(df: pd.DataFrame, params: Dict[str, Any]) -> FactorOutput:
    z_w = int(params.get("z_window", 90))
    gamma = float(params.get("churn_gamma", 0.15))
    vel_lag = int(params.get("velocity_lag", 5))
    vel_scale = float(params.get("velocity_scale", 2.0))
    px_w = int(params.get("price_return_window", 5))
    vol_w = int(params.get("vol_window", 20))
    vel_mix = float(params.get("velocity_mix", 0.55))
    div_scale = float(params.get("divergence_scale", 1.20))
    max_stale = int(params.get("max_stale_calendar_days", 3))

    # EPU column is ALREADY lagged to calendar date <= t - 1 by loaders.py!
    epu_raw = df["epu"].astype(float)
    staleness = df["epu_staleness_days"].astype(int)
    stale_mask = (staleness > max_stale) | epu_raw.isna() | (epu_raw <= 0)

    log_epu = np.log(epu_raw.where(epu_raw > 0))
    # Strictly lagged rolling window [t-z_w .. t-1] -> EPU dates [t-z_w-1 .. t-2]
    s_attn = causal_zscore(log_epu, window=z_w, min_periods=max(20, z_w // 3)).clip(-3.0, 3.0)
    a_adopt = _ewma_adoption_state(s_attn.mask(stale_mask, np.nan), gamma=gamma)

    # Falling persistent media uncertainty = constructive (+)
    velocity_term = -np.tanh(vel_scale * (a_adopt - a_adopt.shift(vel_lag)))

    # Realized volatility-scaled 5d price response (strictly causal)
    close = df["adj_close"]
    log_ret_1 = np.log(close / close.shift(1))
    r_px = np.log(close / close.shift(px_w))
    r_vol = log_ret_1.shift(1).rolling(window=vol_w, min_periods=vol_w).std(ddof=1)
    c_px = np.tanh(r_px / (r_vol * np.sqrt(float(px_w)) + EPS))

    # Buzz - Adoption gap modulated by price non-confirmation (1 - |C_px|)
    buzz_gap = s_attn.mask(stale_mask, np.nan) - a_adopt
    divergence_term = np.tanh(div_scale * buzz_gap * (1.0 - c_px.abs()))

    raw_score = (vel_mix * velocity_term + (1.0 - vel_mix) * divergence_term).clip(-1.0, 1.0)

    status = pd.Series("ok", index=df.index, dtype="object")
    status = status.mask(raw_score.isna(), "warmup")
    status = status.mask(stale_mask, "stale_neutral")
    score = raw_score.mask(stale_mask, 0.0).fillna(0.0)

    notes = []
    for dt in df.index:
        st = status.at[dt]
        if st == "stale_neutral":
            gap = int(staleness.at[dt])
            msg = "USEPUINDXD unavailable: neutralized to 0.0" if gap >= 9000 else f"USEPUINDXD stale ({gap}d lag): neutralized to 0.0"
            notes.append(msg)
            continue
        if st != "ok":
            notes.append("Warm-up: insufficient news-EPU history for 90d causal baseline")
            continue
        sa = float(s_attn.at[dt]) if pd.notna(s_attn.at[dt]) else 0.0
        aa = float(a_adopt.at[dt]) if pd.notna(a_adopt.at[dt]) else 0.0
        vt = float(velocity_term.at[dt]) if pd.notna(velocity_term.at[dt]) else 0.0
        bt = float(divergence_term.at[dt]) if pd.notna(divergence_term.at[dt]) else 0.0
        ev = float(epu_raw.at[dt])
        if bt > 0.20:
            tag = "transient panic buzz w/ price holding (absorption)"
        elif bt < -0.20:
            tag = "abrupt media complacency below baseline"
        elif vt > 0.20:
            tag = "sustained uncertainty receding"
        elif vt < -0.20:
            tag = "sustained uncertainty rising"
        else:
            tag = "balanced news attention vs adoption"
        notes.append(f"EPU={ev:.0f}, S_attn={sa:+.2f}, A_adopt={aa:+.2f}, V={vt:+.2f}, B={bt:+.2f} ({tag})")

    return FactorOutput(
        factor_id="F5_aadi_divergence",
        score=score,
        status=status,
        components={
            "epu": epu_raw,
            "attention_surge_z": s_attn,
            "adopted_tone_ewma": a_adopt,
            "velocity_term": velocity_term,
            "price_confirm": c_px,
            "buzz_adoption_gap": buzz_gap,
            "divergence_term": divergence_term,
        },
        notes=pd.Series(notes, index=df.index, dtype="object"),
    )

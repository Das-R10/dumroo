"""Declarative Factor Registry — add/swap/edit a factor in one place."""

from __future__ import annotations

from typing import Any, Dict, List

import pandas as pd

from app.factors.aadi_divergence import compute_aadi_divergence
from app.factors.base import FactorOutput, FactorSpec
from app.factors.credit_appetite import compute_credit_appetite
from app.factors.short_reversion import compute_short_reversion
from app.factors.trend_efficiency import compute_trend_efficiency
from app.factors.vol_regime import compute_vol_regime

FACTOR_REGISTRY: Dict[str, FactorSpec] = {
    "F1_trend_efficiency": FactorSpec(
        factor_id="F1_trend_efficiency",
        short_code="F1",
        name="Risk-Adjusted Trend Efficiency",
        dimension="Trend & Persistence",
        data_source="SPY Adjusted OHLCV",
        is_original=False,
        description="Blends ATR-normalized EMA50/EMA200 separation with signed 20-day Kaufman Efficiency Ratio.",
        compute=compute_trend_efficiency,
    ),
    "F2_short_reversion": FactorSpec(
        factor_id="F2_short_reversion",
        short_code="F2",
        name="Short-Horizon Exhaustion",
        dimension="Short-Term Timing / Mean Reversion",
        data_source="SPY Adjusted Close",
        is_original=False,
        description="Inverted tanh of 5-day log-return z-score against strictly lagged 60-day history.",
        compute=compute_short_reversion,
    ),
    "F3_vol_regime": FactorSpec(
        factor_id="F3_vol_regime",
        short_code="F3",
        name="Volatility Term Structure",
        dimension="Options-Implied Risk / Stress",
        data_source="CBOE ^VIX & ^VIX3M",
        is_original=False,
        description="Combines VIX/VIX3M contango-backwardation ratio and VIX level causal 252-day z-scores.",
        compute=compute_vol_regime,
    ),
    "F4_credit_appetite": FactorSpec(
        factor_id="F4_credit_appetite",
        short_code="F4",
        name="Cross-Asset Credit Appetite",
        dimension="Institutional Credit / Liquidity",
        data_source="HYG & IEF Adjusted Close",
        is_original=False,
        description="Standardized 20-day shift in log(HYG/IEF) total-return ratio vs. lagged 126-day baseline.",
        compute=compute_credit_appetite,
    ),
    "F5_aadi_divergence": FactorSpec(
        factor_id="F5_aadi_divergence",
        short_code="F5",
        name="Attention–Adoption Divergence (AADI)",
        dimension="Alternative Behavioral Media Data",
        data_source="FRED USEPUINDXD (t-1 day lag) + SPY",
        is_original=True,
        description=(
            "Original factor inspired by Butterfly's Attention vs. Fatigue-Decayed Adoption insight: "
            "combines daily newspaper policy-uncertainty adoption velocity with price-gated buzz divergence."
        ),
        compute=compute_aadi_divergence,
    ),
}


def list_factor_metadata() -> List[Dict[str, Any]]:
    return [
        {
            "factor_id": spec.factor_id,
            "short_code": spec.short_code,
            "name": spec.name,
            "dimension": spec.dimension,
            "data_source": spec.data_source,
            "is_original": spec.is_original,
            "description": spec.description,
        }
        for spec in FACTOR_REGISTRY.values()
    ]


def compute_all_factors(df: pd.DataFrame, cfg: Dict[str, Any]) -> Dict[str, FactorOutput]:
    """Evaluate every registered factor deterministically on the market frame."""
    params_root = cfg.get("factors", {}).get("params", {})
    results: Dict[str, FactorOutput] = {}
    for fid, spec in FACTOR_REGISTRY.items():
        results[fid] = spec.compute(df, params_root.get(fid, {}))
    return results

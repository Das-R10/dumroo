"""Unit tests for DecisionEngine scoring, conflict damping, and hysteresis."""

from __future__ import annotations

import pandas as pd
import pytest

from app.config_loader import load_default_config
from app.engine.decision_engine import DecisionEngine
from app.factors.base import FactorOutput


def _mock_outputs(scores: dict[str, float], statuses: dict[str, str] | None = None) -> tuple[pd.Timestamp, dict[str, FactorOutput]]:
    dt = pd.Timestamp("2026-06-15")
    idx = pd.DatetimeIndex([dt])
    out: dict[str, FactorOutput] = {}
    for fid, val in scores.items():
        st = (statuses or {}).get(fid, "ok")
        out[fid] = FactorOutput(
            factor_id=fid,
            score=pd.Series([val], index=idx),
            status=pd.Series([st], index=idx, dtype="object"),
            components={},
            notes=pd.Series([f"mock {val}"], index=idx, dtype="object"),
        )
    return dt, out


def test_exact_contribution_reconciliation():
    cfg = load_default_config()
    eng = DecisionEngine(cfg)
    dt, fos = _mock_outputs({
        "F1_trend_efficiency": 0.80,
        "F2_short_reversion": 0.40,
        "F3_vol_regime": 0.60,
        "F4_credit_appetite": 0.50,
        "F5_aadi_divergence": -0.30,
    })
    scored = eng.score_bar(dt, fos, vix_term_ratio=0.88)
    s_contrib = sum(c["contribution"] for c in scored["factor_contributions"])
    assert s_contrib == pytest.approx(scored["raw_score"], abs=1e-3)
    assert scored["adjusted_score"] == pytest.approx(scored["raw_score"] * scored["conflict_multiplier"], abs=1e-3)


def test_hysteresis_prevents_flapping():
    cfg = load_default_config()
    eng = DecisionEngine(cfg)
    # Score = +0.08 (inside deadband between exit -0.05 and entry +0.18)
    dt, fos = _mock_outputs({
        "F1_trend_efficiency": 0.08,
        "F2_short_reversion": 0.08,
        "F3_vol_regime": 0.08,
        "F4_credit_appetite": 0.08,
        "F5_aadi_divergence": 0.08,
    })
    scored = eng.score_bar(dt, fos, vix_term_ratio=0.90)
    flat_dec = eng.decide(scored, current_pos=0, days_held=0)
    long_dec = eng.decide(scored, current_pos=50, days_held=5)
    assert flat_dec["decision"] == "STAY OUT"
    assert long_dec["decision"] == "BUY"
    assert long_dec["action"] == "HOLD_LONG"


def test_core_pillar_conflict_vetoes_buy():
    cfg = load_default_config()
    eng = DecisionEngine(cfg)
    dt, fos = _mock_outputs({
        "F1_trend_efficiency": 0.90,
        "F2_short_reversion": 0.80,
        "F3_vol_regime": -0.45,
        "F4_credit_appetite": 0.80,
        "F5_aadi_divergence": 0.80,
    })
    scored = eng.score_bar(dt, fos, vix_term_ratio=0.98)
    assert scored["regime_conflict"] is True
    dec = eng.decide(scored, current_pos=0, days_held=0)
    assert dec["decision"] == "STAY OUT"
    assert "core_pillar_conflict_f1_f3" in dec["gates_triggered"]


def test_too_many_stale_factors_forces_stay_out():
    cfg = load_default_config()
    eng = DecisionEngine(cfg)
    dt, fos = _mock_outputs(
        {
            "F1_trend_efficiency": 1.0,
            "F2_short_reversion": 1.0,
            "F3_vol_regime": 0.0,
            "F4_credit_appetite": 1.0,
            "F5_aadi_divergence": 0.0,
        },
        statuses={"F3_vol_regime": "stale_neutral", "F5_aadi_divergence": "stale_neutral"},
    )
    scored = eng.score_bar(dt, fos, vix_term_ratio=None)
    assert scored["too_many_stale"] is True
    dec = eng.decide(scored, current_pos=0)
    assert dec["decision"] == "STAY OUT"
    assert "data_quality_halt" in dec["gates_triggered"]

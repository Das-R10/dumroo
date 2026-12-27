"""Unit tests for all 5 quantitative factors (bounds, determinism, analytical checks)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from app.config_loader import load_default_config
from app.factors.registry import FACTOR_REGISTRY, compute_all_factors


def make_synthetic_market(n_days: int = 500, seed: int = 7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2022-01-03", periods=n_days)
    drift = 0.0005
    rets = rng.normal(drift, 0.011, size=n_days)
    close = 400.0 * np.exp(np.cumsum(rets))
    open_p = close * (1.0 + rng.normal(0.0, 0.002, size=n_days))
    high = np.maximum(open_p, close) * (1.0 + np.abs(rng.normal(0.004, 0.003, size=n_days)))
    low = np.minimum(open_p, close) * (1.0 - np.abs(rng.normal(0.004, 0.003, size=n_days)))
    vix = np.clip(18.0 + np.cumsum(rng.normal(0.0, 0.35, size=n_days)), 10.0, 65.0)
    vix3m = np.clip(vix * 0.90 + 3.0 + rng.normal(0.0, 0.5, size=n_days), 12.0, 60.0)
    hyg = 75.0 * np.exp(np.cumsum(0.5 * rets + rng.normal(0.0, 0.003, size=n_days)))
    ief = 98.0 * np.exp(np.cumsum(-0.2 * rets + rng.normal(0.0, 0.004, size=n_days)))
    epu = np.clip(100.0 + np.cumsum(rng.normal(0.0, 8.0, size=n_days)), 20.0, 600.0)
    return pd.DataFrame(
        {
            "open": open_p,
            "high": high,
            "low": low,
            "close": close,
            "adj_close": close,
            "adj_open": open_p,
            "adj_high": high,
            "adj_low": low,
            "volume": rng.integers(50_000_000, 120_000_000, size=n_days).astype(float),
            "vix": vix,
            "vix3m": vix3m,
            "hyg_adj_close": hyg,
            "ief_adj_close": ief,
            "epu": epu,
            "epu_staleness_days": np.zeros(n_days, dtype=int),
        },
        index=dates,
    )


def test_all_factors_bounded_and_finite():
    cfg = load_default_config()
    df = make_synthetic_market(500)
    outputs = compute_all_factors(df, cfg)
    assert set(outputs.keys()) == set(FACTOR_REGISTRY.keys())
    for fid, fo in outputs.items():
        assert fo.score.isna().sum() == 0, f"{fid} emitted NaN scores"
        assert (fo.score >= -1.0 - 1e-12).all(), f"{fid} below -1"
        assert (fo.score <= 1.0 + 1e-12).all(), f"{fid} above +1"
        assert set(fo.status.unique()).issubset({"ok", "warmup", "stale_neutral"})


def test_trend_efficiency_straight_line_up():
    cfg = load_default_config()
    dates = pd.bdate_range("2022-01-03", periods=300)
    px = np.linspace(100.0, 250.0, 300)
    df = make_synthetic_market(300)
    df.index = dates
    for col in ("open", "high", "low", "close", "adj_close", "adj_open", "adj_high", "adj_low"):
        df[col] = px + (0.5 if "high" in col else (-0.5 if "low" in col else 0.0))
    fo = FACTOR_REGISTRY["F1_trend_efficiency"].compute(df, cfg["factors"]["params"]["F1_trend_efficiency"])
    assert fo.components["signed_er_20"].iloc[-1] == pytest.approx(1.0, abs=1e-5)
    assert fo.score.iloc[-1] > 0.85


def test_aadi_staleness_neutralizes_cleanly():
    cfg = load_default_config()
    df = make_synthetic_market(300)
    df.iloc[-15:, df.columns.get_loc("epu_staleness_days")] = 10
    fo = FACTOR_REGISTRY["F5_aadi_divergence"].compute(df, cfg["factors"]["params"]["F5_aadi_divergence"])
    assert (fo.score.iloc[-15:] == 0.0).all()
    assert (fo.status.iloc[-15:] == "stale_neutral").all()


def test_vol_regime_backwardation_flag_and_negative_score():
    cfg = load_default_config()
    df = make_synthetic_market(400)
    # Inject sudden acute VIX spike & term structure inversion on final day
    df.iloc[-1, df.columns.get_loc("vix")] = 48.0
    df.iloc[-1, df.columns.get_loc("vix3m")] = 32.0
    fo = FACTOR_REGISTRY["F3_vol_regime"].compute(df, cfg["factors"]["params"]["F3_vol_regime"])
    assert fo.components["backwardation_veto"].iloc[-1] == 1.0
    assert fo.score.iloc[-1] < -0.5

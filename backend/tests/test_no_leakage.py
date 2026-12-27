"""Critical anti-leakage & look-ahead verification tests."""

from __future__ import annotations

import numpy as np
import pandas as pd

from app.config_loader import load_default_config
from app.engine.decision_engine import DecisionEngine
from app.factors.registry import compute_all_factors
from tests.test_factors import make_synthetic_market


def test_truncation_invariance():
    """Recomputing factors on df[:k] must match full_run[:k] to 1e-12 precision."""
    cfg = load_default_config()
    df = make_synthetic_market(550, seed=123)
    full_out = compute_all_factors(df, cfg)

    for k in (260, 350, 480):
        trunc_out = compute_all_factors(df.iloc[:k].copy(), cfg)
        for fid in full_out:
            s_full = full_out[fid].score.iloc[:k].to_numpy()
            s_trunc = trunc_out[fid].score.to_numpy()
            np.testing.assert_allclose(s_trunc, s_full, atol=1e-12, err_msg=f"Look-ahead leak in {fid} at k={k}")


def test_future_poison_invariance():
    """Corrupting ALL prices/VIX/credit/GDELT after date t must not alter day t decision."""
    cfg = load_default_config()
    df = make_synthetic_market(500, seed=99)
    cutoff_idx = 380
    cutoff_dt = df.index[cutoff_idx]

    clean_factors = compute_all_factors(df, cfg)
    eng = DecisionEngine(cfg)
    vr_clean = float(clean_factors["F3_vol_regime"].components["term_ratio"].at[cutoff_dt])
    clean_dec = eng.decide(eng.score_bar(cutoff_dt, clean_factors, vr_clean), current_pos=0)

    poisoned = df.copy()
    for col in ("open", "high", "low", "close", "adj_close", "adj_open", "adj_high", "adj_low", "vix", "vix3m", "hyg_adj_close", "ief_adj_close", "epu"):
        poisoned.iloc[cutoff_idx + 1 :, poisoned.columns.get_loc(col)] = 1_000_000.0
    poisoned_factors = compute_all_factors(poisoned, cfg)
    vr_pois = float(poisoned_factors["F3_vol_regime"].components["term_ratio"].at[cutoff_dt])
    pois_dec = eng.decide(eng.score_bar(cutoff_dt, poisoned_factors, vr_pois), current_pos=0)

    assert clean_dec["raw_score"] == pois_dec["raw_score"]
    assert clean_dec["adjusted_score"] == pois_dec["adjusted_score"]
    assert clean_dec["decision"] == pois_dec["decision"]
    assert clean_dec["action"] == pois_dec["action"]


def test_epu_strict_t_minus_1_alignment(tmp_path):
    """Ensure FRED USEPUINDXD alignment at NYSE date t strictly reads date <= t - 1."""
    import json
    from app.data.loaders import load_market_dataset

    dates = pd.bdate_range("2025-01-02", periods=10)
    spy = pd.DataFrame(
        {
            "open": 500.0,
            "high": 502.0,
            "low": 498.0,
            "close": 501.0,
            "adj_close": 501.0,
            "volume": 1e7,
        },
        index=dates,
    )
    for name in ("spy", "vix", "vix3m", "hyg", "ief"):
        spy.to_parquet(tmp_path / f"{name}.parquet")

    # EPU value == day-of-month so we can verify lag directly
    e_dates = pd.date_range("2025-01-01", "2025-01-20", freq="D")
    epu = pd.DataFrame({"date": e_dates, "epu": e_dates.day.astype(float)})
    epu.to_parquet(tmp_path / "epu.parquet", index=False)

    manifest = {"snapshot_hash": "test123", "news_uncertainty": {"source_mode": "unit_test"}}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    ds = load_market_dataset(raw_dir=tmp_path)
    for dt in ds.frame.index:
        e_dt = ds.frame.at[dt, "epu_date"]
        assert e_dt <= dt - pd.Timedelta(days=1), f"EPU future leak on {dt}: read {e_dt}"
    # Specifically on Thursday 2025-01-09, EPU must equal 8.0 (Jan 8), NOT 9.0!
    assert ds.frame.at[pd.Timestamp("2025-01-09"), "epu"] == 8.0

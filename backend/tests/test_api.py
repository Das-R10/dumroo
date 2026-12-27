"""FastAPI contract tests using TestClient (works against real snapshot once fetched)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config_loader import DATA_RAW_DIR
from app.main import app


client = TestClient(app)


def test_health_endpoint():
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] in ("ok", "missing_data")


@pytest.mark.skipif(not (DATA_RAW_DIR / "manifest.json").exists(), reason="Snapshot not yet fetched")
def test_market_decisions_and_backtest_contracts():
    r_ov = client.get("/api/v1/market/overview")
    assert r_ov.status_code == 200
    assert r_ov.json()["symbol"] == "SPY"

    r_dec = client.get("/api/v1/decisions/latest")
    assert r_dec.status_code == 200
    d = r_dec.json()["decision"]
    assert d["decision"] in ("BUY", "SELL", "STAY OUT")
    assert len(d["factor_contributions"]) == 5

    # Holdout MUST be blocked unless unlock_holdout=true
    r_lock = client.post("/api/v1/backtest/run", json={"split": "holdout", "unlock_holdout": False})
    assert r_lock.status_code == 403

    # Validation run succeeds with metrics and benchmarks
    r_val = client.post("/api/v1/backtest/run", json={"split": "val"})
    assert r_val.status_code == 200
    vb = r_val.json()
    assert "sharpe_ratio" in vb["metrics"]
    assert "spy_buy_hold" in vb["benchmark_metrics"]

    # Invalid weights (don't sum to 1.0) rejected cleanly
    r_bad = client.post(
        "/api/v1/backtest/run",
        json={"split": "val", "strategy_override": {"factors": {"weights": {"F1_trend_efficiency": 0.9}}}},
    )
    assert r_bad.status_code == 422

    # Config endpoint exposes metadata
    r_cfg = client.get("/api/v1/config/default")
    assert r_cfg.status_code == 200
    assert len(r_cfg.json()["factor_metadata"]) == 5

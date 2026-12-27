"""Backtester accounting invariant tests."""

from __future__ import annotations

import pandas as pd
import pytest

from app.config_loader import load_default_config
from app.engine.backtester import run_backtest
from app.factors.registry import compute_all_factors
from tests.test_factors import make_synthetic_market
from tests.test_risk_and_costs import _const_factors


def test_all_cash_zero_trades_flat_equity():
    cfg = load_default_config()
    df = make_synthetic_market(300)
    fos = _const_factors(df.index, score=0.0)
    res = run_backtest(df, fos, cfg, df.index[220].strftime("%Y-%m-%d"), df.index[-1].strftime("%Y-%m-%d"))
    assert len(res.trades) == 0
    assert res.summary_stats["end_equity"] == pytest.approx(100_000.0, abs=1e-6)
    assert res.summary_stats["accounting_reconcile_diff"] == 0.0


def test_full_accounting_reconciliation_and_no_negative_cash():
    cfg = load_default_config()
    df = make_synthetic_market(600, seed=321)
    fos = compute_all_factors(df, cfg)
    res = run_backtest(df, fos, cfg, df.index[260].strftime("%Y-%m-%d"), df.index[-1].strftime("%Y-%m-%d"))
    assert abs(res.summary_stats["accounting_reconcile_diff"]) <= 0.10
    for row in res.equity_curve:
        assert row["cash"] >= -0.01, f"Negative cash on {row['date']}: {row['cash']}"
        assert row["equity"] > 0

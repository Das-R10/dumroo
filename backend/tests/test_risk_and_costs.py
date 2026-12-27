"""Unit tests for RiskEngine sizing, CostModel, gap-down stops, and DD breaker."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from app.config_loader import load_default_config
from app.engine.backtester import run_backtest
from app.engine.cost_model import CostModel
from app.engine.risk_engine import RiskEngine
from app.factors.base import FactorOutput


def _const_factors(dates: pd.DatetimeIndex, score: float) -> dict[str, FactorOutput]:
    out = {}
    for fid in ("F1_trend_efficiency", "F2_short_reversion", "F3_vol_regime", "F4_credit_appetite", "F5_aadi_divergence"):
        comps = {"term_ratio": pd.Series(0.88, index=dates)} if fid == "F3_vol_regime" else {}
        out[fid] = FactorOutput(
            factor_id=fid,
            score=pd.Series(score, index=dates),
            status=pd.Series("ok", index=dates, dtype="object"),
            components=comps,
            notes=pd.Series("const", index=dates, dtype="object"),
        )
    return out


def test_position_sizing_caps():
    cfg = load_default_config()
    re = RiskEngine(cfg["risk"], cfg["targets"])
    # Check deterministic math using explicit unit parameters
    plan = re.size_position(
        equity=100_000.0,
        available_cash=100_000.0,
        entry_price=600.0,
        atr_14=7.50,
        realized_vol_20=0.15,
        adjusted_score=0.65,
        direction=1,
    )
    expected_stop_dist = cfg["risk"]["atr_stop_multiplier"] * 7.50
    expected_risk_cap = int((100_000.0 * cfg["risk"]["max_risk_per_trade"]) // expected_stop_dist)
    assert plan.n_risk_cap == expected_risk_cap
    assert plan.n_vol_cap == 133
    assert plan.n_notional_cap == 158
    assert plan.shares == min(expected_risk_cap, 133, 158)
    assert plan.dollar_risk_at_stop <= 100_000.0 * cfg["risk"]["max_risk_per_trade"] + 0.01


def test_cost_model_dynamic_and_flat_bps():
    cfg = load_default_config()
    cm = CostModel(cfg["costs"])
    f_buy = cm.compute_fill("BUY", 100, 500.0, atr_pct=0.01, atr_pct_median=0.01)
    assert f_buy.fill_price > 500.0
    assert f_buy.commission == pytest.approx(1.00)
    assert f_buy.regulatory_fees == 0.0

    f_sell = cm.compute_fill("SELL", 100, 500.0, atr_pct=0.03, atr_pct_median=0.01)
    assert f_sell.slippage_bps > f_buy.slippage_bps
    assert f_sell.regulatory_fees > 0.0

    cm_flat = CostModel(cfg["costs"], flat_round_trip_bps=10.0)
    fb = cm_flat.compute_fill("BUY", 100, 500.0)
    assert fb.slippage_bps == pytest.approx(5.0)
    assert fb.commission == 0.0


def test_gap_down_stop_fills_at_open_worse_than_stop():
    cfg = load_default_config()
    cfg["costs"]["slippage_base_bps"] = 0.0
    cfg["costs"]["slippage_atr_coeff_bps"] = 0.0
    cfg["costs"]["commission_min"] = 0.0
    cfg["costs"]["commission_per_share"] = 0.0
    cfg["costs"]["sec_fee_rate_sell"] = 0.0
    cfg["costs"]["finra_taf_per_share_sell"] = 0.0

    dates = pd.bdate_range("2024-01-02", periods=30)
    px = np.full(30, 100.0)
    df = pd.DataFrame(
        {
            "open": px,
            "high": px + 1.0,
            "low": px - 1.0,
            "close": px,
            "adj_close": px,
            "adj_open": px,
            "adj_high": px + 1.0,
            "adj_low": px - 1.0,
            "volume": 1e7,
            "vix": 15.0,
            "vix3m": 17.0,
            "hyg_adj_close": 80.0,
            "ief_adj_close": 100.0,
            "epu": 100.0,
            "epu_staleness_days": 0,
        },
        index=dates,
    )
    # Day 22 gaps WAY below stop (~96) down to 85!
    df.iloc[22, df.columns.get_loc("adj_open")] = 85.0
    df.iloc[22, df.columns.get_loc("adj_high")] = 86.0
    df.iloc[22, df.columns.get_loc("adj_low")] = 84.0
    df.iloc[22, df.columns.get_loc("adj_close")] = 85.5

    fos = _const_factors(dates, score=0.80)
    res = run_backtest(df, fos, cfg, dates[20].strftime("%Y-%m-%d"), dates[-1].strftime("%Y-%m-%d"), include_benchmarks=False)
    gap_trades = [t for t in res.trades if t["exit_reason"] == "GAP_STOP_LOSS"]
    assert len(gap_trades) == 1
    assert gap_trades[0]["exit_fill_price"] == pytest.approx(85.0, abs=1e-4)
    assert res.summary_stats["accounting_reconcile_diff"] == pytest.approx(0.0, abs=0.05)


def test_dual_touch_bar_picks_stop_loss_first():
    cfg = load_default_config()
    cfg["risk"]["enable_take_profit_cap"] = True
    cfg["risk"]["take_profit_r_multiple"] = 2.0
    cfg["costs"]["slippage_base_bps"] = 0.0
    cfg["costs"]["slippage_atr_coeff_bps"] = 0.0

    dates = pd.bdate_range("2024-01-02", periods=30)
    df = pd.DataFrame(
        {
            "open": 100.0,
            "high": 101.0,
            "low": 99.0,
            "close": 100.0,
            "adj_close": 100.0,
            "adj_open": 100.0,
            "adj_high": 101.0,
            "adj_low": 99.0,
            "volume": 1e7,
            "vix": 15.0,
            "vix3m": 17.0,
            "hyg_adj_close": 80.0,
            "ief_adj_close": 100.0,
            "epu": 100.0,
            "epu_staleness_days": 0,
        },
        index=dates,
    )
    # Day 22 swings wildly through BOTH stop (~96) AND take profit (~108)
    df.iloc[22, df.columns.get_loc("adj_high")] = 115.0
    df.iloc[22, df.columns.get_loc("adj_low")] = 88.0

    fos = _const_factors(dates, score=0.80)
    res = run_backtest(df, fos, cfg, dates[20].strftime("%Y-%m-%d"), dates[-1].strftime("%Y-%m-%d"), include_benchmarks=False)
    assert res.trades[0]["exit_reason"] == "STOP_LOSS"

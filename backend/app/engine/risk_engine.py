"""Risk management, position sizing, drawdown circuit breakers, and profit targets."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict

import numpy as np


@dataclass(frozen=True)
class PositionPlan:
    """Detailed share-sizing output explaining which cap bound the position."""

    shares: int
    notional: float
    pct_equity: float
    initial_stop_price: float
    take_profit_price: float | None
    stop_distance: float
    dollar_risk_at_stop: float
    risk_pct_equity: float
    n_risk_cap: int
    n_vol_cap: int
    n_notional_cap: int
    conviction_mult: float
    binding_cap: str


class RiskEngine:
    """Capital-preservation-first sizing & limit engine."""

    def __init__(self, risk_cfg: Dict[str, Any], targets_cfg: Dict[str, Any]):
        self.risk_cfg = risk_cfg
        self.targets_cfg = targets_cfg

    def effective_risk_per_trade(
        self,
        soft_dd_active: bool,
        monthly_protection_active: bool,
    ) -> float:
        base = float(self.risk_cfg["max_risk_per_trade"])
        if soft_dd_active or monthly_protection_active:
            return base * 0.5
        return base

    def size_position(
        self,
        equity: float,
        available_cash: float,
        entry_price: float,
        atr_14: float,
        realized_vol_20: float,
        adjusted_score: float,
        direction: int = 1,          # +1 long, -1 short
        soft_dd_active: bool = False,
        monthly_protection_active: bool = False,
    ) -> PositionPlan:
        """Compute share count as min(risk_cap, vol_target_cap, notional_cap) * conviction."""
        if equity <= 0 or entry_price <= 0 or np.isnan(atr_14) or atr_14 <= 0:
            return PositionPlan(0, 0.0, 0.0, 0.0, None, 0.0, 0.0, 0.0, 0, 0, 0, 0.0, "invalid_inputs")

        k_stop = float(self.risk_cfg["atr_stop_multiplier"])
        stop_dist = k_stop * atr_14
        r_max = self.effective_risk_per_trade(soft_dd_active, monthly_protection_active)

        n_risk = int(math.floor((equity * r_max) / stop_dist))

        vol_target = float(self.risk_cfg["vol_target_annual"])
        vol_floor = float(self.risk_cfg["vol_floor_annual"])
        rv = vol_floor if (np.isnan(realized_vol_20) or realized_vol_20 <= 0) else max(realized_vol_20, vol_floor)
        vol_weight = min(1.0, vol_target / rv)
        n_vol = int(math.floor((equity * vol_weight) / entry_price))

        max_pos_pct = float(self.risk_cfg["max_position_pct"])
        n_cap = int(math.floor((equity * max_pos_pct) / entry_price))

        cap_map = {"risk_cap": n_risk, "vol_target_cap": n_vol, "notional_cap": n_cap}
        binding_cap = min(cap_map, key=cap_map.get)  # type: ignore[arg-type]
        base_shares = max(0, cap_map[binding_cap])

        c_floor = float(self.risk_cfg.get("conviction_floor", 0.50))
        c_low = float(self.risk_cfg.get("conviction_low_score", 0.15))
        c_span = float(self.risk_cfg.get("conviction_span", 0.50))
        conv_mult = float(np.clip((abs(adjusted_score) - c_low) / c_span, c_floor, 1.0))

        shares = int(math.floor(base_shares * conv_mult))
        # Ensure long orders never exceed available cash (leaving slight buffer for fees/slippage)
        if direction > 0 and available_cash > 0:
            max_cash_shares = int(math.floor((available_cash * 0.995) / entry_price))
            if max_cash_shares < shares:
                shares = max(0, max_cash_shares)
                binding_cap = "cash_buffer"

        if direction > 0:
            stop_px = max(0.01, entry_price - stop_dist)
            tp_px = (
                entry_price + float(self.risk_cfg["take_profit_r_multiple"]) * stop_dist
                if self.risk_cfg.get("enable_take_profit_cap", False)
                else None
            )
        else:
            stop_px = entry_price + stop_dist
            tp_px = (
                max(0.01, entry_price - float(self.risk_cfg["take_profit_r_multiple"]) * stop_dist)
                if self.risk_cfg.get("enable_take_profit_cap", False)
                else None
            )

        notional = shares * entry_price
        dollar_risk = shares * stop_dist
        return PositionPlan(
            shares=shares,
            notional=round(notional, 2),
            pct_equity=round((notional / equity) * 100.0, 2) if equity > 0 else 0.0,
            initial_stop_price=round(stop_px, 4),
            take_profit_price=round(tp_px, 4) if tp_px is not None else None,
            stop_distance=round(stop_dist, 4),
            dollar_risk_at_stop=round(dollar_risk, 2),
            risk_pct_equity=round((dollar_risk / equity) * 100.0, 3) if equity > 0 else 0.0,
            n_risk_cap=n_risk,
            n_vol_cap=n_vol,
            n_notional_cap=n_cap,
            conviction_mult=round(conv_mult, 4),
            binding_cap=binding_cap,
        )

    def update_trailing_stop(
        self,
        current_stop: float,
        close_price: float,
        atr_14: float,
        direction: int,
        monthly_protection_active: bool,
    ) -> float:
        """Ratchet trailing stop favorably only (never loosen risk)."""
        if np.isnan(atr_14) or atr_14 <= 0:
            return current_stop
        mult = (
            float(self.risk_cfg["atr_trail_tight_multiplier"])
            if monthly_protection_active
            else float(self.risk_cfg["atr_trail_multiplier"])
        )
        if direction > 0:
            candidate = close_price - mult * atr_14
            return max(current_stop, candidate)
        else:
            candidate = close_price + mult * atr_14
            return min(current_stop, candidate)

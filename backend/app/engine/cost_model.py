"""Transaction cost, regulatory fee, and dynamic ATR-scaled slippage model."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict

import numpy as np


@dataclass(frozen=True)
class FillCostBreakdown:
    """Explicit execution price & fee breakdown for a single order fill."""

    reference_price: float
    fill_price: float
    slippage_bps: float
    slippage_cost: float
    commission: float
    regulatory_fees: float
    total_cost: float


class CostModel:
    """IBKR Pro-style US equity/ETF cost schedule with dynamic vol slippage.

    Supports flat round-trip bps override for cost sensitivity stress sweeps.
    """

    def __init__(self, costs_cfg: Dict[str, Any], flat_round_trip_bps: float | None = None):
        self.cfg = costs_cfg
        self.flat_round_trip_bps = flat_round_trip_bps

    def estimate_slippage_bps(self, atr_pct: float, atr_pct_median: float) -> float:
        """Per-side slippage in bps scaled by current volatility vs. 252d median."""
        if self.flat_round_trip_bps is not None:
            return float(self.flat_round_trip_bps) / 2.0
        base = float(self.cfg.get("slippage_base_bps", 0.5))
        coeff = float(self.cfg.get("slippage_atr_coeff_bps", 0.75))
        lo = float(self.cfg.get("slippage_atr_ratio_min", 0.5))
        hi = float(self.cfg.get("slippage_atr_ratio_max", 4.0))
        if np.isnan(atr_pct) or np.isnan(atr_pct_median) or atr_pct_median <= 0:
            ratio = 1.0
        else:
            ratio = float(np.clip(atr_pct / atr_pct_median, lo, hi))
        return base + coeff * ratio

    def compute_fill(
        self,
        side: str,          # "BUY" | "SELL"
        shares: int,
        ref_price: float,
        atr_pct: float = float("nan"),
        atr_pct_median: float = float("nan"),
    ) -> FillCostBreakdown:
        if shares <= 0:
            return FillCostBreakdown(ref_price, ref_price, 0.0, 0.0, 0.0, 0.0, 0.0)

        slip_bps = self.estimate_slippage_bps(atr_pct, atr_pct_median)
        slip_frac = slip_bps / 10000.0
        if side == "BUY":
            fill_price = ref_price * (1.0 + slip_frac)
        elif side == "SELL":
            fill_price = ref_price * (1.0 - slip_frac)
        else:
            raise ValueError(f"Invalid side: {side}")

        slip_cost = abs(fill_price - ref_price) * shares
        notional = fill_price * shares

        if self.flat_round_trip_bps is not None:
            # Flat stress-sweep mode bundles commission + fees + slippage into exact bps
            commission = 0.0
            reg_fees = 0.0
        else:
            per_sh = float(self.cfg.get("commission_per_share", 0.005))
            c_min = float(self.cfg.get("commission_min", 1.00))
            c_max_pct = float(self.cfg.get("commission_max_pct", 0.01))
            commission = min(max(c_min, per_sh * shares), c_max_pct * notional)

            if side == "SELL":
                sec_rate = float(self.cfg.get("sec_fee_rate_sell", 0.0000278))
                taf_per_sh = float(self.cfg.get("finra_taf_per_share_sell", 0.000166))
                taf_cap = float(self.cfg.get("finra_taf_max_sell", 8.30))
                reg_fees = notional * sec_rate + min(taf_cap, taf_per_sh * shares)
            else:
                reg_fees = 0.0

        total_cost = slip_cost + commission + reg_fees
        return FillCostBreakdown(
            reference_price=float(ref_price),
            fill_price=float(fill_price),
            slippage_bps=float(slip_bps),
            slippage_cost=float(slip_cost),
            commission=float(commission),
            regulatory_fees=float(reg_fees),
            total_cost=float(total_cost),
        )

"""Explainable 5-factor decision engine with conflict damping & hysteresis."""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd

from app.factors.base import FactorOutput
from app.factors.registry import FACTOR_REGISTRY


class DecisionEngine:
    """Combines F1..F5 scores into BUY / SELL / STAY OUT + full audit reasons."""

    def __init__(self, cfg: Dict[str, Any]):
        self.cfg = cfg
        self.weights: Dict[str, float] = dict(cfg["factors"]["weights"])
        self.enabled: Dict[str, bool] = dict(cfg["factors"].get("enabled", {}))
        self.renorm_stale: bool = bool(cfg["factors"].get("renormalize_stale", False))
        self.max_stale_allowed: int = int(cfg["factors"].get("max_stale_factors_allowed", 1))
        self.position_mode: str = str(cfg["meta"].get("position_mode", "long_only"))
        self.dec = cfg["decision"]
        self.vix_veto_ratio = float(cfg["factors"]["params"]["F3_vol_regime"].get("backwardation_veto", 1.05))

    def score_bar(
        self,
        dt: pd.Timestamp,
        factor_outputs: Dict[str, FactorOutput],
        vix_term_ratio: float | None = None,
    ) -> Dict[str, Any]:
        """Compute composite score, conflict damping, confidence, and contributions."""
        active_ids = [fid for fid in FACTOR_REGISTRY if self.enabled.get(fid, True)]
        stale_ids: List[str] = []
        warmup_ids: List[str] = []
        entries: List[Dict[str, Any]] = []

        valid_weight_sum = 0.0
        for fid in active_ids:
            fo = factor_outputs[fid]
            st = str(fo.status.at[dt])
            if st == "stale_neutral":
                stale_ids.append(fid)
            elif st == "warmup":
                warmup_ids.append(fid)
            else:
                valid_weight_sum += self.weights.get(fid, 0.0)

        # Normalize only if some factors are explicitly disabled (ablation!),
        # NOT for stale factors unless renormalize_stale=True.
        enabled_weight_sum = sum(self.weights.get(fid, 0.0) for fid in active_ids)
        if enabled_weight_sum <= 0:
            raise ValueError("Sum of enabled factor weights must be > 0")

        raw_score = 0.0
        eff_weights: Dict[str, float] = {}
        for fid in active_ids:
            fo = factor_outputs[fid]
            spec = FACTOR_REGISTRY[fid]
            st = str(fo.status.at[dt])
            base_w = self.weights.get(fid, 0.0) / enabled_weight_sum
            if st == "stale_neutral" and self.renorm_stale and valid_weight_sum > 0:
                w = 0.0
            elif self.renorm_stale and valid_weight_sum > 0:
                w = (self.weights.get(fid, 0.0) / valid_weight_sum) if st == "ok" else 0.0
            else:
                w = base_w

            raw_val = 0.0 if st in ("stale_neutral", "warmup") else float(fo.score.at[dt])
            contrib = w * raw_val
            raw_score += contrib
            eff_weights[fid] = w
            entries.append({
                "factor_id": fid,
                "short_code": spec.short_code,
                "name": spec.name,
                "dimension": spec.dimension,
                "is_original": spec.is_original,
                "raw_score": round(raw_val, 4),
                "weight": round(w, 4),
                "contribution": round(contrib, 4),
                "status": st,
                "note": str(fo.notes.at[dt]),
            })

        # Weighted dispersion & agreement
        var = sum(
            e["weight"] * (e["raw_score"] - raw_score) ** 2
            for e in entries
            if e["status"] == "ok"
        )
        disp = float(np.sqrt(max(0.0, var)))
        agreement = float(np.clip(1.0 - disp, 0.0, 1.0))

        # Directional conflict weight
        sign_c = np.sign(raw_score)
        opp_cutoff = float(self.dec["opposing_conviction_cutoff"])
        opp_weight = 0.0
        if sign_c != 0:
            opp_weight = sum(
                e["weight"]
                for e in entries
                if e["status"] == "ok"
                and abs(e["raw_score"]) > opp_cutoff
                and np.sign(e["raw_score"]) == -sign_c
            )

        c_start = float(self.dec["conflict_start_weight"])
        c_slope = float(self.dec["conflict_slope"])
        c_min = float(self.dec["conflict_min_multiplier"])
        kappa = float(np.clip(1.0 - c_slope * max(0.0, opp_weight - c_start), c_min, 1.0))

        # Core pillar disagreement veto (F1 Trend vs F3 Volatility)
        veto_thr = float(self.dec["core_veto_threshold"])
        f1_s = float(factor_outputs["F1_trend_efficiency"].score.at[dt]) if self.enabled.get("F1_trend_efficiency", True) else 0.0
        f3_s = float(factor_outputs["F3_vol_regime"].score.at[dt]) if self.enabled.get("F3_vol_regime", True) else 0.0
        f1_ok = str(factor_outputs["F1_trend_efficiency"].status.at[dt]) == "ok" and self.enabled.get("F1_trend_efficiency", True)
        f3_ok = str(factor_outputs["F3_vol_regime"].status.at[dt]) == "ok" and self.enabled.get("F3_vol_regime", True)
        regime_conflict = bool(
            f1_ok and f3_ok and np.sign(f1_s) != np.sign(f3_s) and abs(f1_s) > veto_thr and abs(f3_s) > veto_thr
        )

        # VIX backwardation stress gate
        vix_veto = bool(
            self.enabled.get("F3_vol_regime", True)
            and vix_term_ratio is not None
            and not np.isnan(vix_term_ratio)
            and vix_term_ratio > self.vix_veto_ratio
        )

        adjusted_score = float(np.clip(kappa * raw_score, -1.0, 1.0))
        confidence = float(np.clip(abs(adjusted_score) * (0.50 + 0.50 * agreement), 0.0, 1.0))

        too_many_stale = len(stale_ids) > self.max_stale_allowed
        insufficient_warmup = len(warmup_ids) >= len(active_ids)

        return {
            "date": dt.strftime("%Y-%m-%d"),
            "raw_score": round(raw_score, 4),
            "conflict_multiplier": round(kappa, 4),
            "opposing_weight": round(opp_weight, 4),
            "adjusted_score": round(adjusted_score, 4),
            "agreement": round(agreement, 4),
            "confidence": round(confidence, 4),
            "regime_conflict": regime_conflict,
            "vix_backwardation_veto": vix_veto,
            "stale_factors": stale_ids,
            "warmup_factors": warmup_ids,
            "too_many_stale": too_many_stale,
            "insufficient_warmup": insufficient_warmup,
            "factor_contributions": entries,
        }

    def decide(
        self,
        scored: Dict[str, Any],
        current_pos: int,               # >0 long, 0 flat, <0 short
        days_held: int = 0,
        gates_override: List[str] | None = None,
        buy_threshold_override: float | None = None,
    ) -> Dict[str, Any]:
        """Apply hysteresis state machine & hard safety gates to emit final decision."""
        adj = float(scored["adjusted_score"])
        buy_thr = float(buy_threshold_override if buy_threshold_override is not None else self.dec["buy_entry_threshold"])
        sell_warn = float(self.dec["sell_warning_threshold"])
        long_exit = float(self.dec["long_exit_threshold"])
        short_entry = float(self.dec.get("short_entry_threshold", -0.35))
        short_exit = float(self.dec.get("short_exit_threshold", 0.10))
        min_hold = int(self.dec.get("min_hold_days", 2))

        gates: List[str] = list(gates_override or [])
        if scored["too_many_stale"]:
            gates.append("data_quality_halt")
        if scored["insufficient_warmup"]:
            gates.append("warmup_incomplete")
        if scored["vix_backwardation_veto"]:
            gates.append("vix_backwardation_veto")
        if scored["regime_conflict"]:
            gates.append("core_pillar_conflict_f1_f3")

        entry_blocked = len(gates) > 0

        if current_pos == 0:
            if adj >= buy_thr and not entry_blocked:
                decision, action = "BUY", "OPEN_LONG"
            elif adj <= short_entry and self.position_mode == "long_short" and not entry_blocked:
                decision, action = "SELL", "OPEN_SHORT"
            elif adj <= sell_warn:
                decision = "SELL"
                action = "STAY_FLAT_BEARISH" if self.position_mode == "long_only" else "STAY_FLAT_BLOCKED"
            else:
                decision, action = "STAY OUT", "STAY_FLAT"
        elif current_pos > 0:
            if adj <= long_exit and days_held >= min_hold:
                decision, action = "SELL", "CLOSE_LONG"
            else:
                decision, action = "BUY", "HOLD_LONG"
        else:  # current_pos < 0 (long_short mode only)
            if adj >= short_exit and days_held >= min_hold:
                decision, action = "BUY", "CLOSE_SHORT"
            else:
                decision, action = "SELL", "HOLD_SHORT"

        summary = self._build_reason(decision, action, scored, buy_thr, long_exit, gates)
        return {
            **scored,
            "decision": decision,
            "action": action,
            "buy_threshold_used": round(buy_thr, 4),
            "gates_triggered": gates,
            "summary_reason": summary,
        }

    def _build_reason(
        self,
        decision: str,
        action: str,
        scored: Dict[str, Any],
        buy_thr: float,
        long_exit: float,
        gates: List[str],
    ) -> str:
        adj = scored["adjusted_score"]
        contribs: List[Dict[str, Any]] = scored["factor_contributions"]
        ranked = sorted(contribs, key=lambda x: abs(x["contribution"]), reverse=True)
        top_pos = [c for c in ranked if c["contribution"] > 0.01][:2]
        top_neg = [c for c in ranked if c["contribution"] < -0.01][:2]

        drivers: List[str] = []
        if top_pos:
            drivers.append("supported by " + ", ".join(f"{c['short_code']} ({c['contribution']:+.2f})" for c in top_pos))
        if top_neg:
            drivers.append("offset by " + ", ".join(f"{c['short_code']} ({c['contribution']:+.2f})" for c in top_neg))
        driver_txt = "; ".join(drivers) if drivers else "balanced/muted factor inputs"

        if action == "OPEN_LONG":
            return f"BUY (OPEN_LONG): score {adj:+.2f} >= {buy_thr:+.2f} with no veto gates; {driver_txt}."
        if action == "HOLD_LONG":
            return f"BUY (HOLD_LONG): staying long while score {adj:+.2f} > exit {long_exit:+.2f} (hysteresis); {driver_txt}."
        if action == "CLOSE_LONG":
            return f"SELL (CLOSE_LONG): score {adj:+.2f} <= {long_exit:+.2f} exit threshold; {driver_txt}."
        if action == "OPEN_SHORT":
            return f"SELL (OPEN_SHORT): bearish score {adj:+.2f}; {driver_txt}."
        if action == "HOLD_SHORT":
            return f"SELL (HOLD_SHORT): maintaining short stance ({adj:+.2f}); {driver_txt}."
        if action == "CLOSE_SHORT":
            return f"BUY (CLOSE_SHORT): short exit triggered ({adj:+.2f}); {driver_txt}."
        if action == "STAY_FLAT_BEARISH":
            return f"SELL (STAY_FLAT_BEARISH): bearish regime ({adj:+.2f}); long-only mode holds cash; {driver_txt}."
        if gates:
            gate_txt = ", ".join(gates)
            return f"STAY OUT (gated by {gate_txt}): score {adj:+.2f}; preserving capital in cash; {driver_txt}."
        return f"STAY OUT (STAY_FLAT): score {adj:+.2f} inside neutral band; {driver_txt}."

    def evaluate_series_standalone(
        self,
        df: pd.DataFrame,
        factor_outputs: Dict[str, FactorOutput],
    ) -> List[Dict[str, Any]]:
        """Evaluate every date assuming flat stance (useful for pure signal explorer)."""
        out: List[Dict[str, Any]] = []
        vix_ratios = factor_outputs["F3_vol_regime"].components.get("term_ratio")
        for dt in df.index:
            vr = float(vix_ratios.at[dt]) if (vix_ratios is not None and pd.notna(vix_ratios.at[dt])) else None
            scored = self.score_bar(dt, factor_outputs, vix_term_ratio=vr)
            out.append(self.decide(scored, current_pos=0, days_held=0))
        return out

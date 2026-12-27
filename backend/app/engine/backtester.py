"""Deterministic daily stateful backtesting engine (next-open fills, zero leakage)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from app.engine.cost_model import CostModel
from app.engine.decision_engine import DecisionEngine
from app.engine.risk_engine import RiskEngine
from app.factors.base import FactorOutput, build_base_indicators


@dataclass
class BacktestResult:
    equity_curve: List[Dict[str, Any]]
    trades: List[Dict[str, Any]]
    decisions: List[Dict[str, Any]]
    benchmarks: Dict[str, List[Dict[str, Any]]]
    open_position: Optional[Dict[str, Any]]
    summary_stats: Dict[str, Any]
    target_audit: Dict[str, Any]


def run_backtest(
    df: pd.DataFrame,
    factor_outputs: Dict[str, FactorOutput],
    cfg: Dict[str, Any],
    start_date: str,
    end_date: str,
    flat_round_trip_bps: Optional[float] = None,
    include_benchmarks: bool = True,
) -> BacktestResult:
    """Execute strictly causal next-open backtest over [start_date, end_date].

    Execution invariants:
    - Signal on day t uses only data <= close[t]; order executes at adj_open[t+1].
    - Gap-down open below stop fills at adj_open[t+1] (worse than stop!), not fake stop price.
    - If both stop-loss and take-profit lie inside [low, high], stop fills FIRST.
    - Equity reconciliation holds exactly:
        equity_end == initial_capital + sum(closed_net_pnl) + open_unrealized_pnl + cash_yield
    """
    indicators = build_base_indicators(df, cfg)
    decision_engine = DecisionEngine(cfg)
    risk_engine = RiskEngine(cfg["risk"], cfg["targets"])
    cost_model = CostModel(cfg["costs"], flat_round_trip_bps=flat_round_trip_bps)

    initial_capital = float(cfg["meta"]["initial_capital"])
    cash_yield_annual = float(cfg["meta"].get("cash_yield_annual", 0.0))
    short_borrow_annual = float(cfg["costs"].get("short_borrow_annual", 0.005))
    risk_cfg = cfg["risk"]
    tgt_cfg = cfg["targets"]
    dec_cfg = cfg["decision"]

    dates = df.index
    eval_mask = (dates >= pd.Timestamp(start_date)) & (dates <= pd.Timestamp(end_date))
    eval_indices = np.where(eval_mask)[0]
    if len(eval_indices) == 0:
        raise ValueError(f"No trading days in requested window {start_date} .. {end_date}")

    vix_ratios = factor_outputs["F3_vol_regime"].components.get("term_ratio")

    cash = initial_capital
    pos_qty = 0                    # + long, 0 flat, - short
    entry_price = 0.0
    entry_ref_price = 0.0
    entry_comm = 0.0
    entry_slip = 0.0
    entry_date = ""
    entry_idx = -1
    entry_reason = ""
    initial_stop_dist = 0.0
    stop_price = 0.0
    take_profit_price: Optional[float] = None
    entry_sizing_note: Dict[str, Any] = {}

    peak_equity = initial_capital
    prev_day_equity = initial_capital
    week_start_equity = initial_capital
    month_start_equity = initial_capital
    cur_week_key = None
    cur_month_key = None

    daily_halt_until_idx = -1
    weekly_halt_key = None
    stop_cooldown_until_idx = -1
    hard_dd_locked = False
    hard_dd_lock_until_idx = -1
    recovery_streak = 0
    monthly_protection_active = False
    monthly_cap_active = False
    monthly_protection_days = 0
    monthly_cap_days = 0
    soft_dd_days = 0
    hard_dd_events = 0
    cash_yield_total = 0.0
    borrow_cost_total = 0.0

    pending_action: Optional[str] = None
    pending_reason: str = ""
    pending_adj_score: float = 0.0
    pending_prev_atr: float = float("nan")
    pending_prev_rvol: float = float("nan")
    pending_prev_atr_pct: float = float("nan")
    pending_prev_atr_med: float = float("nan")
    pending_soft_dd: bool = False
    pending_month_prot: bool = False

    equity_curve: List[Dict[str, Any]] = []
    trades: List[Dict[str, Any]] = []
    decisions: List[Dict[str, Any]] = []

    def close_position(
        dt_str: str,
        idx: int,
        ref_px: float,
        exit_reason: str,
        atr_pct_val: float,
        atr_med_val: float,
    ) -> float:
        nonlocal cash, pos_qty, entry_price, entry_ref_price, entry_comm, entry_slip
        nonlocal entry_date, entry_idx, entry_reason, initial_stop_dist, stop_price, take_profit_price
        nonlocal stop_cooldown_until_idx, entry_sizing_note

        abs_qty = abs(pos_qty)
        direction = 1 if pos_qty > 0 else -1
        exit_side = "SELL" if direction > 0 else "BUY"
        fill = cost_model.compute_fill(exit_side, abs_qty, ref_px, atr_pct_val, atr_med_val)

        if direction > 0:
            cash += abs_qty * fill.fill_price - fill.commission - fill.regulatory_fees
            gross_pnl = abs_qty * (fill.reference_price - entry_ref_price)
            net_pnl = abs_qty * (fill.fill_price - entry_ref_price) - entry_comm - entry_slip - fill.commission - fill.regulatory_fees
            # Wait: double-check!
            # cash delta for round trip:
            #   buy:  -qty * (entry_ref + entry_slip_per_sh) - entry_comm
            #   sell: +qty * (exit_ref  - exit_slip_per_sh)  - exit_comm - exit_reg
            # sum = qty * (exit_fill - entry_fill) - entry_comm - exit_comm - exit_reg!
            # Notice entry_fill = entry_ref + entry_slip_per_sh, so net_pnl EXACTLY matches cash delta!
            net_pnl = (abs_qty * (fill.fill_price - entry_price)) - entry_comm - fill.commission - fill.regulatory_fees
        else:
            cash -= abs_qty * fill.fill_price + fill.commission + fill.regulatory_fees
            gross_pnl = abs_qty * (entry_ref_price - fill.reference_price)
            net_pnl = (abs_qty * (entry_price - fill.fill_price)) - entry_comm - fill.commission - fill.regulatory_fees

        total_cost = entry_comm + entry_slip + fill.commission + fill.slippage_cost + fill.regulatory_fees
        denom_risk = abs_qty * initial_stop_dist if initial_stop_dist > 0 else 1.0
        r_mult = net_pnl / denom_risk
        entry_cost_basis = abs_qty * entry_price
        ret_pct = (net_pnl / entry_cost_basis) * 100.0 if entry_cost_basis > 0 else 0.0

        trades.append({
            "trade_id": len(trades) + 1,
            "direction": "LONG" if direction > 0 else "SHORT",
            "entry_date": entry_date,
            "exit_date": dt_str,
            "shares": abs_qty,
            "entry_ref_price": round(entry_ref_price, 4),
            "entry_fill_price": round(entry_price, 4),
            "exit_ref_price": round(ref_px, 4),
            "exit_fill_price": round(fill.fill_price, 4),
            "gross_pnl": round(gross_pnl, 2),
            "net_pnl": round(net_pnl, 2),
            "return_pct": round(ret_pct, 3),
            "r_multiple": round(r_mult, 3),
            "total_cost": round(total_cost, 2),
            "commission_and_fees": round(entry_comm + fill.commission + fill.regulatory_fees, 2),
            "slippage_cost": round(entry_slip + fill.slippage_cost, 2),
            "hold_days": int(idx - entry_idx),
            "exit_reason": exit_reason,
            "entry_reason": entry_reason,
            "binding_cap": entry_sizing_note.get("binding_cap", ""),
        })

        if exit_reason in ("STOP_LOSS", "GAP_STOP_LOSS", "HARD_DD_LIQUIDATION"):
            stop_cooldown_until_idx = idx + int(dec_cfg.get("stop_cooldown_days", 3))

        pos_qty = 0
        entry_price = 0.0
        entry_ref_price = 0.0
        entry_comm = 0.0
        entry_slip = 0.0
        entry_date = ""
        entry_idx = -1
        entry_reason = ""
        initial_stop_dist = 0.0
        stop_price = 0.0
        take_profit_price = None
        entry_sizing_note = {}
        return net_pnl

    for pos_in_eval, idx in enumerate(eval_indices):
        dt = dates[idx]
        dt_str = dt.strftime("%Y-%m-%d")
        week_key = (dt.isocalendar().year, dt.isocalendar().week)
        month_key = (dt.year, dt.month)

        if week_key != cur_week_key:
            cur_week_key = week_key
            week_start_equity = prev_day_equity
        if month_key != cur_month_key:
            cur_month_key = month_key
            month_start_equity = prev_day_equity
            monthly_protection_active = False
            monthly_cap_active = False

        o_px = float(df["adj_open"].iat[idx])
        h_px = float(df["adj_high"].iat[idx])
        l_px = float(df["adj_low"].iat[idx])
        c_px = float(df["adj_close"].iat[idx])
        atr_now = float(indicators["atr_14"].iat[idx]) if pd.notna(indicators["atr_14"].iat[idx]) else float("nan")
        rvol_now = float(indicators["realized_vol_20"].iat[idx]) if pd.notna(indicators["realized_vol_20"].iat[idx]) else float("nan")
        atr_pct_now = float(indicators["atr_pct"].iat[idx]) if pd.notna(indicators["atr_pct"].iat[idx]) else float("nan")
        atr_med_now = float(indicators["atr_pct_median_252"].iat[idx]) if pd.notna(indicators["atr_pct_median_252"].iat[idx]) else float("nan")

        # ── Step A: Execute queued t-1 signal at t Open ──────────────────────
        opened_today = False
        held_overnight = pos_qty != 0
        trade_event_today: Optional[str] = None

        if pending_action == "CLOSE_LONG" and pos_qty > 0:
            close_position(dt_str, idx, o_px, "SIGNAL_EXIT", pending_prev_atr_pct, pending_prev_atr_med)
            trade_event_today = "CLOSE_LONG"
        elif pending_action == "CLOSE_SHORT" and pos_qty < 0:
            close_position(dt_str, idx, o_px, "SIGNAL_EXIT", pending_prev_atr_pct, pending_prev_atr_med)
            trade_event_today = "CLOSE_SHORT"
        elif pending_action == "HARD_DD_LIQUIDATION" and pos_qty != 0:
            close_position(dt_str, idx, o_px, "HARD_DD_LIQUIDATION", pending_prev_atr_pct, pending_prev_atr_med)
            trade_event_today = "HARD_DD_LIQUIDATION"
        elif pending_action == "OPEN_LONG" and pos_qty == 0:
            plan = risk_engine.size_position(
                equity=prev_day_equity,
                available_cash=cash,
                entry_price=o_px,
                atr_14=pending_prev_atr,
                realized_vol_20=pending_prev_rvol,
                adjusted_score=pending_adj_score,
                direction=1,
                soft_dd_active=pending_soft_dd,
                monthly_protection_active=pending_month_prot,
            )
            qty = plan.shares
            if qty > 0:
                fill = cost_model.compute_fill("BUY", qty, o_px, pending_prev_atr_pct, pending_prev_atr_med)
                # Ensure no tiny negative cash from slippage/commission edge
                while qty > 0 and (qty * fill.fill_price + fill.commission) > cash:
                    qty -= 1
                    fill = cost_model.compute_fill("BUY", qty, o_px, pending_prev_atr_pct, pending_prev_atr_med)
            if qty > 0:
                cash -= qty * fill.fill_price + fill.commission
                pos_qty = qty
                entry_price = fill.fill_price
                entry_ref_price = o_px
                entry_comm = fill.commission
                entry_slip = fill.slippage_cost
                entry_date = dt_str
                entry_idx = idx
                entry_reason = pending_reason
                initial_stop_dist = plan.stop_distance
                stop_price = max(0.01, fill.fill_price - plan.stop_distance)
                take_profit_price = (
                    fill.fill_price + float(risk_cfg["take_profit_r_multiple"]) * plan.stop_distance
                    if risk_cfg.get("enable_take_profit_cap", False)
                    else None
                )
                entry_sizing_note = {"binding_cap": plan.binding_cap, "conviction_mult": plan.conviction_mult}
                opened_today = True
                held_overnight = False
                trade_event_today = "OPEN_LONG"
        elif pending_action == "OPEN_SHORT" and pos_qty == 0:
            plan = risk_engine.size_position(
                equity=prev_day_equity,
                available_cash=0.0,
                entry_price=o_px,
                atr_14=pending_prev_atr,
                realized_vol_20=pending_prev_rvol,
                adjusted_score=pending_adj_score,
                direction=-1,
                soft_dd_active=pending_soft_dd,
                monthly_protection_active=pending_month_prot,
            )
            qty = plan.shares
            if qty > 0:
                fill = cost_model.compute_fill("SELL", qty, o_px, pending_prev_atr_pct, pending_prev_atr_med)
                cash += qty * fill.fill_price - fill.commission - fill.regulatory_fees
                pos_qty = -qty
                entry_price = fill.fill_price
                entry_ref_price = o_px
                entry_comm = fill.commission + fill.regulatory_fees
                entry_slip = fill.slippage_cost
                entry_date = dt_str
                entry_idx = idx
                entry_reason = pending_reason
                initial_stop_dist = plan.stop_distance
                stop_price = fill.fill_price + plan.stop_distance
                take_profit_price = (
                    max(0.01, fill.fill_price - float(risk_cfg["take_profit_r_multiple"]) * plan.stop_distance)
                    if risk_cfg.get("enable_take_profit_cap", False)
                    else None
                )
                entry_sizing_note = {"binding_cap": plan.binding_cap, "conviction_mult": plan.conviction_mult}
                opened_today = True
                held_overnight = False
                trade_event_today = "OPEN_SHORT"

        pending_action = None

        # ── Step B: Conservative Intrabar Stop-Loss / Take-Profit ────────────
        if pos_qty > 0:
            if held_overnight and o_px <= stop_price:
                close_position(dt_str, idx, o_px, "GAP_STOP_LOSS", atr_pct_now, atr_med_now)
                trade_event_today = "GAP_STOP_LOSS"
            else:
                stop_hit = l_px <= stop_price
                tp_hit = take_profit_price is not None and h_px >= take_profit_price
                # Worst-case conservative ordering: stop ALWAYS wins dual-touch bars
                if stop_hit:
                    close_position(dt_str, idx, stop_price, "STOP_LOSS", atr_pct_now, atr_med_now)
                    trade_event_today = "STOP_LOSS"
                elif tp_hit and take_profit_price is not None:
                    close_position(dt_str, idx, take_profit_price, "TAKE_PROFIT", atr_pct_now, atr_med_now)
                    trade_event_today = "TAKE_PROFIT"
        elif pos_qty < 0:
            if held_overnight and o_px >= stop_price:
                close_position(dt_str, idx, o_px, "GAP_STOP_LOSS", atr_pct_now, atr_med_now)
                trade_event_today = "GAP_STOP_LOSS"
            else:
                stop_hit = h_px >= stop_price
                tp_hit = take_profit_price is not None and l_px <= take_profit_price
                if stop_hit:
                    close_position(dt_str, idx, stop_price, "STOP_LOSS", atr_pct_now, atr_med_now)
                    trade_event_today = "STOP_LOSS"
                elif tp_hit and take_profit_price is not None:
                    close_position(dt_str, idx, take_profit_price, "TAKE_PROFIT", atr_pct_now, atr_med_now)
                    trade_event_today = "TAKE_PROFIT"

        # ── Step C: End-of-Day Accruals, Mark-to-Market, Breakers ────────────
        if pos_qty == 0 and cash_yield_annual > 0:
            yield_amt = cash * (cash_yield_annual / 252.0)
            cash += yield_amt
            cash_yield_total += yield_amt
        elif pos_qty < 0 and short_borrow_annual > 0:
            borrow_amt = abs(pos_qty) * c_px * (short_borrow_annual / 252.0)
            cash -= borrow_amt
            borrow_cost_total += borrow_amt

        equity = cash + pos_qty * c_px
        day_ret = (equity / prev_day_equity - 1.0) if prev_day_equity > 0 else 0.0
        week_ret = (equity / week_start_equity - 1.0) if week_start_equity > 0 else 0.0
        month_ret = (equity / month_start_equity - 1.0) if month_start_equity > 0 else 0.0

        peak_equity = max(peak_equity, equity)
        drawdown = (equity / peak_equity - 1.0) if peak_equity > 0 else 0.0

        if day_ret <= float(risk_cfg["daily_loss_halt"]):
            daily_halt_until_idx = max(daily_halt_until_idx, idx + 1)
        if week_ret <= float(risk_cfg["weekly_loss_halt"]):
            weekly_halt_key = week_key

        if tgt_cfg.get("enable_monthly_protection", True):
            if month_ret >= float(tgt_cfg["monthly_target"]):
                monthly_protection_active = True
            if month_ret >= float(tgt_cfg["monthly_hard_cap"]):
                monthly_cap_active = True

        if monthly_protection_active:
            monthly_protection_days += 1
        if monthly_cap_active:
            monthly_cap_days += 1

        soft_dd_active = drawdown <= float(risk_cfg["soft_dd_threshold"])
        if soft_dd_active:
            soft_dd_days += 1

        if pos_qty != 0 and not opened_today:
            stop_price = risk_engine.update_trailing_stop(
                stop_price, c_px, atr_now, 1 if pos_qty > 0 else -1, monthly_protection_active
            )

        # ── Step D: Evaluate 5-Factor Decision Engine at Close t ─────────────
        vr = float(vix_ratios.iat[idx]) if (vix_ratios is not None and pd.notna(vix_ratios.iat[idx])) else None
        scored = decision_engine.score_bar(dt, factor_outputs, vix_term_ratio=vr)

        # Check hard drawdown breaker & recovery
        trigger_hard_liquidation = False
        if not hard_dd_locked and drawdown <= float(risk_cfg["hard_dd_threshold"]):
            hard_dd_locked = True
            hard_dd_lock_until_idx = idx + int(risk_cfg.get("hard_dd_lock_days", 20))
            recovery_streak = 0
            hard_dd_events += 1
            if pos_qty != 0:
                trigger_hard_liquidation = True
        elif hard_dd_locked and idx >= hard_dd_lock_until_idx:
            vix_ok = (vr is not None and vr < float(risk_cfg.get("dd_recovery_vix_ratio", 0.95)))
            score_ok = scored["adjusted_score"] > float(risk_cfg.get("dd_recovery_score", 0.40))
            if vix_ok and score_ok:
                recovery_streak += 1
            else:
                recovery_streak = 0
            if recovery_streak >= int(risk_cfg.get("dd_recovery_confirm_days", 3)):
                hard_dd_locked = False
                peak_equity = equity  # Re-anchor peak upon verified recovery exit from halt

        extra_gates: List[str] = []
        if hard_dd_locked:
            extra_gates.append("hard_dd_lock")
        if idx <= daily_halt_until_idx:
            extra_gates.append("daily_loss_halt")
        if weekly_halt_key == week_key:
            extra_gates.append("weekly_loss_halt")
        if idx <= stop_cooldown_until_idx:
            extra_gates.append("post_stop_cooldown")
        if monthly_cap_active:
            extra_gates.append("monthly_profit_cap")

        buy_thr_override = float(risk_cfg["soft_dd_entry_threshold"]) if soft_dd_active else None
        days_held = (idx - entry_idx) if pos_qty != 0 else 0
        dec_out = decision_engine.decide(
            scored,
            current_pos=pos_qty,
            days_held=days_held,
            gates_override=extra_gates,
            buy_threshold_override=buy_thr_override,
        )

        if trigger_hard_liquidation:
            dec_out["decision"] = "SELL"
            dec_out["action"] = "HARD_DD_LIQUIDATION"
            dec_out["summary_reason"] = (
                f"SELL (HARD_DD_LIQUIDATION): drawdown {drawdown * 100:.2f}% breached "
                f"{float(risk_cfg['hard_dd_threshold']) * 100:.1f}% breaker. Liquidating at next open."
            )

        decisions.append(dec_out)

        # Queue action for t+1 Open (never executes on same bar close!)
        if dec_out["action"] in ("OPEN_LONG", "CLOSE_LONG", "OPEN_SHORT", "CLOSE_SHORT", "HARD_DD_LIQUIDATION"):
            pending_action = dec_out["action"]
            pending_reason = dec_out["summary_reason"]
            pending_adj_score = float(dec_out["adjusted_score"])
            pending_prev_atr = atr_now
            pending_prev_rvol = rvol_now
            pending_prev_atr_pct = atr_pct_now
            pending_prev_atr_med = atr_med_now
            pending_soft_dd = soft_dd_active
            pending_month_prot = monthly_protection_active

        exposure_pct = (abs(pos_qty) * c_px / equity * 100.0) if equity > 0 else 0.0
        equity_curve.append({
            "date": dt_str,
            "equity": round(equity, 2),
            "cash": round(cash, 2),
            "position_shares": int(pos_qty),
            "exposure_pct": round(exposure_pct, 2),
            "close": round(c_px, 4),
            "daily_return": round(day_ret, 6),
            "drawdown": round(drawdown, 6),
            "decision": dec_out["decision"],
            "action": dec_out["action"],
            "trade_event": trade_event_today,
            "adjusted_score": dec_out["adjusted_score"],
            "stop_price": round(stop_price, 4) if pos_qty != 0 else None,
        })

        prev_day_equity = equity

    # Capture any open position at end of window honestly (no fake closing fill!)
    open_position: Optional[Dict[str, Any]] = None
    last_idx = eval_indices[-1]
    last_close = float(df["adj_close"].iat[last_idx])
    if pos_qty != 0:
        direction = 1 if pos_qty > 0 else -1
        abs_qty = abs(pos_qty)
        unreal = (
            abs_qty * (last_close - entry_price) - entry_comm
            if direction > 0
            else abs_qty * (entry_price - last_close) - entry_comm
        )
        open_position = {
            "direction": "LONG" if direction > 0 else "SHORT",
            "entry_date": entry_date,
            "shares": abs_qty,
            "entry_fill_price": round(entry_price, 4),
            "mark_price": round(last_close, 4),
            "stop_price": round(stop_price, 4),
            "unrealized_net_pnl": round(unreal, 2),
            "hold_days": int(last_idx - entry_idx),
            "entry_reason": entry_reason,
        }

    benchmarks = (
        _compute_benchmarks(df, indicators, eval_indices, initial_capital, cost_model)
        if include_benchmarks
        else {}
    )

    target_audit = _compute_target_audit(
        equity_curve,
        daily_target=float(tgt_cfg["daily_target"]),
        weekly_target=float(tgt_cfg["weekly_target"]),
        monthly_target=float(tgt_cfg["monthly_target"]),
        monthly_protection_days=monthly_protection_days,
        monthly_cap_days=monthly_cap_days,
        soft_dd_days=soft_dd_days,
        hard_dd_events=hard_dd_events,
    )

    closed_net = sum(t["net_pnl"] for t in trades)
    open_unreal = open_position["unrealized_net_pnl"] if open_position else 0.0
    end_equity = equity_curve[-1]["equity"]
    reconcile_diff = round((initial_capital + closed_net + open_unreal + cash_yield_total - borrow_cost_total) - end_equity, 2)

    summary_stats = {
        "start_date": equity_curve[0]["date"],
        "end_date": equity_curve[-1]["date"],
        "trading_days": len(equity_curve),
        "initial_capital": initial_capital,
        "end_equity": end_equity,
        "closed_net_pnl": round(closed_net, 2),
        "open_unrealized_pnl": round(open_unreal, 2),
        "cash_yield_earned": round(cash_yield_total, 2),
        "short_borrow_cost": round(borrow_cost_total, 2),
        "total_trading_costs": round(sum(t["total_cost"] for t in trades) + (entry_comm + entry_slip if pos_qty != 0 else 0.0), 2),
        "accounting_reconcile_diff": reconcile_diff,
        "days_invested": sum(1 for r in equity_curve if r["position_shares"] != 0),
        "exposure_pct_avg": round(float(np.mean([r["exposure_pct"] for r in equity_curve])), 2),
        "decision_counts": {
            "BUY": sum(1 for d in decisions if d["decision"] == "BUY"),
            "SELL": sum(1 for d in decisions if d["decision"] == "SELL"),
            "STAY OUT": sum(1 for d in decisions if d["decision"] == "STAY OUT"),
        },
    }

    return BacktestResult(
        equity_curve=equity_curve,
        trades=trades,
        decisions=decisions,
        benchmarks=benchmarks,
        open_position=open_position,
        summary_stats=summary_stats,
        target_audit=target_audit,
    )


def _compute_benchmarks(
    df: pd.DataFrame,
    indicators: pd.DataFrame,
    eval_indices: np.ndarray,
    initial_capital: float,
    cost_model: CostModel,
) -> Dict[str, List[Dict[str, Any]]]:
    """Compute SPY Buy&Hold, 60/40 SPY-IEF (quarterly rebalance), SMA50/200, and Cash."""
    # 1. Buy & Hold SPY (bought at first eval Open with realistic cost)
    o0 = float(df["adj_open"].iat[eval_indices[0]])
    spy_shares = int(initial_capital // o0)
    fill0 = cost_model.compute_fill("BUY", spy_shares, o0)
    while spy_shares > 0 and (spy_shares * fill0.fill_price + fill0.commission) > initial_capital:
        spy_shares -= 1
        fill0 = cost_model.compute_fill("BUY", spy_shares, o0)
    spy_cash = initial_capital - (spy_shares * fill0.fill_price + fill0.commission)

    bh_spy: List[Dict[str, Any]] = []
    # 2. 60/40 SPY / IEF (quarterly rebalance with cost)
    s60_sh, b40_sh, cash_6040 = 0, 0, initial_capital
    prev_q = None
    b6040: List[Dict[str, Any]] = []

    # 3. SMA 50/200 baseline (next-open execution with same cost model)
    sma_cash, sma_sh, sma_pending = initial_capital, 0, None
    b_sma: List[Dict[str, Any]] = []

    # 4. Flat cash benchmark (0%)
    b_cash: List[Dict[str, Any]] = []

    for step, idx in enumerate(eval_indices):
        dt = df.index[idx]
        dt_str = dt.strftime("%Y-%m-%d")
        spy_o = float(df["adj_open"].iat[idx])
        spy_c = float(df["adj_close"].iat[idx])
        ief_o = float(df["ief_adj_close"].iat[idx])
        ief_c = float(df["ief_adj_close"].iat[idx])

        # Buy & Hold SPY
        eq_bh = spy_cash + spy_shares * spy_c
        bh_spy.append({"date": dt_str, "equity": round(eq_bh, 2)})

        # 60/40 Quarterly Rebalance
        q_key = (dt.year, (dt.month - 1) // 3)
        if q_key != prev_q and not np.isnan(ief_o):
            prev_q = q_key
            cur_eq = cash_6040 + s60_sh * spy_o + b40_sh * ief_o
            tgt_s = int((0.60 * cur_eq) // spy_o)
            tgt_b = int((0.40 * cur_eq) // ief_o)
            if tgt_s != s60_sh:
                side = "BUY" if tgt_s > s60_sh else "SELL"
                diff = abs(tgt_s - s60_sh)
                fl = cost_model.compute_fill(side, diff, spy_o)
                if side == "BUY":
                    cash_6040 -= diff * fl.fill_price + fl.commission
                else:
                    cash_6040 += diff * fl.fill_price - fl.commission - fl.regulatory_fees
                s60_sh = tgt_s
            if tgt_b != b40_sh:
                side = "BUY" if tgt_b > b40_sh else "SELL"
                diff = abs(tgt_b - b40_sh)
                fl = cost_model.compute_fill(side, diff, ief_o)
                if side == "BUY":
                    cash_6040 -= diff * fl.fill_price + fl.commission
                else:
                    cash_6040 += diff * fl.fill_price - fl.commission - fl.regulatory_fees
                b40_sh = tgt_b
        eq_6040 = cash_6040 + s60_sh * spy_c + b40_sh * (ief_c if not np.isnan(ief_c) else ief_o)
        b6040.append({"date": dt_str, "equity": round(eq_6040, 2)})

        # SMA 50/200 Golden Cross (next-open fill)
        if sma_pending == "BUY" and sma_sh == 0:
            qty = int((sma_cash * 0.995) // spy_o)
            fl = cost_model.compute_fill("BUY", qty, spy_o)
            while qty > 0 and (qty * fl.fill_price + fl.commission) > sma_cash:
                qty -= 1
                fl = cost_model.compute_fill("BUY", qty, spy_o)
            sma_cash -= qty * fl.fill_price + fl.commission
            sma_sh = qty
        elif sma_pending == "SELL" and sma_sh > 0:
            fl = cost_model.compute_fill("SELL", sma_sh, spy_o)
            sma_cash += sma_sh * fl.fill_price - fl.commission - fl.regulatory_fees
            sma_sh = 0
        sma_pending = None

        s50 = indicators["sma_50"].iat[idx]
        s200 = indicators["sma_200"].iat[idx]
        if pd.notna(s50) and pd.notna(s200):
            if s50 > s200 and sma_sh == 0:
                sma_pending = "BUY"
            elif s50 <= s200 and sma_sh > 0:
                sma_pending = "SELL"
        b_sma.append({"date": dt_str, "equity": round(sma_cash + sma_sh * spy_c, 2)})

        b_cash.append({"date": dt_str, "equity": round(initial_capital, 2)})

    return {
        "spy_buy_hold": bh_spy,
        "portfolio_60_40": b6040,
        "sma_50_200": b_sma,
        "cash_flat": b_cash,
    }


def _compute_target_audit(
    equity_curve: List[Dict[str, Any]],
    daily_target: float,
    weekly_target: float,
    monthly_target: float,
    monthly_protection_days: int,
    monthly_cap_days: int,
    soft_dd_days: int,
    hard_dd_events: int,
) -> Dict[str, Any]:
    df = pd.DataFrame(equity_curve)
    df["dt"] = pd.to_datetime(df["date"])
    df = df.set_index("dt")

    daily_hits = int((df["daily_return"] >= daily_target).sum())
    daily_total = int(len(df))

    # Compounded ISO-week & calendar-month returns
    weekly = df["equity"].resample("W-FRI").last().dropna().pct_change().dropna()
    monthly = df["equity"].resample("ME").last().dropna().pct_change().dropna()
    # Include very first partial period vs initial equity
    if not df.empty:
        first_eq = df["equity"].iloc[0] / (1.0 + df["daily_return"].iloc[0])
        w_first = df["equity"].resample("W-FRI").last().dropna()
        if not w_first.empty:
            w0_ret = pd.Series([w_first.iloc[0] / first_eq - 1.0], index=[w_first.index[0]])
            weekly = pd.concat([w0_ret, weekly]).sort_index()
        m_first = df["equity"].resample("ME").last().dropna()
        if not m_first.empty:
            m0_ret = pd.Series([m_first.iloc[0] / first_eq - 1.0], index=[m_first.index[0]])
            monthly = pd.concat([m0_ret, monthly]).sort_index()

    return {
        "daily_target_pct": round(daily_target * 100.0, 2),
        "daily_hits": daily_hits,
        "daily_total": daily_total,
        "daily_hit_rate_pct": round(100.0 * daily_hits / max(1, daily_total), 2),
        "weekly_target_pct": round(weekly_target * 100.0, 2),
        "weekly_hits": int((weekly >= weekly_target).sum()),
        "weekly_total": int(len(weekly)),
        "weekly_hit_rate_pct": round(100.0 * float((weekly >= weekly_target).sum()) / max(1, len(weekly)), 2),
        "monthly_target_pct": round(monthly_target * 100.0, 2),
        "monthly_hits": int((monthly >= monthly_target).sum()),
        "monthly_total": int(len(monthly)),
        "monthly_hit_rate_pct": round(100.0 * float((monthly >= monthly_target).sum()) / max(1, len(monthly)), 2),
        "monthly_protection_days": monthly_protection_days,
        "monthly_cap_days": monthly_cap_days,
        "soft_dd_throttle_days": soft_dd_days,
        "hard_dd_halt_events": hard_dd_events,
    }

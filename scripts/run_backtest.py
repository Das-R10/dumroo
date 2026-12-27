"""CLI runner for Train / Validation / Locked Holdout backtests & reporting."""

from __future__ import annotations

import argparse
import copy
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.analytics.diagnostics import (
    run_ablation_study,
    run_cost_sweep,
    run_random_entry_null_test,
    run_walk_forward,
)
from app.analytics.metrics import compute_benchmark_metrics, compute_metrics, compute_periodic_returns
from app.analytics.reporter import render_markdown_report
from app.config_loader import (
    DATA_RUNS_DIR,
    DOCS_DIR,
    HOLDOUT_LOG_PATH,
    canonical_hash,
    load_active_config,
    load_default_config,
    save_locked_config,
)
from app.data.loaders import load_market_dataset
from app.engine.backtester import run_backtest
from app.factors.registry import FACTOR_REGISTRY, compute_all_factors


def _pack_split(res, cfg):
    init_cap = float(cfg["meta"]["initial_capital"])
    return {
        "metrics": compute_metrics(res.equity_curve, res.trades, init_cap),
        "benchmarks": compute_benchmark_metrics(res.benchmarks, init_cap),
        "periodic": compute_periodic_returns(res.equity_curve, init_cap),
        "summary": res.summary_stats,
        "target_audit": res.target_audit,
        "open_position": res.open_position,
        "trades_count": len(res.trades),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="FactorLens CLI backtest runner.")
    parser.add_argument("--mode", choices=["explore", "lock", "holdout-report"], required=True)
    parser.add_argument("--unlock-holdout", action="store_true", help="Explicitly unlock holdout evaluation")
    parser.add_argument("--weight-preset", choices=["prior", "equal"], default="prior")
    parser.add_argument("--tp-cap", choices=["off", "on"], default=None)
    parser.add_argument("--monthly-prot", choices=["off", "on"], default=None)
    args = parser.parse_args()

    ds = load_market_dataset()
    df = ds.frame
    DATA_RUNS_DIR.mkdir(parents=True, exist_ok=True)
    DOCS_DIR.mkdir(parents=True, exist_ok=True)

    cfg = load_default_config() if args.mode in ("explore", "lock") else load_active_config()
    if args.mode in ("explore", "lock"):
        if args.weight_preset == "equal":
            n = len(FACTOR_REGISTRY)
            for fid in FACTOR_REGISTRY:
                cfg["factors"]["weights"][fid] = 1.0 / n
        if args.tp_cap is not None:
            cfg["risk"]["enable_take_profit_cap"] = (args.tp_cap == "on")
        if args.monthly_prot is not None:
            cfg["targets"]["enable_monthly_protection"] = (args.monthly_prot == "on")

    fos = compute_all_factors(df, cfg)
    splits = cfg["splits"]
    actual_end = df.index.max().strftime("%Y-%m-%d")
    ho_end = min(splits["holdout_end"], actual_end)

    if args.mode == "explore":
        tr_res = run_backtest(df, fos, cfg, splits["train_start"], splits["train_end"])
        va_res = run_backtest(df, fos, cfg, splits["val_start"], splits["val_end"])
        tr_m = compute_metrics(tr_res.equity_curve, tr_res.trades, float(cfg["meta"]["initial_capital"]))
        va_m = compute_metrics(va_res.equity_curve, va_res.trades, float(cfg["meta"]["initial_capital"]))
        ab_val = run_ablation_study(df, fos, cfg, splits["val_start"], splits["val_end"])
        ab_tr = run_ablation_study(df, fos, cfg, splits["train_start"], splits["train_end"])

        print(f"=== EXPLORE ({args.weight_preset}, tp={cfg['risk']['enable_take_profit_cap']}, mprot={cfg['targets']['enable_monthly_protection']}) ===")
        print(f"TRAIN ({splits['train_start']}..{splits['train_end']}): Ret={tr_m['total_return_pct']:+.2f}% CAGR={tr_m['cagr_pct']:+.2f}% Sharpe={tr_m['sharpe_ratio']:.3f} MaxDD={tr_m['max_drawdown_pct']:.2f}% Trades={tr_m['num_trades']} WR={tr_m['win_rate_pct']:.1f}% PF={tr_m['profit_factor']} Recon={tr_res.summary_stats['accounting_reconcile_diff']}")
        print(f"VAL   ({splits['val_start']}..{splits['val_end']}):   Ret={va_m['total_return_pct']:+.2f}% CAGR={va_m['cagr_pct']:+.2f}% Sharpe={va_m['sharpe_ratio']:.3f} MaxDD={va_m['max_drawdown_pct']:.2f}% Trades={va_m['num_trades']} WR={va_m['win_rate_pct']:.1f}% PF={va_m['profit_factor']} Recon={va_res.summary_stats['accounting_reconcile_diff']}")
        print("\n--- Validation Benchmarks ---")
        bm_v = compute_benchmark_metrics(va_res.benchmarks, float(cfg["meta"]["initial_capital"]))
        for k, v in bm_v.items():
            print(f"  {k:18s}: Ret={v['total_return_pct']:+.2f}% Sharpe={v['sharpe_ratio']:.3f} MaxDD={v['max_drawdown_pct']:.2f}%")
        print("\n--- Train Ablation ---")
        for v in ab_tr["variants"][:8]:
            m = v["metrics"]
            print(f"  {v['label']:42s} Ret={m['total_return_pct']:+6.2f}% Sh={m['sharpe_ratio']:+.3f} (d={v['delta_sharpe']:+.3f}) DD={m['max_drawdown_pct']:+6.2f}% T={m['num_trades']}")
        print("\n--- Validation Ablation ---")
        for v in ab_val["variants"][:8]:
            m = v["metrics"]
            print(f"  {v['label']:42s} Ret={m['total_return_pct']:+6.2f}% Sh={m['sharpe_ratio']:+.3f} (d={v['delta_sharpe']:+.3f}) DD={m['max_drawdown_pct']:+6.2f}% T={m['num_trades']}")
        print("\n--- Train VIF & Max |r| ---")
        print("  VIF:", ab_tr["correlation"]["vif"])
        p_mat = ab_tr["correlation"]["pearson"]
        labels = ab_tr["correlation"]["labels"]
        for r in labels:
            print(" ", r, {c: p_mat[r][c] for c in labels})
        return

    if args.mode == "lock":
        va_res = run_backtest(df, fos, cfg, splits["val_start"], splits["val_end"])
        va_m = compute_metrics(va_res.equity_curve, va_res.trades, float(cfg["meta"]["initial_capital"]))
        rationale = (
            f"Frozen before touching holdout ({splits['holdout_start']}..{ho_end}). "
            f"Preset={args.weight_preset}, tp_cap={cfg['risk']['enable_take_profit_cap']}, "
            f"monthly_protection={cfg['targets']['enable_monthly_protection']}."
        )
        locked = save_locked_config(cfg, rationale=rationale, validation_summary=va_m)
        print(f"[LOCKED] config_hash={locked['config_hash']} written to config/strategy_lock.json")
        print(f"  Validation Ret={va_m['total_return_pct']:+.2f}%, Sharpe={va_m['sharpe_ratio']:.3f}, MaxDD={va_m['max_drawdown_pct']:.2f}%")
        return

    # holdout-report mode
    if not args.unlock_holdout:
        raise SystemExit("Refusing to evaluate unseen holdout without --unlock-holdout flag!")

    cfg_hash = canonical_hash(cfg)
    ts_utc = datetime.now(timezone.utc).isoformat()
    with open(HOLDOUT_LOG_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps({
            "timestamp_utc": ts_utc,
            "source": "cli_holdout_report",
            "config_hash": cfg_hash,
            "snapshot_hash": ds.snapshot_hash,
            "holdout_window": f"{splits['holdout_start']}..{ho_end}",
        }) + "\n")

    val_res = run_backtest(df, fos, cfg, splits["val_start"], splits["val_end"])
    ho_res = run_backtest(df, fos, cfg, splits["holdout_start"], ho_end)
    full_res = run_backtest(df, fos, cfg, splits["train_start"], ho_end)
    ab_val = run_ablation_study(df, fos, cfg, splits["val_start"], splits["val_end"])
    ab_ho = run_ablation_study(df, fos, cfg, splits["holdout_start"], ho_end)
    cost_sweep = run_cost_sweep(df, fos, cfg, splits["train_start"], ho_end)
    wf = run_walk_forward(df, fos, cfg, splits["train_start"], ho_end, mode="prior")
    wf_eq = run_walk_forward(df, fos, cfg, splits["train_start"], ho_end, mode="equal")
    wf_ad = run_walk_forward(df, fos, cfg, splits["train_start"], ho_end, mode="adaptive")
    full_m = compute_metrics(full_res.equity_curve, full_res.trades, float(cfg["meta"]["initial_capital"]))
    null_t = run_random_entry_null_test(df, splits["train_start"], ho_end, full_m["sharpe_ratio"], full_res.trades)

    # Also run VIX[t-1] lag check to quantify any 4:15pm ET close-offset nuance
    df_vix_lag = df.copy()
    df_vix_lag["vix"] = df_vix_lag["vix"].shift(1)
    df_vix_lag["vix3m"] = df_vix_lag["vix3m"].shift(1)
    fos_vlag = compute_all_factors(df_vix_lag, cfg)
    ho_vlag_res = run_backtest(df_vix_lag, fos_vlag, cfg, splits["holdout_start"], ho_end, include_benchmarks=False)
    ho_vlag_m = compute_metrics(ho_vlag_res.equity_curve, ho_vlag_res.trades, float(cfg["meta"]["initial_capital"]))

    bundle = {
        "meta": {
            "generated_at": ts_utc,
            "symbol": cfg["meta"]["symbol"],
            "market": cfg["meta"]["market"],
            "position_mode": cfg["meta"]["position_mode"],
            "initial_capital": cfg["meta"]["initial_capital"],
            "snapshot_hash": ds.snapshot_hash,
            "config_hash": cfg_hash,
            "holdout_window": f"{splits['holdout_start']}..{ho_end}",
        },
        "data_quality": ds.quality_report,
        "validation": _pack_split(val_res, cfg),
        "holdout": _pack_split(ho_res, cfg),
        "full": _pack_split(full_res, cfg),
        "ablation_validation": ab_val,
        "ablation_holdout": ab_ho,
        "cost_sweep_full": cost_sweep,
        "walk_forward": wf,
        "walk_forward_equal": wf_eq,
        "walk_forward_adaptive": wf_ad,
        "random_entry_null_full": null_t,
        "vix_lag_sensitivity_holdout": ho_vlag_m,
    }

    json_out = DATA_RUNS_DIR / "final_report_bundle.json"
    with open(json_out, "w", encoding="utf-8") as f:
        json.dump(bundle, f, indent=2)

    md_text = render_markdown_report(bundle)
    md_out = DOCS_DIR / "backtest_report.md"
    with open(md_out, "w", encoding="utf-8") as f:
        f.write(md_text)

    print(f"[DONE] Final holdout bundle -> {json_out}")
    print(f"[DONE] Markdown report      -> {md_out}")
    ho_m = bundle["holdout"]["metrics"]
    print(f"HOLDOUT ({splits['holdout_start']}..{ho_end}): Ret={ho_m['total_return_pct']:+.2f}% CAGR={ho_m['cagr_pct']:+.2f}% Sharpe={ho_m['sharpe_ratio']:.3f} MaxDD={ho_m['max_drawdown_pct']:.2f}% Trades={ho_m['num_trades']} WR={ho_m['win_rate_pct']:.1f}% PF={ho_m['profit_factor']}")
    print(f"HOLDOUT VIX(t-1) check:               Ret={ho_vlag_m['total_return_pct']:+.2f}% Sharpe={ho_vlag_m['sharpe_ratio']:.3f} MaxDD={ho_vlag_m['max_drawdown_pct']:.2f}% Trades={ho_vlag_m['num_trades']}")


if __name__ == "__main__":
    main()

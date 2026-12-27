"""Market data loading, calendar alignment, and strict causal validation."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np
import pandas as pd

from app.config_loader import DATA_RAW_DIR


@dataclass(frozen=True)
class MarketDataset:
    """Validated, NYSE-calendar-aligned daily market & alternative data bundle."""

    frame: pd.DataFrame           # Indexed by sorted NYSE trading date (tz-naive)
    manifest: Dict[str, Any]
    snapshot_hash: str
    quality_report: Dict[str, Any]


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _normalize_date_index(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    if "date" in out.columns:
        out["date"] = pd.to_datetime(out["date"]).dt.tz_localize(None).dt.normalize()
        out = out.set_index("date")
    else:
        out.index = pd.to_datetime(out.index).tz_localize(None).normalize()
        out.index.name = "date"
    out = out[~out.index.duplicated(keep="last")].sort_index()
    return out


def validate_ohlcv(df: pd.DataFrame, symbol: str) -> None:
    """Fail fast on corrupt OHLCV bars."""
    required = {"open", "high", "low", "close", "adj_close", "volume"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"{symbol}: missing OHLCV columns {sorted(missing)}")
    if df.empty:
        raise ValueError(f"{symbol}: dataset is empty")
    if df.index.has_duplicates:
        raise ValueError(f"{symbol}: duplicate dates detected")
    if not df.index.is_monotonic_increasing:
        raise ValueError(f"{symbol}: dates are not sorted ascending")
    if (df[["open", "high", "low", "close", "adj_close"]] <= 0).any().any():
        raise ValueError(f"{symbol}: non-positive price detected")
    if (df["high"] < df["low"]).any():
        raise ValueError(f"{symbol}: bar found with high < low")
    ret = df["adj_close"].pct_change().abs()
    if (ret > 0.30).any():
        bad = df.index[ret > 0.30].strftime("%Y-%m-%d").tolist()
        raise ValueError(f"{symbol}: suspicious >30% daily jump on {bad}")


def load_market_dataset(raw_dir: Path = DATA_RAW_DIR, max_ffill_days: int = 3) -> MarketDataset:
    """Load frozen Parquet snapshots and align all auxiliary series strictly causally.

    Critical anti-leakage rules:
    - Master index is SPY's NYSE trading calendar (never inner-join dropping SPY days).
    - No bfill() anywhere. Macro series permit bounded causal ffill(limit=max_ffill_days).
    - GDELT UTC daily values at NYSE date t strictly read GDELT UTC date <= t - 1
      via backward merge_asof on (t - 1 calendar day), tracking exact staleness in days.
    """
    manifest_path = raw_dir / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(
            f"Frozen snapshot manifest not found at {manifest_path}. Run scripts/fetch_data.py first."
        )
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    spy = _normalize_date_index(pd.read_parquet(raw_dir / "spy.parquet"))
    validate_ohlcv(spy, "SPY")

    df = spy[["open", "high", "low", "close", "adj_close", "volume"]].copy()
    # Adjust OHLC consistently for dividend/split ratio so ATR & Open-fill returns share one scale
    adj_ratio = df["adj_close"] / df["close"]
    df["adj_open"] = df["open"] * adj_ratio
    df["adj_high"] = df["high"] * adj_ratio
    df["adj_low"] = df["low"] * adj_ratio

    # Auxiliary price/vol series: strictly causal bounded ffill (NO bfill!)
    aux_specs = [
        ("vix.parquet", "adj_close", "vix"),
        ("vix3m.parquet", "adj_close", "vix3m"),
        ("hyg.parquet", "adj_close", "hyg_adj_close"),
        ("ief.parquet", "adj_close", "ief_adj_close"),
    ]
    quality: Dict[str, Any] = {"spy_rows": int(len(df)), "aux_coverage": {}}

    for fname, src_col, dst_col in aux_specs:
        fpath = raw_dir / fname
        if not fpath.exists():
            raise FileNotFoundError(f"Required snapshot missing: {fpath}")
        aux = _normalize_date_index(pd.read_parquet(fpath))
        col = src_col if src_col in aux.columns else "close"
        aligned = aux[col].reindex(df.index)
        raw_missing = int(aligned.isna().sum())
        ffilled = aligned.ffill(limit=max_ffill_days)
        rem_missing = int(ffilled.isna().sum())
        df[dst_col] = ffilled
        quality["aux_coverage"][dst_col] = {
            "raw_missing_on_spy_days": raw_missing,
            "ffilled_filled": raw_missing - rem_missing,
            "remaining_missing": rem_missing,
            "coverage_pct": round(100.0 * (1.0 - rem_missing / len(df)), 2),
        }

    # Primary news-uncertainty series: FRED USEPUINDXD (strict t - 1 calendar day lag!)
    epu_path = raw_dir / "epu.parquet"
    if epu_path.exists():
        epu = _normalize_date_index(pd.read_parquet(epu_path))
        epu_df = epu.reset_index().rename(columns={"date": "epu_date"}).sort_values("epu_date")
        if not epu_df.empty and "epu" in epu_df.columns:
            lookup = pd.DataFrame({
                "date": df.index,
                "cutoff_date": df.index - pd.Timedelta(days=1),
            }).sort_values("cutoff_date")
            merged_e = pd.merge_asof(
                lookup,
                epu_df[["epu_date", "epu"]],
                left_on="cutoff_date",
                right_on="epu_date",
                direction="backward",
            ).set_index("date").reindex(df.index)
            df["epu_date"] = merged_e["epu_date"]
            df["epu"] = pd.to_numeric(merged_e["epu"], errors="coerce")
            df["epu_staleness_days"] = (
                (df.index - pd.Timedelta(days=1)) - df["epu_date"]
            ).dt.days.fillna(9999).astype(int)
            fresh_pct = float((df["epu_staleness_days"] <= 3).mean() * 100.0)
            quality["news_uncertainty"] = {
                "present": True,
                "series_id": "USEPUINDXD",
                "raw_rows": int(len(epu_df)),
                "fresh_coverage_pct": round(fresh_pct, 2),
                "max_staleness_days": int(df["epu_staleness_days"].replace(9999, -1).max()),
                "source_mode": manifest.get("news_uncertainty", {}).get("source_mode", "fred_usepuindxd"),
            }
        else:
            df["epu_date"] = pd.NaT
            df["epu"] = np.nan
            df["epu_staleness_days"] = 9999
            quality["news_uncertainty"] = {"present": False, "fresh_coverage_pct": 0.0, "source_mode": "empty"}
    else:
        df["epu_date"] = pd.NaT
        df["epu"] = np.nan
        df["epu_staleness_days"] = 9999
        quality["news_uncertainty"] = {"present": False, "fresh_coverage_pct": 0.0, "source_mode": "missing"}

    # Check if backup alternative series (e.g. CBOE SKEW) is present for diagnostics
    skew_path = raw_dir / "skew.parquet"
    if skew_path.exists():
        skew = _normalize_date_index(pd.read_parquet(skew_path))
        col = "adj_close" if "adj_close" in skew.columns else "close"
        df["skew"] = skew[col].reindex(df.index).ffill(limit=max_ffill_days)

    snap_hash = manifest.get("snapshot_hash") or hashlib.sha256(
        json.dumps(manifest, sort_keys=True).encode("utf-8")
    ).hexdigest()[:16]

    quality["date_start"] = df.index.min().strftime("%Y-%m-%d")
    quality["date_end"] = df.index.max().strftime("%Y-%m-%d")
    return MarketDataset(frame=df, manifest=manifest, snapshot_hash=snap_hash, quality_report=quality)


def slice_dataset(df: pd.DataFrame, start: Optional[str], end: Optional[str]) -> pd.DataFrame:
    out = df
    if start:
        out = out.loc[out.index >= pd.Timestamp(start)]
    if end:
        out = out.loc[out.index <= pd.Timestamp(end)]
    return out

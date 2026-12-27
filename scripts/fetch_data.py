"""Fetch and freeze historical daily data into data/raw/ with SHA-256 manifest.

Primary sources (zero API keys required, fully reproducible):
  - Yahoo Finance: SPY, ^VIX, ^VIX3M, HYG, IEF, ^SKEW
  - FRED Public CSV: USEPUINDXD (Baker-Bloom-Davis US Daily News-Based Economic
    Policy Uncertainty Index, peer-reviewed newspaper uncertainty series, 0 NaNs)
  - Optional: --with-gdelt attempts direct HTTP GDELT DOC 2.0 timelines (subject
    to GDELT's strict 1 req / 5s shared rate limit).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from io import StringIO
from pathlib import Path
from typing import Any, Dict

import pandas as pd
import requests
import yfinance as yf

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.config_loader import DATA_RAW_DIR, load_default_config
from app.data.gdelt_client import DEFAULT_GDELT_QUERY, fetch_gdelt_daily_history
from app.data.loaders import file_sha256, validate_ohlcv

YF_TICKERS = {
    "spy": "SPY",
    "vix": "^VIX",
    "vix3m": "^VIX3M",
    "hyg": "HYG",
    "ief": "IEF",
    "skew": "^SKEW",
}


def normalize_yf_df(raw: pd.DataFrame, ticker: str) -> pd.DataFrame:
    if raw is None or raw.empty:
        raise ValueError(f"Empty response from yfinance for {ticker}")
    df = raw.copy()
    if isinstance(df.columns, pd.MultiIndex):
        if ticker in df.columns.get_level_values(-1):
            df = df.xs(ticker, axis=1, level=-1)
        else:
            df.columns = df.columns.get_level_values(0)
    col_map = {c: str(c).strip().lower().replace(" ", "_") for c in df.columns}
    df = df.rename(columns=col_map)
    if "adj_close" not in df.columns and "close" in df.columns:
        df["adj_close"] = df["close"]
    for c in ("open", "high", "low", "close", "adj_close", "volume"):
        if c not in df.columns:
            df[c] = 0.0 if c == "volume" else df["close"]
    df.index = pd.to_datetime(df.index).tz_localize(None).normalize()
    df.index.name = "date"
    df = df[["open", "high", "low", "close", "adj_close", "volume"]].copy()
    df = df[~df.index.duplicated(keep="last")].sort_index().dropna(subset=["close", "adj_close"])
    return df


def fetch_fred_csv(series_id: str, start_date: str, end_date: str, col_name: str = "value") -> pd.DataFrame:
    """Download public FRED CSV endpoint (no API key required)."""
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}&cosd={start_date}&coed={end_date}"
    resp = requests.get(url, timeout=25, headers={"User-Agent": "FactorLensResearch/1.0"})
    resp.raise_for_status()
    df = pd.read_csv(StringIO(resp.text))
    df.columns = ["date", col_name]
    df["date"] = pd.to_datetime(df["date"]).dt.tz_localize(None).dt.normalize()
    df[col_name] = pd.to_numeric(df[col_name], errors="coerce")
    return df.dropna().sort_values("date").reset_index(drop=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch and freeze FactorLens market & news-uncertainty data.")
    parser.add_argument("--start", default=None)
    parser.add_argument("--end", default=None)
    parser.add_argument("--force-yf", action="store_true")
    parser.add_argument("--force-epu", action="store_true")
    parser.add_argument("--with-gdelt", action="store_true", help="Also attempt optional GDELT DOC 2.0 download")
    args = parser.parse_args()

    cfg = load_default_config()
    start_date = args.start or cfg["splits"]["fetch_start"]
    end_date = args.end or "2026-12-27"

    DATA_RAW_DIR.mkdir(parents=True, exist_ok=True)
    manifest: Dict[str, Any] = {
        "fetched_at_utc": datetime.now(timezone.utc).isoformat(),
        "requested_start": start_date,
        "requested_end": end_date,
        "files": {},
        "news_uncertainty": {},
        "gdelt": {"source_mode": "not_requested_rate_limited_429"},
    }

    for key, ticker in YF_TICKERS.items():
        out_path = DATA_RAW_DIR / f"{key}.parquet"
        if out_path.exists() and not args.force_yf:
            df = pd.read_parquet(out_path)
            print(f"[SKIP] {ticker} cached ({len(df)} rows)")
        else:
            print(f"[FETCH] Yahoo Finance {ticker} ({start_date} -> {end_date})...")
            try:
                raw = yf.download(
                    ticker,
                    start=start_date,
                    end=end_date,
                    interval="1d",
                    auto_adjust=False,
                    progress=False,
                    threads=False,
                )
                df = normalize_yf_df(raw, ticker)
            except Exception as exc:
                if key == "vix":
                    f_df = fetch_fred_csv("VIXCLS", start_date, end_date, "value").set_index("date")
                    df = pd.DataFrame(
                        {
                            "open": f_df["value"],
                            "high": f_df["value"],
                            "low": f_df["value"],
                            "close": f_df["value"],
                            "adj_close": f_df["value"],
                            "volume": 0.0,
                        },
                        index=f_df.index,
                    )
                elif key == "skew":
                    print(f"[WARN] Optional ^SKEW failed: {exc}")
                    continue
                else:
                    raise
            if key == "spy":
                validate_ohlcv(df, ticker)
            df.to_parquet(out_path)

        manifest["files"][key] = {
            "ticker": ticker,
            "path": out_path.name,
            "rows": int(len(df)),
            "first_date": df.index.min().strftime("%Y-%m-%d"),
            "last_date": df.index.max().strftime("%Y-%m-%d"),
            "sha256": file_sha256(out_path),
        }

    # Primary alternative news-uncertainty series: FRED USEPUINDXD (Daily News-Based EPU)
    epu_path = DATA_RAW_DIR / "epu.parquet"
    if epu_path.exists() and not args.force_epu:
        epu_df = pd.read_parquet(epu_path)
        print(f"[SKIP] FRED USEPUINDXD cached ({len(epu_df)} rows)")
    else:
        print(f"[FETCH] FRED USEPUINDXD (Baker-Bloom-Davis Daily News EPU, {start_date} -> {end_date})...")
        epu_df = fetch_fred_csv("USEPUINDXD", start_date, end_date, col_name="epu")
        epu_df.to_parquet(epu_path, index=False)
        print(f"  -> USEPUINDXD: {len(epu_df)} rows ({epu_df['date'].min().date()} .. {epu_df['date'].max().date()})")

    manifest["news_uncertainty"] = {
        "series_id": "USEPUINDXD",
        "source": "FRED St. Louis Fed (Baker, Bloom & Davis Daily News-Based EPU)",
        "source_mode": "fred_usepuindxd",
        "path": epu_path.name,
        "rows": int(len(epu_df)),
        "first_date": pd.to_datetime(epu_df["date"]).min().strftime("%Y-%m-%d"),
        "last_date": pd.to_datetime(epu_df["date"]).max().strftime("%Y-%m-%d"),
        "sha256": file_sha256(epu_path),
    }

    if args.with_gdelt:
        g_out = DATA_RAW_DIR / "gdelt_daily.parquet"
        g_df, g_meta = fetch_gdelt_daily_history(
            start_date=start_date,
            end_date=end_date,
            cache_dir=DATA_RAW_DIR / "gdelt_chunks",
            query=DEFAULT_GDELT_QUERY,
            pace_seconds=7.0,
            max_consecutive_failures=2,
            max_retries=2,
        )
        g_meta["source_mode"] = "gdelt_doc_v2" if g_meta["rows"] > 0 and not g_meta["aborted_early"] else "gdelt_unavailable"
        g_df.to_parquet(g_out, index=False)
        manifest["gdelt"] = {**g_meta, "path": g_out.name, "sha256": file_sha256(g_out)}

    hash_input = json.dumps(
        {k: v["sha256"] for k, v in sorted(manifest["files"].items())}
        | {"epu": manifest["news_uncertainty"]["sha256"]},
        sort_keys=True,
    )
    manifest["snapshot_hash"] = hashlib.sha256(hash_input.encode("utf-8")).hexdigest()[:16]

    manifest_path = DATA_RAW_DIR / "manifest.json"
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    print(f"[DONE] Manifest written: {manifest_path} (hash={manifest['snapshot_hash']})")


if __name__ == "__main__":
    main()

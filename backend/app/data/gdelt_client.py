"""Direct HTTP client for GDELT DOC 2.0 historical timelines.

Uses direct REST requests (avoiding the gdeltdoc wrapper date-format bug),
strict request pacing, exponential backoff on HTTP 429/5xx, and per-chunk
on-disk caching so multi-year downloads resume cleanly.
"""

from __future__ import annotations

import hashlib
import json
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Dict, List, Tuple

import pandas as pd
import requests

GDELT_DOC_URL = "https://api.gdeltproject.org/api/v2/doc/doc"

# Frozen US equity / macro coverage query (kept intentionally simple & broad).
DEFAULT_GDELT_QUERY = (
    '("stock market" OR "S&P 500" OR "Wall Street" OR "Federal Reserve" OR "US recession") '
    "sourcelang:english"
)

HEADERS = {
    "User-Agent": "FactorLensResearch/1.0 (+academic-hackathon-backtest)",
    "Accept": "application/json",
}


def iter_quarter_ranges(start_date: str, end_date: str) -> List[Tuple[date, date]]:
    """Split [start_date, end_date] into quarterly chunks to avoid GDELT timeouts."""
    s = date.fromisoformat(start_date)
    e = date.fromisoformat(end_date)
    chunks: List[Tuple[date, date]] = []
    cur = s
    while cur <= e:
        q_month = ((cur.month - 1) // 3 + 1) * 3
        if q_month == 12:
            q_end = date(cur.year, 12, 31)
        else:
            q_end = date(cur.year, q_month + 1, 1) - timedelta(days=1)
        chunk_end = min(q_end, e)
        chunks.append((cur, chunk_end))
        cur = chunk_end + timedelta(days=1)
    return chunks


def _parse_timeline_payload(payload: Dict[str, Any], value_col: str) -> pd.DataFrame:
    """Parse GDELT timeline JSON response into a daily UTC DataFrame."""
    timeline = payload.get("timeline") or []
    rows: List[Dict[str, Any]] = []
    for series in timeline:
        for pt in series.get("data") or []:
            raw_dt = pt.get("date", "")
            val = pt.get("value")
            if not raw_dt or val is None:
                continue
            try:
                dt = pd.to_datetime(raw_dt, format="%Y%m%dT%H%M%SZ", utc=True)
            except ValueError:
                dt = pd.to_datetime(raw_dt, utc=True, errors="coerce")
            if pd.isna(dt):
                continue
            rows.append({"datetime_utc": dt, value_col: float(val)})
    if not rows:
        return pd.DataFrame(columns=["date", value_col])
    df = pd.DataFrame(rows)
    df["date"] = df["datetime_utc"].dt.tz_convert("UTC").dt.normalize().dt.tz_localize(None)
    daily = df.groupby("date", as_index=False)[value_col].mean()
    return daily


def fetch_gdelt_chunk(
    mode: str,
    query: str,
    start_dt: date,
    end_dt: date,
    cache_dir: Path,
    timeout: int = 25,
    max_retries: int = 3,
    pace_seconds: float = 5.5,
) -> Tuple[pd.DataFrame, str]:
    """Fetch a single quarterly GDELT timeline chunk with local cache & backoff."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    q_hash = hashlib.sha256(query.encode("utf-8")).hexdigest()[:8]
    fname = f"{mode}_{q_hash}_{start_dt.isoformat()}_{end_dt.isoformat()}.json"
    cache_file = cache_dir / fname
    value_col = "volume_share" if mode == "timelinevol" else "tone"

    if cache_file.exists():
        with open(cache_file, "r", encoding="utf-8") as f:
            payload = json.load(f)
        return _parse_timeline_payload(payload, value_col), "cached"

    params = {
        "query": query,
        "mode": mode,
        "startdatetime": f"{start_dt.strftime('%Y%m%d')}000000",
        "enddatetime": f"{end_dt.strftime('%Y%m%d')}235959",
        "format": "json",
    }

    last_err = ""
    for attempt in range(1, max_retries + 1):
        try:
            resp = requests.get(GDELT_DOC_URL, params=params, headers=HEADERS, timeout=timeout)
            if resp.status_code == 200:
                text = resp.text.strip()
                if not text or not text.startswith("{"):
                    last_err = f"Non-JSON response: {text[:120]}"
                else:
                    payload = resp.json()
                    with open(cache_file, "w", encoding="utf-8") as f:
                        json.dump(payload, f)
                    time.sleep(pace_seconds)
                    return _parse_timeline_payload(payload, value_col), "fetched"
            elif resp.status_code == 429:
                wait = pace_seconds * (2 ** attempt)
                last_err = f"HTTP 429 rate-limited (attempt {attempt}/{max_retries})"
                time.sleep(wait)
                continue
            else:
                last_err = f"HTTP {resp.status_code}: {resp.text[:120]}"
        except Exception as exc:
            last_err = f"{type(exc).__name__}: {exc}"
        time.sleep(pace_seconds * attempt)

    return pd.DataFrame(columns=["date", value_col]), f"failed: {last_err}"


def fetch_gdelt_daily_history(
    start_date: str,
    end_date: str,
    cache_dir: Path,
    query: str = DEFAULT_GDELT_QUERY,
    pace_seconds: float = 5.5,
    max_consecutive_failures: int = 3,
    max_retries: int = 3,
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """Fetch complete daily GDELT volume_share & tone history across quarterly chunks."""
    chunks = iter_quarter_ranges(start_date, end_date)
    vol_frames: List[pd.DataFrame] = []
    tone_frames: List[pd.DataFrame] = []
    statuses: List[Dict[str, Any]] = []
    consec_failures = 0
    aborted = False

    for s, e in chunks:
        if aborted:
            statuses.append({"chunk": f"{s}_{e}", "mode": "both", "status": "skipped_after_throttle"})
            continue
        for mode, bucket in (("timelinevol", vol_frames), ("timelinetone", tone_frames)):
            df_c, st = fetch_gdelt_chunk(
                mode=mode,
                query=query,
                start_dt=s,
                end_dt=e,
                cache_dir=cache_dir,
                pace_seconds=pace_seconds,
                max_retries=max_retries,
            )
            statuses.append({"chunk": f"{s}_{e}", "mode": mode, "status": st, "rows": int(len(df_c))})
            if st.startswith("failed"):
                consec_failures += 1
                if consec_failures >= max_consecutive_failures:
                    aborted = True
                    break
            else:
                consec_failures = 0
                if not df_c.empty:
                    bucket.append(df_c)

    if vol_frames:
        vol_all = pd.concat(vol_frames, ignore_index=True).groupby("date", as_index=False)["volume_share"].mean()
    else:
        vol_all = pd.DataFrame(columns=["date", "volume_share"])

    if tone_frames:
        tone_all = pd.concat(tone_frames, ignore_index=True).groupby("date", as_index=False)["tone"].mean()
    else:
        tone_all = pd.DataFrame(columns=["date", "tone"])

    merged = pd.merge(vol_all, tone_all, on="date", how="outer").sort_values("date").reset_index(drop=True)
    meta = {
        "source": GDELT_DOC_URL,
        "query": query,
        "chunks_total": len(chunks) * 2,
        "chunks_ok": sum(1 for x in statuses if x["status"] in ("fetched", "cached")),
        "chunks_failed": sum(1 for x in statuses if str(x["status"]).startswith("failed")),
        "aborted_early": aborted,
        "rows": int(len(merged)),
        "first_date": merged["date"].min().strftime("%Y-%m-%d") if not merged.empty else None,
        "last_date": merged["date"].max().strftime("%Y-%m-%d") if not merged.empty else None,
    }
    return merged, meta

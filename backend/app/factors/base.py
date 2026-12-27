"""Shared factor protocol, causal helper functions, and output structures."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, List

import numpy as np
import pandas as pd

EPS = 1e-8


@dataclass(frozen=True)
class FactorOutput:
    """Output series emitted by a single quantitative factor."""

    factor_id: str
    score: pd.Series                  # Strictly bounded in [-1.0, +1.0]
    status: pd.Series                 # "ok" | "warmup" | "stale_neutral"
    components: Dict[str, pd.Series]  # Raw diagnostics for explainability & charts
    notes: pd.Series                  # Human-readable daily rationale string


@dataclass(frozen=True)
class FactorSpec:
    """Metadata + pure computation callable registered in FACTOR_REGISTRY."""

    factor_id: str
    short_code: str
    name: str
    dimension: str
    data_source: str
    is_original: bool
    description: str
    compute: Callable[[pd.DataFrame, Dict[str, Any]], FactorOutput]


def wilder_atr(high: pd.Series, low: pd.Series, close: pd.Series, window: int = 14) -> pd.Series:
    """Strictly causal Wilder Average True Range."""
    prev_close = close.shift(1)
    tr = pd.concat(
        [
            high - low,
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    return tr.ewm(alpha=1.0 / window, adjust=False, min_periods=window).mean()


def causal_zscore(series: pd.Series, window: int, min_periods: int | None = None) -> pd.Series:
    """Standardize series[t] using strictly lagged [t-window .. t-1] mean and std."""
    mp = min_periods if min_periods is not None else max(20, window // 2)
    shifted = series.shift(1)
    mu = shifted.rolling(window=window, min_periods=mp).mean()
    sd = shifted.rolling(window=window, min_periods=mp).std(ddof=1)
    return (series - mu) / (sd + EPS)


def realized_vol_annual(close: pd.Series, window: int = 20) -> pd.Series:
    """Annualized causal realized volatility using lagged daily log returns."""
    log_ret = np.log(close / close.shift(1))
    return log_ret.rolling(window=window, min_periods=window).std(ddof=1) * np.sqrt(252.0)


def make_status_series(score: pd.Series, stale_mask: pd.Series | None = None) -> pd.Series:
    """Label each bar ok / warmup / stale_neutral cleanly."""
    st = pd.Series("ok", index=score.index, dtype="object")
    if stale_mask is not None:
        st = st.mask(stale_mask, "stale_neutral")
    st = st.mask(score.isna(), "warmup")
    return st


def build_base_indicators(df: pd.DataFrame, cfg: Dict[str, Any]) -> pd.DataFrame:
    """Compute common technical indicators shared across decision/risk/charts."""
    f1_p = cfg["factors"]["params"]["F1_trend_efficiency"]
    f5_p = cfg["factors"]["params"]["F5_aadi_divergence"]
    atr_win = int(f1_p.get("atr_window", 14))
    vol_win = int(f5_p.get("vol_window", 20))

    price = df["adj_close"]
    atr = wilder_atr(df["adj_high"], df["adj_low"], price, window=atr_win)
    ema_fast = price.ewm(span=int(f1_p.get("ema_fast", 50)), adjust=False, min_periods=int(f1_p.get("ema_fast", 50))).mean()
    ema_slow = price.ewm(span=int(f1_p.get("ema_slow", 200)), adjust=False, min_periods=int(f1_p.get("ema_slow", 200))).mean()
    sma50 = price.rolling(50, min_periods=50).mean()
    sma200 = price.rolling(200, min_periods=200).mean()
    rvol20 = realized_vol_annual(price, window=vol_win)
    atr_pct = atr / (price + EPS)
    atr_pct_med = atr_pct.shift(1).rolling(252, min_periods=60).median()

    out = pd.DataFrame(index=df.index)
    out["atr_14"] = atr
    out["ema_50"] = ema_fast
    out["ema_200"] = ema_slow
    out["sma_50"] = sma50
    out["sma_200"] = sma200
    out["realized_vol_20"] = rvol20
    out["atr_pct"] = atr_pct
    out["atr_pct_median_252"] = atr_pct_med
    return out


def format_note_series(index: pd.Index, values: List[str]) -> pd.Series:
    return pd.Series(values, index=index, dtype="object")

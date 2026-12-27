"""Shared runtime service cache & safe JSON sanitization helpers."""

from __future__ import annotations

import json
import math
from typing import Any, Dict, Tuple

import pandas as pd

from app.config_loader import canonical_hash, load_active_config, load_default_config, load_locked_config
from app.data.loaders import MarketDataset, load_market_dataset
from app.factors.base import FactorOutput, build_base_indicators
from app.factors.registry import compute_all_factors


def sanitize_json(obj: Any) -> Any:
    """Convert NaN/Inf floats to None recursively for RFC-compliant JSON."""
    if isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            return None
        return obj
    if isinstance(obj, dict):
        return {k: sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [sanitize_json(x) for x in obj]
    return obj


class WorkspaceState:
    """Caches frozen MarketDataset and baseline factor outputs in memory."""

    def __init__(self) -> None:
        self._dataset: MarketDataset | None = None
        self._base_cfg: Dict[str, Any] | None = None
        self._base_cfg_hash: str = ""
        self._base_factors: Dict[str, FactorOutput] | None = None
        self._base_indicators: pd.DataFrame | None = None

    def get_bundle(self) -> Tuple[MarketDataset, Dict[str, Any], Dict[str, FactorOutput], pd.DataFrame]:
        ds = self._dataset or load_market_dataset()
        cfg = load_active_config()
        c_hash = canonical_hash(cfg)
        if self._dataset is None or self._base_cfg_hash != c_hash or self._base_factors is None or self._base_indicators is None:
            self._dataset = ds
            self._base_cfg = cfg
            self._base_cfg_hash = c_hash
            self._base_factors = compute_all_factors(ds.frame, cfg)
            self._base_indicators = build_base_indicators(ds.frame, cfg)
        return self._dataset, self._base_cfg, self._base_factors, self._base_indicators

    def resolve_split(self, cfg: Dict[str, Any], df: pd.DataFrame, split: str) -> Tuple[str, str]:
        sp = cfg["splits"]
        actual_end = df.index.max().strftime("%Y-%m-%d")
        if split == "train":
            return sp["train_start"], min(sp["train_end"], actual_end)
        if split == "val":
            return sp["val_start"], min(sp["val_end"], actual_end)
        if split == "holdout":
            return sp["holdout_start"], min(sp["holdout_end"], actual_end)
        if split == "full":
            return sp["train_start"], actual_end
        raise ValueError(f"Unknown split: {split}")


workspace_state = WorkspaceState()

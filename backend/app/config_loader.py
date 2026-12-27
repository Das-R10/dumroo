"""Configuration loading, validation, locking, and deterministic hashing."""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Optional

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = REPO_ROOT / "config"
DATA_RAW_DIR = REPO_ROOT / "data" / "raw"
DATA_RUNS_DIR = REPO_ROOT / "data" / "runs"
DOCS_DIR = REPO_ROOT / "docs"
DEFAULT_CONFIG_PATH = CONFIG_DIR / "strategy_default.yaml"
LOCKED_CONFIG_PATH = CONFIG_DIR / "strategy_lock.json"
HOLDOUT_LOG_PATH = DATA_RUNS_DIR / "holdout_runs.log"


def canonical_hash(obj: Dict[str, Any]) -> str:
    """Compute a stable SHA-256 hex digest (first 16 chars) for a config dict."""
    payload = json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    """Recursively merge override values onto a deep copy of base."""
    merged = copy.deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(merged.get(k), dict):
            merged[k] = deep_merge(merged[k], v)
        else:
            merged[k] = copy.deepcopy(v)
    return merged


def validate_config(cfg: Dict[str, Any]) -> None:
    """Validate structural and quantitative invariants of a strategy config."""
    weights = cfg.get("factors", {}).get("weights", {})
    enabled = cfg.get("factors", {}).get("enabled", {})
    if not weights:
        raise ValueError("factors.weights must not be empty")
    for fid, w in weights.items():
        if w < 0 or w > 1:
            raise ValueError(f"Weight for {fid} must be in [0, 1], got {w}")
    active_sum = sum(w for fid, w in weights.items() if enabled.get(fid, True))
    if active_sum <= 0:
        raise ValueError("At least one enabled factor must have positive weight")
    if abs(sum(weights.values()) - 1.0) > 1e-4 and all(enabled.get(fid, True) for fid in weights):
        raise ValueError(f"All-enabled factor weights must sum to 1.0, got {sum(weights.values()):.6f}")

    dec = cfg["decision"]
    if dec["long_exit_threshold"] >= dec["buy_entry_threshold"]:
        raise ValueError("long_exit_threshold must be strictly less than buy_entry_threshold (hysteresis)")

    risk = cfg["risk"]
    if not (0 < risk["max_risk_per_trade"] <= 0.05):
        raise ValueError("max_risk_per_trade must be in (0, 0.05]")
    if not (0 < risk["max_position_pct"] <= 1.0):
        raise ValueError("max_position_pct must be in (0, 1.0]")
    if risk["hard_dd_threshold"] >= risk["soft_dd_threshold"]:
        raise ValueError("hard_dd_threshold must be more negative than soft_dd_threshold")
    if risk["soft_dd_threshold"] >= 0:
        raise ValueError("soft_dd_threshold must be negative")


def load_default_config(path: Path = DEFAULT_CONFIG_PATH) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    validate_config(cfg)
    return cfg


def load_locked_config(path: Path = LOCKED_CONFIG_PATH) -> Optional[Dict[str, Any]]:
    if not path.exists():
        return None
    with open(path, "r", encoding="utf-8") as f:
        payload = json.load(f)
    return payload


def load_active_config(override: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Load locked config if present, else default, then apply optional override."""
    locked = load_locked_config()
    base = copy.deepcopy(locked["config"]) if locked else load_default_config()
    if override:
        base = deep_merge(base, override)
    validate_config(base)
    return base


def save_locked_config(cfg: Dict[str, Any], rationale: str, validation_summary: Dict[str, Any]) -> Dict[str, Any]:
    """Persist the frozen validated strategy config with SHA-256 checksum."""
    validate_config(cfg)
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    digest = canonical_hash(cfg)
    payload = {
        "config_hash": digest,
        "rationale": rationale,
        "validation_summary": validation_summary,
        "config": cfg,
    }
    with open(LOCKED_CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    return payload

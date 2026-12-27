"""Pydantic v2 request and response schemas for FactorLens REST API."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class ErrorEnvelope(BaseModel):
    error_code: str
    message: str
    details: Dict[str, Any] = Field(default_factory=dict)


class BacktestRequest(BaseModel):
    split: Literal["train", "val", "holdout", "full"] = "val"
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    unlock_holdout: bool = False
    strategy_override: Optional[Dict[str, Any]] = None
    flat_round_trip_bps: Optional[float] = Field(default=None, ge=0.0, le=200.0)
    include_benchmarks: bool = True


class AblationRequest(BaseModel):
    split: Literal["train", "val", "full", "holdout"] = "val"
    unlock_holdout: bool = False
    strategy_override: Optional[Dict[str, Any]] = None


class WalkForwardRequest(BaseModel):
    mode: Literal["prior", "equal", "adaptive"] = "prior"
    train_years: int = Field(default=2, ge=1, le=4)
    oos_months: int = Field(default=6, ge=3, le=12)


class CostSweepRequest(BaseModel):
    split: Literal["train", "val", "full", "holdout"] = "full"
    unlock_holdout: bool = False
    bps_list: List[float] = Field(default_factory=lambda: [0.0, 2.0, 5.0, 10.0, 20.0])


class ReportExportRequest(BaseModel):
    format: Literal["md", "json", "csv"] = "md"
    split: Literal["train", "val", "full", "holdout"] = "full"
    unlock_holdout: bool = False

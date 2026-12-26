"""Immutable stage-level timing and execution telemetry models."""
from __future__ import annotations

from pydantic import Field

from brainiac_backend.domain.models.base import ImmutableModel


class PipelineMetrics(ImmutableModel):
    """Exact stage-level latency and model telemetry for Zone 4 compilation."""

    ir_hash_ms: float = Field(ge=0.0, default=0.0)
    blueprint_diff_ms: float = Field(ge=0.0, default=0.0)
    cache_lookup_ms: float = Field(ge=0.0, default=0.0)
    llm_synthesis_ms: float = Field(ge=0.0, default=0.0)
    bootstrap_ms: float = Field(ge=0.0, default=0.0)
    disk_io_ms: float = Field(ge=0.0, default=0.0)
    total_ms: float = Field(ge=0.0, default=0.0)
    cache_hit: bool = False
    model_used: str
    retry_count: int = Field(ge=0, default=0)

"""Immutable domain value objects: AgentStatus, ToolParameter, ToolDefinition, SpawnMetrics."""
from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class _FrozenValueObject(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


class AgentStatus(StrEnum):
    INITIALIZED = "initialized"
    READY = "ready"


class ToolParameter(_FrozenValueObject):
    """Single typed method parameter parsed from UnifiedIR."""

    name: str = Field(min_length=1)
    param_type: str = Field(min_length=1)


class ToolDefinition(_FrozenValueObject):
    """Declarative tool metadata bound to an authorized Tier-3 WorkerAgent."""

    tool_id: str = Field(min_length=2)
    description: str = Field(min_length=1)
    parameters: tuple[ToolParameter, ...] = ()
    returns: str = Field(default="void", min_length=1)


class SpawnMetrics(_FrozenValueObject):
    """Instantiation counts and exact perf_counter millisecond telemetry."""

    agent_count: int = Field(ge=0)
    coordinator_count: int = Field(ge=0)
    worker_count: int = Field(ge=0)
    total_tools_bound: int = Field(ge=0)
    load_ms: float = Field(ge=0.0)
    spawn_ms: float = Field(ge=0.0)
    total_ms: float = Field(ge=0.0)

"""Immutable Pydantic v2 contract models matching Zone 4's bootstrapped_runtime.json."""
from __future__ import annotations

from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator


class AgentTier(StrEnum):
    TIER_1_COORDINATOR = "tier_1_coordinator"
    TIER_2_COORDINATOR = "tier_2_coordinator"
    TIER_3_WORKER = "tier_3_worker"


class WorkerSpecialty(StrEnum):
    MEMORY_SPECIALIST = "memory_specialist"
    ANALYTICAL_REASONER = "analytical_reasoner"
    SANDBOX_CODER = "sandbox_coder"


class AgentSpecContract(BaseModel):
    """Strict, frozen agent specification contract embedded in bootstrapped_runtime.json."""

    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)

    agent_id: Annotated[str, Field(min_length=2, pattern=r"^[a-z0-9_]+$")]
    role: str
    mapped_blueprint_role_id: str | None = None
    tier: AgentTier
    description: str
    specialty: WorkerSpecialty | None = None
    allowed_tool_ids: tuple[str, ...] = ()
    delegates_to: tuple[str, ...] = ()

    @property
    def is_coordinator(self) -> bool:
        return self.tier in (AgentTier.TIER_1_COORDINATOR, AgentTier.TIER_2_COORDINATOR)

    @model_validator(mode="after")
    def enforce_tier_invariants(self) -> AgentSpecContract:
        if self.is_coordinator:
            if self.allowed_tool_ids:
                raise ValueError(
                    f"Coordinator '{self.agent_id}' cannot bind tools: {self.allowed_tool_ids}"
                )
            if not self.delegates_to:
                raise ValueError(
                    f"Coordinator '{self.agent_id}' must declare a non-empty delegates_to tuple."
                )
            if self.agent_id in self.delegates_to:
                raise ValueError(f"Coordinator '{self.agent_id}' cannot self-delegate.")
        else:
            if self.specialty is None:
                raise ValueError(f"Tier-3 worker '{self.agent_id}' must declare a specialty.")
            if self.delegates_to:
                raise ValueError(
                    f"Tier-3 worker '{self.agent_id}' must have an empty delegates_to tuple."
                )
        return self


class CompiledAgentContract(BaseModel):
    """Frozen compiled agent entry pairing its spec with its compiled persona prompt."""

    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)

    spec: AgentSpecContract
    system_prompt: Annotated[str, Field(min_length=1)]


class RuntimeContract(BaseModel):
    """Top-level contract ingested from bootstrapped_runtime.json.

    Uses `extra='ignore'` so Zone 5 orchestration fields (`holons_by_id`, `trap_lookup`)
    do not couple agent instantiation to downstream routing structures.
    """

    model_config = ConfigDict(frozen=True, extra="ignore", str_strip_whitespace=True)

    organization_name: str
    manifest_signature: str
    entry_holon_id: str
    agents_by_id: dict[str, CompiledAgentContract]

    @model_validator(mode="after")
    def enforce_agent_references(self) -> RuntimeContract:
        if not self.agents_by_id:
            raise ValueError("RuntimeContract.agents_by_id must not be empty.")

        known_ids = set(self.agents_by_id)
        for key, compiled in self.agents_by_id.items():
            if key != compiled.spec.agent_id:
                raise ValueError(
                    f"agents_by_id key '{key}' does not match spec.agent_id "
                    f"'{compiled.spec.agent_id}'."
                )
            missing_targets = sorted(set(compiled.spec.delegates_to) - known_ids)
            if missing_targets:
                raise ValueError(
                    f"Coordinator '{key}' delegates_to unknown agents: {missing_targets}"
                )
        return self

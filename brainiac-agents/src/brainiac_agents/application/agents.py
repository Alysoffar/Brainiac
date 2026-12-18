"""Immutable CoordinatorAgent and WorkerAgent runtime agent objects."""
from __future__ import annotations

import uuid
from collections.abc import Mapping, Sequence
from types import MappingProxyType
from typing import Any, NoReturn

from brainiac_agents.domain.contract import AgentSpecContract, AgentTier
from brainiac_agents.domain.exceptions import CapabilityViolationError
from brainiac_agents.domain.models import AgentStatus, ToolDefinition


class CoordinatorAgent:
    """Frozen runtime agent object for delegation-only Tier 1 & Tier 2 coordinators."""

    __slots__ = ("_delegates_to", "_instance_id", "_spec", "_status", "_system_prompt")

    def __init__(
        self,
        *,
        spec: AgentSpecContract,
        system_prompt: str,
        delegates_to: tuple[str, ...] | None = None,
        instance_id: str | None = None,
        status: AgentStatus = AgentStatus.READY,
        tools: Mapping[str, ToolDefinition] | Sequence[ToolDefinition] | None = None,
    ) -> None:
        if not spec.is_coordinator:
            raise CapabilityViolationError(
                f"CoordinatorAgent requires a Tier 1/2 spec, got '{spec.tier.value}'."
            )
        if spec.allowed_tool_ids or tools:
            raise CapabilityViolationError(
                f"CoordinatorAgent '{spec.agent_id}' holds zero tools and cannot bind tools."
            )

        resolved_delegates = delegates_to if delegates_to is not None else spec.delegates_to
        if not resolved_delegates:
            raise CapabilityViolationError(
                f"CoordinatorAgent '{spec.agent_id}' requires a non-empty delegates_to tuple."
            )
        if tuple(resolved_delegates) != spec.delegates_to:
            raise CapabilityViolationError(
                f"CoordinatorAgent '{spec.agent_id}' delegates_to does not match spec.delegates_to."
            )
        if spec.agent_id in resolved_delegates:
            raise CapabilityViolationError(
                f"CoordinatorAgent '{spec.agent_id}' cannot self-delegate."
            )
        if not system_prompt.strip():
            raise CapabilityViolationError(
                f"CoordinatorAgent '{spec.agent_id}' requires a non-empty system_prompt."
            )

        object.__setattr__(self, "_instance_id", instance_id or str(uuid.uuid4()))
        object.__setattr__(self, "_spec", spec)
        object.__setattr__(self, "_system_prompt", system_prompt)
        object.__setattr__(self, "_delegates_to", tuple(resolved_delegates))
        object.__setattr__(self, "_status", status)

    def __setattr__(self, name: str, value: Any) -> NoReturn:
        raise AttributeError(f"CoordinatorAgent is immutable; cannot set '{name}'.")

    def __delattr__(self, name: str) -> NoReturn:
        raise AttributeError(f"CoordinatorAgent is immutable; cannot delete '{name}'.")

    @property
    def instance_id(self) -> str:
        val: str = self._instance_id  # type: ignore[attr-defined]
        return val

    @property
    def agent_id(self) -> str:
        return self.spec.agent_id

    @property
    def spec(self) -> AgentSpecContract:
        val: AgentSpecContract = self._spec  # type: ignore[attr-defined]
        return val

    @property
    def system_prompt(self) -> str:
        val: str = self._system_prompt  # type: ignore[attr-defined]
        return val

    @property
    def delegates_to(self) -> tuple[str, ...]:
        val: tuple[str, ...] = self._delegates_to  # type: ignore[attr-defined]
        return val

    @property
    def status(self) -> AgentStatus:
        val: AgentStatus = self._status  # type: ignore[attr-defined]
        return val

    def can_delegate_to(self, target_agent_id: str) -> bool:
        return target_agent_id in self.delegates_to


class WorkerAgent:
    """Frozen runtime agent object for Tier 3 workers with strictly scoped tools."""

    __slots__ = ("_bound_tools", "_instance_id", "_spec", "_status", "_system_prompt")

    def __init__(
        self,
        *,
        spec: AgentSpecContract,
        system_prompt: str,
        bound_tools: Mapping[str, ToolDefinition],
        instance_id: str | None = None,
        status: AgentStatus = AgentStatus.READY,
    ) -> None:
        if spec.tier != AgentTier.TIER_3_WORKER:
            raise CapabilityViolationError(
                f"WorkerAgent requires a tier_3_worker spec, got '{spec.tier.value}'."
            )
        if spec.specialty is None:
            raise CapabilityViolationError(
                f"WorkerAgent '{spec.agent_id}' must declare a WorkerSpecialty."
            )
        if spec.delegates_to:
            raise CapabilityViolationError(
                f"WorkerAgent '{spec.agent_id}' cannot hold delegates_to targets."
            )
        if not system_prompt.strip():
            raise CapabilityViolationError(
                f"WorkerAgent '{spec.agent_id}' requires a non-empty system_prompt."
            )

        expected_keys = set(spec.allowed_tool_ids)
        provided_keys = set(bound_tools.keys())
        if provided_keys != expected_keys:
            extra = sorted(provided_keys - expected_keys)
            missing = sorted(expected_keys - provided_keys)
            raise CapabilityViolationError(
                f"WorkerAgent '{spec.agent_id}' bound_tools mismatch "
                f"(unauthorized={extra}, missing={missing})."
            )

        copied_tools: dict[str, ToolDefinition] = {}
        for key in spec.allowed_tool_ids:
            tool = bound_tools[key]
            if tool.tool_id != key:
                raise CapabilityViolationError(
                    f"WorkerAgent '{spec.agent_id}' tool key '{key}' mismatches "
                    f"ToolDefinition.tool_id '{tool.tool_id}'."
                )
            copied_tools[key] = tool

        object.__setattr__(self, "_instance_id", instance_id or str(uuid.uuid4()))
        object.__setattr__(self, "_spec", spec)
        object.__setattr__(self, "_system_prompt", system_prompt)
        object.__setattr__(self, "_bound_tools", MappingProxyType(copied_tools))
        object.__setattr__(self, "_status", status)

    def __setattr__(self, name: str, value: Any) -> NoReturn:
        raise AttributeError(f"WorkerAgent is immutable; cannot set '{name}'.")

    def __delattr__(self, name: str) -> NoReturn:
        raise AttributeError(f"WorkerAgent is immutable; cannot delete '{name}'.")

    @property
    def instance_id(self) -> str:
        val: str = self._instance_id  # type: ignore[attr-defined]
        return val

    @property
    def agent_id(self) -> str:
        return self.spec.agent_id

    @property
    def spec(self) -> AgentSpecContract:
        val: AgentSpecContract = self._spec  # type: ignore[attr-defined]
        return val

    @property
    def system_prompt(self) -> str:
        val: str = self._system_prompt  # type: ignore[attr-defined]
        return val

    @property
    def bound_tools(self) -> Mapping[str, ToolDefinition]:
        val: Mapping[str, ToolDefinition] = self._bound_tools  # type: ignore[attr-defined]
        return val

    @property
    def status(self) -> AgentStatus:
        val: AgentStatus = self._status  # type: ignore[attr-defined]
        return val

    def has_tool(self, tool_id: str) -> bool:
        return tool_id in self.bound_tools

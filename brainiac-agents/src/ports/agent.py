"""SpawnedAgentPort protocol exposing read-only properties of initialized agents."""
from __future__ import annotations

from typing import Protocol, runtime_checkable

from ..domain.contract import AgentSpecContract
from ..domain.models import AgentStatus


@runtime_checkable
class SpawnedAgentPort(Protocol):
    """Uniform read-only interface implemented by CoordinatorAgent and WorkerAgent."""

    @property
    def instance_id(self) -> str: ...

    @property
    def agent_id(self) -> str: ...

    @property
    def spec(self) -> AgentSpecContract: ...

    @property
    def system_prompt(self) -> str: ...

    @property
    def status(self) -> AgentStatus: ...

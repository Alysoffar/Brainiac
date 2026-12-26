"""AgentFactory and SpawnedAgentPool for pure Zone 4 contract instantiation."""
from __future__ import annotations

import time
from dataclasses import dataclass

from brainiac_agents.application.agents import CoordinatorAgent, WorkerAgent
from brainiac_agents.domain.contract import RuntimeContract
from brainiac_agents.domain.exceptions import AgentNotFoundError
from brainiac_agents.domain.models import SpawnMetrics
from brainiac_agents.ports.tools import ToolRegistryPort


@dataclass(frozen=True)
class SpawnedAgentPool:
    """Immutable pool of initialized CoordinatorAgent and WorkerAgent objects."""

    organization_name: str
    manifest_signature: str
    coordinators: dict[str, CoordinatorAgent]
    workers: dict[str, WorkerAgent]
    metrics: SpawnMetrics

    def get(self, agent_id: str) -> CoordinatorAgent | WorkerAgent:
        if agent_id in self.coordinators:
            return self.coordinators[agent_id]
        if agent_id in self.workers:
            return self.workers[agent_id]
        raise AgentNotFoundError(f"Agent '{agent_id}' not found in SpawnedAgentPool.")

    def all_agents(self) -> tuple[CoordinatorAgent | WorkerAgent, ...]:
        return (*self.coordinators.values(), *self.workers.values())


class AgentFactory:
    """Instantiates live, capability-scoped CoordinatorAgent & WorkerAgent objects."""

    def __init__(self, tool_registry: ToolRegistryPort) -> None:
        self._tool_registry = tool_registry

    def spawn(self, contract: RuntimeContract, load_ms: float = 0.0) -> SpawnedAgentPool:
        t0 = time.perf_counter()

        coordinators: dict[str, CoordinatorAgent] = {}
        workers: dict[str, WorkerAgent] = {}
        total_tools_bound = 0

        for agent_id, compiled in contract.agents_by_id.items():
            if compiled.spec.is_coordinator:
                coordinators[agent_id] = CoordinatorAgent(
                    spec=compiled.spec,
                    system_prompt=compiled.system_prompt,
                    delegates_to=compiled.spec.delegates_to,
                )
            else:
                scoped_tools = self._tool_registry.resolve_scoped_tools(
                    compiled.spec.allowed_tool_ids
                )
                workers[agent_id] = WorkerAgent(
                    spec=compiled.spec,
                    system_prompt=compiled.system_prompt,
                    bound_tools=scoped_tools,
                )
                total_tools_bound += len(scoped_tools)

        spawn_ms = (time.perf_counter() - t0) * 1000.0
        safe_load_ms = max(0.0, load_ms)
        total_ms = safe_load_ms + spawn_ms

        metrics = SpawnMetrics(
            agent_count=len(coordinators) + len(workers),
            coordinator_count=len(coordinators),
            worker_count=len(workers),
            total_tools_bound=total_tools_bound,
            load_ms=round(safe_load_ms, 3),
            spawn_ms=round(spawn_ms, 3),
            total_ms=round(total_ms, 3),
        )
        return SpawnedAgentPool(
            organization_name=contract.organization_name,
            manifest_signature=contract.manifest_signature,
            coordinators=coordinators,
            workers=workers,
            metrics=metrics,
        )

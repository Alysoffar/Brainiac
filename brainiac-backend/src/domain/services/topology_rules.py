"""Deterministic topology rules applied to LLM-generated drafts.

These checks depend on the organization's UnifiedIR (e.g. which tools exist), so they
cannot live inside the manifest models themselves.
"""
from __future__ import annotations

from collections.abc import Iterable, Sequence

from ..models.manifest import AgentSpec, AgentTier, HolonSpec
from ..models.unified_ir import UnifiedIR

_COORDINATOR_TIERS = (AgentTier.TIER_1_COORDINATOR, AgentTier.TIER_2_COORDINATOR)
_NON_TOOL_VISIBILITIES = frozenset({"private", "protected"})


class TopologyRuleViolation(ValueError):
    """Raised when a draft topology breaks one or more IR-dependent rules."""

    def __init__(self, violations: Sequence[str]) -> None:
        self.violations: tuple[str, ...] = tuple(violations)
        super().__init__("; ".join(self.violations))


def tool_id(entity_name: str, method_name: str) -> str:
    """Canonical tool identifier: `Entity.method`."""
    return f"{entity_name}.{method_name}"


def _workflow_tool_ids_without_data_model(ir: UnifiedIR) -> set[str]:
    if ir.data_model.entities:
        return set()
    return {
        tool_id(step.target_entity_id.removeprefix("ent_"), step.method_name)
        for workflow in ir.business_ops.workflows
        for step in workflow.steps
    }


def extract_available_tools(ir: UnifiedIR) -> tuple[str, ...]:
    """Collect every callable entity method in the IR as a sorted, de-duplicated tool list.

    Private/protected methods are internal implementation details and are not exposed.
    If no UML entities exist, workflow steps are the available operation declarations.
    """
    tools = {
        tool_id(entity.name, method.name)
        for entity in ir.data_model.entities
        for method in entity.methods
        if method.visibility.lower() not in _NON_TOOL_VISIBILITIES
    }
    tools.update(_workflow_tool_ids_without_data_model(ir))
    return tuple(sorted(tools))


def extract_concrete_tools(ir: UnifiedIR) -> tuple[str, ...]:
    """Collect concrete entity methods or explicitly declared workflow operations."""
    tools = {
        tool_id(entity.name, method.name)
        for entity in ir.data_model.entities
        if entity.kind.strip().lower() == "class"
        for method in entity.methods
        if method.visibility.lower() not in _NON_TOOL_VISIBILITIES
    }
    tools.update(_workflow_tool_ids_without_data_model(ir))
    return tuple(sorted(tools))


def find_topology_violations(
    *,
    agents: Iterable[AgentSpec],
    holons: Iterable[HolonSpec],
    available_tools: Iterable[str],
) -> tuple[str, ...]:
    """Return human-readable rule violations (empty tuple means the topology is valid)."""
    known_tools = set(available_tools)
    holon_members = {agent_id for holon in holons for agent_id in holon.member_agent_ids}
    violations: list[str] = []

    for agent in agents:
        in_holon = agent.agent_id in holon_members

        if agent.tier == AgentTier.TIER_3_WORKER and not in_holon:
            violations.append(
                f"Tier 3 worker '{agent.agent_id}' is not a member of any holon; "
                "add it to at least one holon's member_agent_ids."
            )
        if agent.tier in _COORDINATOR_TIERS and not in_holon and not agent.delegates_to:
            violations.append(
                f"Coordinator '{agent.agent_id}' sits outside every holon and has an empty "
                "delegates_to; either add it to a holon or give it delegation targets."
            )

        unknown = sorted(set(agent.allowed_tool_ids) - known_tools)
        if unknown:
            violations.append(
                f"Agent '{agent.agent_id}' binds unknown tool ids {unknown}; "
                "use only ids from available_tools, verbatim."
            )

    return tuple(violations)


def enforce_topology_rules(
    *,
    agents: Iterable[AgentSpec],
    holons: Iterable[HolonSpec],
    available_tools: Iterable[str],
) -> None:
    """Raise TopologyRuleViolation if any rule is broken."""
    violations = find_topology_violations(
        agents=agents, holons=holons, available_tools=available_tools
    )
    if violations:
        raise TopologyRuleViolation(violations)

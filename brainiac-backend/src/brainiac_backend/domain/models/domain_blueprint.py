"""Predefined organization templates with optional default AI topology building blocks."""
from __future__ import annotations

from typing import Annotated

from pydantic import Field, model_validator

from brainiac_backend.domain.models.base import ImmutableModel
from brainiac_backend.domain.models.manifest import AgentSpec, HolonSpec


class StandardRole(ImmutableModel):
    role_id: Annotated[str, Field(min_length=2, pattern=r"^[a-z0-9_]+$")]
    name: str
    department: str
    description: str
    standard_responsibilities: tuple[str, ...] = Field(min_length=1)


class StandardWorkflow(ImmutableModel):
    workflow_id: Annotated[str, Field(min_length=2, pattern=r"^[a-z0-9_]+$")]
    name: str
    participating_role_ids: tuple[str, ...] = Field(min_length=1)
    core_entities: tuple[str, ...] = Field(min_length=1)
    requires_consensus: bool = False


class DomainBlueprint(ImmutableModel):
    """Pre-made organizational template (e.g., HigherEducation, Hospital)."""

    blueprint_id: Annotated[str, Field(min_length=2, pattern=r"^[a-z0-9_]+$")]
    industry: str
    domain_aliases: tuple[str, ...] = ()
    version: str = "1.0.0"
    description: str
    standard_roles: tuple[StandardRole, ...] = Field(min_length=1)
    standard_entities: tuple[str, ...] = ()
    standard_workflows: tuple[StandardWorkflow, ...] = Field(min_length=1)
    default_agents: tuple[AgentSpec, ...] = ()
    default_holons: tuple[HolonSpec, ...] = ()

    @model_validator(mode="after")
    def enforce_blueprint_integrity(self) -> DomainBlueprint:
        role_ids = {r.role_id for r in self.standard_roles}
        if len(role_ids) != len(self.standard_roles):
            raise ValueError("Duplicate role_id in DomainBlueprint.")

        for wf in self.standard_workflows:
            missing = set(wf.participating_role_ids) - role_ids
            if missing:
                raise ValueError(
                    f"Workflow '{wf.workflow_id}' references unknown roles: {sorted(missing)}"
                )

        default_agent_ids = {a.agent_id for a in self.default_agents}
        if len(default_agent_ids) != len(self.default_agents):
            raise ValueError("Duplicate agent_id in DomainBlueprint.default_agents.")

        for agent in self.default_agents:
            if (
                agent.mapped_blueprint_role_id is not None
                and agent.mapped_blueprint_role_id not in role_ids
            ):
                raise ValueError(
                    f"Default agent '{agent.agent_id}' maps to unknown role "
                    f"'{agent.mapped_blueprint_role_id}'."
                )
            if agent.agent_id in agent.delegates_to:
                raise ValueError(f"Default agent '{agent.agent_id}' cannot self-delegate.")
            missing_delegates = set(agent.delegates_to) - default_agent_ids
            if missing_delegates:
                raise ValueError(
                    f"Default agent '{agent.agent_id}' delegates_to unknown default_agents: "
                    f"{sorted(missing_delegates)}"
                )

        default_holon_ids = {h.holon_id for h in self.default_holons}
        if len(default_holon_ids) != len(self.default_holons):
            raise ValueError("Duplicate holon_id in DomainBlueprint.default_holons.")

        for holon in self.default_holons:
            missing_agents = set(holon.member_agent_ids) - default_agent_ids
            if missing_agents:
                raise ValueError(
                    f"Default holon '{holon.holon_id}' references unknown default_agents: "
                    f"{sorted(missing_agents)}"
                )
        return self

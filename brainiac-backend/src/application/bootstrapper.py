"""Cold-start bootstrapper."""
from __future__ import annotations

from brainiac_backend.domain.models.base import ImmutableModel
from brainiac_backend.domain.models.manifest import (
    AgentSpec,
    AgentTier,
    HolonSpec,
)
from brainiac_backend.ports.security import SignedManifest


class CompiledAgent(ImmutableModel):
    """Runtime-ready agent definition with deterministically compiled system prompt."""

    spec: AgentSpec
    system_prompt: str


class CompiledHolon(ImmutableModel):
    """Runtime-ready holon container with its resolved member agents."""

    spec: HolonSpec
    members: tuple[CompiledAgent, ...]


class BootstrappedRuntime(ImmutableModel):
    """Output of Zone 4 Cold-Start Bootstrapper, ready for Zone 5 Production."""

    organization_name: str
    manifest_signature: str
    entry_holon_id: str
    agents_by_id: dict[str, CompiledAgent]
    holons_by_id: dict[str, CompiledHolon]
    trap_lookup: dict[tuple[str, str], str]


class ColdStartBootstrapper:
    """Zone 4 Use Case: SignedManifest -> Deterministic Persona Compilation -> BootstrappedRuntime."""

    def bootstrap(self, signed: SignedManifest) -> BootstrappedRuntime:
        manifest = signed.manifest

        # Phase 1: Deterministic persona compilation
        agents_by_id = {
            spec.agent_id: CompiledAgent(
                spec=spec,
                system_prompt=self._compile_persona(spec, manifest.metadata.organization_name),
            )
            for spec in manifest.agents
        }

        # Phase 2: Holon wiring
        holons_by_id = {
            holon.holon_id: CompiledHolon(
                spec=holon,
                members=tuple(agents_by_id[aid] for aid in holon.member_agent_ids),
            )
            for holon in manifest.holon_registry
        }

        # Phase 3: O(1) DHMT Trap-Table index
        trap_lookup = {
            (rule.source_holon_id, rule.exit_signal): rule.target_holon_id
            for rule in manifest.trap_table
        }

        # Phase 4: Functional readiness check (non-security dry run)
        self._verify_readiness(
            entry_holon_id=manifest.entry_holon_id,
            holons_by_id=holons_by_id,
            agents_by_id=agents_by_id,
        )

        return BootstrappedRuntime(
            organization_name=manifest.metadata.organization_name,
            manifest_signature=signed.signature,
            entry_holon_id=manifest.entry_holon_id,
            agents_by_id=agents_by_id,
            holons_by_id=holons_by_id,
            trap_lookup=trap_lookup,
        )

    @staticmethod
    def _compile_persona(spec: AgentSpec, organization_name: str) -> str:
        lines = [
            f"You are '{spec.agent_id}' ({spec.role}) operating for {organization_name}.",
            f"Tier: {spec.tier.value}",
            f"Responsibilities: {spec.description}",
        ]
        if spec.tier in (AgentTier.TIER_1_COORDINATOR, AgentTier.TIER_2_COORDINATOR):
            targets = ", ".join(spec.delegates_to) if spec.delegates_to else "none"
            lines.append("Constraint: You are DELEGATION-ONLY. You cannot invoke tools directly.")
            lines.append(f"Allowed delegation targets: {targets}")
        else:
            tools = ", ".join(spec.allowed_tool_ids) if spec.allowed_tool_ids else "none"
            lines.append(f"Specialty: {spec.specialty.value if spec.specialty else 'unspecified'}")
            lines.append(f"Authorized tools: {tools}")
        return "\n".join(lines)

    @staticmethod
    def _verify_readiness(
        *,
        entry_holon_id: str,
        holons_by_id: dict[str, CompiledHolon],
        agents_by_id: dict[str, CompiledAgent],
    ) -> None:
        if entry_holon_id not in holons_by_id:
            raise RuntimeError(f"Bootstrap failed: entry holon '{entry_holon_id}' missing.")
        for agent_id, compiled in agents_by_id.items():
            if not compiled.system_prompt.strip():
                raise RuntimeError(f"Bootstrap failed: empty persona for '{agent_id}'.")
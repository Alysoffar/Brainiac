"""Serializes an instantiated SpawnedAgentPool into a portable JSON snapshot."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from brainiac_agents.application.agents import CoordinatorAgent, WorkerAgent
from brainiac_agents.application.factory import SpawnedAgentPool
from brainiac_agents.domain.exceptions import ContractLoadError


class JsonSnapshotExporter:
    """Exports spawned agent instances (plus optional pass-through holon/trap metadata)."""

    def export(
        self,
        pool: SpawnedAgentPool,
        *,
        output_path: Path,
        source_runtime_path: Path | None = None,
    ) -> Path:
        passthrough = self._extract_passthrough(source_runtime_path)

        serialized_agents: list[dict[str, Any]] = []
        for agent in pool.all_agents():
            spec = agent.spec
            if isinstance(agent, CoordinatorAgent):
                delegates_to = list(agent.delegates_to)
                bound_tools: list[dict[str, Any]] = []
            elif isinstance(agent, WorkerAgent):
                delegates_to = []
                bound_tools = [
                    tool.model_dump(mode="json") for tool in agent.bound_tools.values()
                ]
            else:
                delegates_to = list(spec.delegates_to)
                bound_tools = []

            serialized_agents.append(
                {
                    "instance_id": agent.instance_id,
                    "agent_id": agent.agent_id,
                    "role": spec.role,
                    "mapped_blueprint_role_id": spec.mapped_blueprint_role_id,
                    "tier": spec.tier.value,
                    "specialty": spec.specialty.value if spec.specialty is not None else None,
                    "status": agent.status.value,
                    "description": spec.description,
                    "system_prompt": agent.system_prompt,
                    "delegates_to": delegates_to,
                    "bound_tools": bound_tools,
                }
            )

        payload: dict[str, Any] = {
            "organization_name": pool.organization_name,
            "manifest_signature": pool.manifest_signature,
            "metrics": pool.metrics.model_dump(mode="json"),
            "agents": serialized_agents,
        }
        payload.update(passthrough)

        try:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        except OSError as exc:
            raise ContractLoadError(
                f"Failed to write spawned snapshot to '{output_path}': {exc}"
            ) from exc

        return output_path

    @staticmethod
    def _extract_passthrough(source_runtime_path: Path | None) -> dict[str, Any]:
        if source_runtime_path is None or not source_runtime_path.is_file():
            return {}
        try:
            raw = json.loads(source_runtime_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        if not isinstance(raw, dict):
            return {}

        out: dict[str, Any] = {}
        entry_holon_id = raw.get("entry_holon_id")
        if isinstance(entry_holon_id, str):
            out["entry_holon_id"] = entry_holon_id

        raw_holons = raw.get("holons_by_id")
        if isinstance(raw_holons, dict):
            holon_specs: dict[str, Any] = {}
            for holon_id, holon_entry in raw_holons.items():
                if isinstance(holon_entry, dict) and isinstance(holon_entry.get("spec"), dict):
                    holon_specs[str(holon_id)] = holon_entry["spec"]
                elif isinstance(holon_entry, dict):
                    holon_specs[str(holon_id)] = holon_entry
            out["holons_by_id"] = holon_specs

        raw_traps = raw.get("trap_lookup")
        if isinstance(raw_traps, dict):
            out["trap_lookup"] = {str(k): str(v) for k, v in raw_traps.items()}

        return out

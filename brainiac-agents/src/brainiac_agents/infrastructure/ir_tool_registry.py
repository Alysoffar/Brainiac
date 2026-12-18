"""IRToolRegistry building scoped ToolDefinitions from UnifiedIR JSON or placeholder IDs."""
from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from brainiac_agents.domain.exceptions import ContractLoadError, ToolNotFoundError
from brainiac_agents.domain.models import ToolDefinition, ToolParameter


class IRToolRegistry:
    """ToolRegistryPort adapter keyed by `Entity.method`."""

    def __init__(
        self,
        tools: Mapping[str, ToolDefinition] | None = None,
        *,
        strict: bool = False,
    ) -> None:
        self._tools: dict[str, ToolDefinition] = dict(tools) if tools is not None else {}
        self._strict = strict

    @classmethod
    def from_ir_file(cls, ir_path: Path, *, strict: bool = False) -> IRToolRegistry:
        if not ir_path.is_file():
            raise ContractLoadError(f"UnifiedIR file not found: {ir_path}")
        try:
            raw = json.loads(ir_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ContractLoadError(f"Failed to parse UnifiedIR JSON '{ir_path}': {exc}") from exc

        if not isinstance(raw, dict):
            raise ContractLoadError(f"UnifiedIR root must be a JSON object: {ir_path}")

        parsed = cls._extract_tools_from_ir(raw)
        return cls(parsed, strict=strict)

    def resolve_scoped_tools(
        self,
        allowed_tool_ids: tuple[str, ...],
    ) -> dict[str, ToolDefinition]:
        scoped: dict[str, ToolDefinition] = {}
        for tool_id in allowed_tool_ids:
            existing = self._tools.get(tool_id)
            if existing is not None:
                scoped[tool_id] = existing
            elif self._strict:
                raise ToolNotFoundError(
                    f"Tool '{tool_id}' was not found in IRToolRegistry (strict=True)."
                )
            else:
                scoped[tool_id] = self._build_placeholder(tool_id)
        return scoped

    @staticmethod
    def _extract_tools_from_ir(raw_ir: dict[str, Any]) -> dict[str, ToolDefinition]:
        data_model = raw_ir.get("data_model", {})
        entities = data_model.get("entities", []) if isinstance(data_model, dict) else []
        tools: dict[str, ToolDefinition] = {}

        for entity in entities:
            if not isinstance(entity, dict):
                continue
            entity_name = str(entity.get("name", "")).strip()
            methods = entity.get("methods", [])
            if not entity_name or not isinstance(methods, list):
                continue

            for method in methods:
                if not isinstance(method, dict):
                    continue
                visibility = str(method.get("visibility", "public")).strip().lower()
                if visibility in ("private", "protected"):
                    continue
                method_name = str(method.get("name", "")).strip()
                if not method_name:
                    continue

                tool_id = f"{entity_name}.{method_name}"
                returns = str(method.get("returns", "void")).strip() or "void"
                raw_params = method.get("params", [])

                params: list[ToolParameter] = []
                if isinstance(raw_params, list):
                    for param in raw_params:
                        if not isinstance(param, dict):
                            continue
                        pname = str(param.get("name", "")).strip()
                        ptype = str(param.get("type", "Any")).strip() or "Any"
                        if pname:
                            params.append(ToolParameter(name=pname, param_type=ptype))

                tools[tool_id] = ToolDefinition(
                    tool_id=tool_id,
                    description=f"Domain operation {tool_id} returning {returns}.",
                    parameters=tuple(params),
                    returns=returns,
                )

        return tools

    @staticmethod
    def _build_placeholder(tool_id: str) -> ToolDefinition:
        return ToolDefinition(
            tool_id=tool_id,
            description=f"Placeholder tool definition for {tool_id}.",
            parameters=(),
            returns="Any",
        )

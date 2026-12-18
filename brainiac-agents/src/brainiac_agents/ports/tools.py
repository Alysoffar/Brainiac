"""ToolRegistryPort definition."""
from __future__ import annotations

from typing import Protocol

from brainiac_agents.domain.models import ToolDefinition


class ToolRegistryPort(Protocol):
    """Hexagonal port resolving a worker's allowed_tool_ids into scoped ToolDefinitions."""

    def resolve_scoped_tools(
        self,
        allowed_tool_ids: tuple[str, ...],
    ) -> dict[str, ToolDefinition]: ...

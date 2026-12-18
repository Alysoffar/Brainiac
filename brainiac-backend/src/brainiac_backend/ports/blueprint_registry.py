"""Port for loading predefined domain blueprints."""
from __future__ import annotations

from typing import Protocol

from brainiac_backend.domain.models.domain_blueprint import DomainBlueprint


class BlueprintRegistryPort(Protocol):
    def get(self, blueprint_id: str) -> DomainBlueprint: ...
    def find_by_domain(self, domain: str) -> DomainBlueprint | None: ...
    def list_all(self) -> tuple[DomainBlueprint, ...]: ...
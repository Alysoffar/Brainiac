"""JSON-backed registry that loads and validates predefined domain blueprints."""
from __future__ import annotations

from pathlib import Path

from pydantic import ValidationError

from brainiac_backend.domain.models.domain_blueprint import DomainBlueprint

# <repo>/src/brainiac_backend/infrastructure/blueprints/json_registry.py -> <repo>/blueprints
DEFAULT_BLUEPRINTS_DIR = Path(__file__).resolve().parents[4] / "blueprints"


class JsonBlueprintRegistry:
    """Loads predefined DomainBlueprint JSON files from a directory."""

    def __init__(self, blueprints_dir: Path | None = None) -> None:
        directory = blueprints_dir if blueprints_dir is not None else DEFAULT_BLUEPRINTS_DIR
        if not directory.is_dir():
            raise FileNotFoundError(f"Blueprints directory not found: {directory}")

        self._store: dict[str, DomainBlueprint] = {}
        for json_path in sorted(directory.glob("*.json")):
            try:
                blueprint = DomainBlueprint.model_validate_json(
                    json_path.read_text(encoding="utf-8")
                )
            except (ValidationError, OSError) as exc:
                raise ValueError(f"Failed to load blueprint '{json_path.name}': {exc}") from exc
            if blueprint.blueprint_id in self._store:
                raise ValueError(
                    f"Failed to load blueprint '{json_path.name}': "
                    f"duplicate blueprint_id '{blueprint.blueprint_id}'."
                )
            self._store[blueprint.blueprint_id] = blueprint

    def get(self, blueprint_id: str) -> DomainBlueprint:
        if blueprint_id not in self._store:
            raise KeyError(f"DomainBlueprint '{blueprint_id}' not found.")
        return self._store[blueprint_id]

    def find_by_domain(self, domain: str) -> DomainBlueprint | None:
        normalized = domain.strip().lower()
        for bp in self._store.values():
            aliases = {a.lower() for a in bp.domain_aliases}
            if bp.industry.lower() == normalized or normalized in aliases:
                return bp
        return None

    def list_all(self) -> tuple[DomainBlueprint, ...]:
        return tuple(self._store.values())


# Backwards-compatible alias.
JsonFileBlueprintRegistry = JsonBlueprintRegistry

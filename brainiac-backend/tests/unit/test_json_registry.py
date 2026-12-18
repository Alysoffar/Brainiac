from pathlib import Path

import pytest

from brainiac_backend.infrastructure.blueprints.json_registry import JsonBlueprintRegistry


def test_default_registry_loads_and_validates_predefined_blueprints() -> None:
    registry = JsonBlueprintRegistry()

    assert [blueprint.blueprint_id for blueprint in registry.list_all()] == [
        "healthcare_v1",
        "higher_education_v1",
    ]
    assert len(registry.get("higher_education_v1").standard_roles) == 4


def test_registry_rejects_invalid_blueprint_json(tmp_path: Path) -> None:
    (tmp_path / "invalid.json").write_text("{}", encoding="utf-8")

    with pytest.raises(ValueError, match="Failed to load blueprint"):
        JsonBlueprintRegistry(tmp_path)

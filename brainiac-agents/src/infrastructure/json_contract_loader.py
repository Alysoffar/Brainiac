"""JSON file adapter implementing ContractLoaderPort."""
from __future__ import annotations

from pathlib import Path

from pydantic import ValidationError

from brainiac_agents.domain.contract import RuntimeContract
from brainiac_agents.domain.exceptions import ContractLoadError


class JsonContractLoader:
    """Loads and validates a Zone 4 bootstrapped_runtime.json file into a RuntimeContract."""

    def load(self, path: Path) -> RuntimeContract:
        if not path.is_file():
            raise ContractLoadError(f"Runtime contract file not found: {path}")
        try:
            raw_text = path.read_text(encoding="utf-8")
            return RuntimeContract.model_validate_json(raw_text)
        except (OSError, ValueError, ValidationError) as exc:
            raise ContractLoadError(
                f"Failed to load RuntimeContract from '{path}': {exc}"
            ) from exc

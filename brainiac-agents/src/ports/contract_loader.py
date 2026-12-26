"""ContractLoaderPort definition."""
from __future__ import annotations

from pathlib import Path
from typing import Protocol

from ..domain.contract import RuntimeContract


class ContractLoaderPort(Protocol):
    """Hexagonal port for loading a RuntimeContract from persistent storage."""

    def load(self, path: Path) -> RuntimeContract: ...

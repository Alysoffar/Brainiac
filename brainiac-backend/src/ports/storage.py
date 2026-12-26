from __future__ import annotations

from pathlib import Path
from typing import Protocol

from ..application.bootstrapper import BootstrappedRuntime
from .security import SignedManifest


class ArtifactStorePort(Protocol):
    def save_manifest(self, signed: SignedManifest) -> Path: ...
    def load_manifest(self, organization_name: str, contract_hash: str) -> SignedManifest | None: ...
    def save_runtime(self, runtime: BootstrappedRuntime) -> Path: ...
    def delete_compilation(self, organization_name: str, cache_key: str) -> tuple[bool, bool]: ...

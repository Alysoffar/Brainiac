from __future__ import annotations

from pathlib import Path
from typing import Protocol

from brainiac_backend.application.bootstrapper import BootstrappedRuntime
from brainiac_backend.ports.security import SignedManifest


class ArtifactStorePort(Protocol):
    def save_manifest(self, signed: SignedManifest) -> Path: ...
    def load_manifest(self, organization_name: str, contract_hash: str) -> SignedManifest | None: ...
    def save_runtime(self, runtime: BootstrappedRuntime) -> Path: ...

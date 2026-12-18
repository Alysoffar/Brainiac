from __future__ import annotations

import json
import re
from pathlib import Path

from pydantic import ValidationError

from brainiac_backend.application.bootstrapper import BootstrappedRuntime
from brainiac_backend.domain.models.manifest import AgentTopologyManifest
from brainiac_backend.ports.security import SignedManifest


class JsonFileArtifactStore:
    def __init__(self, base_dir: Path) -> None:
        self._base_dir = base_dir
        self._base_dir.mkdir(parents=True, exist_ok=True)

    def save_manifest(self, signed: SignedManifest) -> Path:
        org_dir = self._org_dir(signed.manifest.metadata.organization_name)
        effective_hash = (
            signed.manifest.metadata.cache_key or signed.manifest.metadata.phase1_contract_hash
        )
        short_hash = effective_hash[:12]
        out_path = org_dir / f"manifest_{short_hash}.json"

        payload = {
            "contract_hash": effective_hash,
            "signature": signed.signature,
            "signed_by": signed.signed_by,
            "manifest": signed.manifest.model_dump(mode="json"),
        }
        out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return out_path

    def load_manifest(self, organization_name: str, contract_hash: str) -> SignedManifest | None:
        slug = self._slugify(organization_name)
        candidate = self._base_dir / slug / f"manifest_{contract_hash[:12]}.json"
        if not candidate.is_file():
            return None

        try:
            raw = json.loads(candidate.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                return None
            manifest_data = raw.get("manifest")
            signature = raw.get("signature")
            signed_by = raw.get("signed_by")
            if not isinstance(signature, str) or not isinstance(signed_by, str):
                return None

            manifest = AgentTopologyManifest.model_validate(manifest_data)
            stored_hash = (
                raw.get("contract_hash")
                or manifest.metadata.cache_key
                or manifest.metadata.phase1_contract_hash
            )
            if stored_hash != contract_hash:
                return None
            return SignedManifest(manifest=manifest, signature=signature, signed_by=signed_by)
        except (OSError, ValueError, ValidationError):
            return None

    def save_runtime(self, runtime: BootstrappedRuntime) -> Path:
        org_dir = self._org_dir(runtime.organization_name)
        out_path = org_dir / "bootstrapped_runtime.json"
        out_path.write_text(runtime.model_dump_json(indent=2), encoding="utf-8")
        return out_path

    def _org_dir(self, organization_name: str) -> Path:
        target = self._base_dir / self._slugify(organization_name)
        target.mkdir(parents=True, exist_ok=True)
        return target

    @staticmethod
    def _slugify(organization_name: str) -> str:
        return re.sub(r"[^a-z0-9]+", "_", organization_name.lower()).strip("_")

from __future__ import annotations

import json
import re
from pathlib import Path

from pydantic import ValidationError

from ...application.bootstrapper import BootstrappedRuntime
from ...domain.models.manifest import AgentTopologyManifest
from ...ports.security import SignedManifest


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

    def delete_compilation(self, organization_name: str, cache_key: str) -> tuple[bool, bool]:
        if not re.fullmatch(r"[a-f0-9]{64}", cache_key):
            raise ValueError("cache_key must be a 64-character lowercase SHA-256 hash.")

        slug = self._slugify(organization_name)
        if not slug:
            raise ValueError("organization_name must contain letters or numbers.")

        org_dir = self._base_dir / slug
        manifest_path = org_dir / f"manifest_{cache_key[:12]}.json"
        if not manifest_path.is_file():
            return False, False

        signed = self.load_manifest(organization_name, cache_key)
        if signed is None:
            return False, False

        runtime_path = org_dir / "bootstrapped_runtime.json"
        delete_runtime = False
        if runtime_path.is_file():
            try:
                runtime_data = json.loads(runtime_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                runtime_data = None
            delete_runtime = bool(
                isinstance(runtime_data, dict)
                and runtime_data.get("organization_name") == organization_name
                and runtime_data.get("manifest_signature") == signed.signature
            )

        manifest_path.unlink()
        if delete_runtime:
            runtime_path.unlink()
        return True, delete_runtime

    def _org_dir(self, organization_name: str) -> Path:
        target = self._base_dir / self._slugify(organization_name)
        target.mkdir(parents=True, exist_ok=True)
        return target

    @staticmethod
    def _slugify(organization_name: str) -> str:
        return re.sub(r"[^a-z0-9]+", "_", organization_name.lower()).strip("_")

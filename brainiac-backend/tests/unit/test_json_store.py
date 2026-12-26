import json
from pathlib import Path

import pytest

from src.application.bootstrapper import ColdStartBootstrapper
from src.domain.models.manifest import (
    AgentSpec,
    AgentTier,
    AgentTopologyManifest,
    HolonSpec,
    HolonType,
    ManifestMetadata,
    TrapRule,
    WorkerSpecialty,
)
from src.infrastructure.storage.json_store import JsonFileArtifactStore
from src.ports.security import SignedManifest


def _signed_manifest(cache_key: str, signature: str) -> SignedManifest:
    manifest = AgentTopologyManifest(
        metadata=ManifestMetadata(
            organization_name="Cold Chain Cooperative",
            base_blueprint_id="greenfield",
            phase1_contract_hash=cache_key,
            cache_key=cache_key,
        ),
        agents=(
            AgentSpec(
                agent_id="operations_coord",
                role="Operations Coordinator",
                tier=AgentTier.TIER_1_COORDINATOR,
                description="Routes operations.",
                delegates_to=("warehouse_worker",),
            ),
            AgentSpec(
                agent_id="warehouse_worker",
                role="Warehouse Worker",
                tier=AgentTier.TIER_3_WORKER,
                specialty=WorkerSpecialty.MEMORY_SPECIALIST,
                description="Handles warehouse operations.",
            ),
        ),
        holon_registry=(
            HolonSpec(
                holon_id="operations_holon",
                holon_type=HolonType.SEQUENTIAL_DAG,
                description="Operations flow.",
                member_agent_ids=("operations_coord", "warehouse_worker"),
            ),
        ),
        entry_holon_id="operations_holon",
        trap_table=(
            TrapRule(
                source_holon_id="operations_holon",
                exit_signal="DONE",
                target_holon_id="__END__",
            ),
        ),
    )
    return SignedManifest(manifest=manifest, signature=signature, signed_by="test")


def test_delete_compilation_removes_its_manifest_and_current_runtime(tmp_path: Path) -> None:
    store = JsonFileArtifactStore(tmp_path)
    signed = _signed_manifest("a" * 64, "signature-a")
    manifest_path = store.save_manifest(signed)
    runtime_path = store.save_runtime(ColdStartBootstrapper().bootstrap(signed))

    assert store.delete_compilation("Cold Chain Cooperative", "a" * 64) == (True, True)
    assert not manifest_path.exists()
    assert not runtime_path.exists()


def test_delete_compilation_preserves_a_newer_runtime_for_same_organization(
    tmp_path: Path,
) -> None:
    store = JsonFileArtifactStore(tmp_path)
    old_signed = _signed_manifest("a" * 64, "signature-a")
    new_signed = _signed_manifest("b" * 64, "signature-b")
    old_manifest_path = store.save_manifest(old_signed)
    store.save_manifest(new_signed)
    runtime_path = store.save_runtime(ColdStartBootstrapper().bootstrap(new_signed))

    assert store.delete_compilation("Cold Chain Cooperative", "a" * 64) == (True, False)
    assert not old_manifest_path.exists()
    assert runtime_path.is_file()
    stored_runtime = json.loads(runtime_path.read_text(encoding="utf-8"))
    assert stored_runtime["manifest_signature"] == "signature-b"


def test_delete_compilation_rejects_non_hash_cache_keys(tmp_path: Path) -> None:
    store = JsonFileArtifactStore(tmp_path)

    with pytest.raises(ValueError, match="64-character"):
        store.delete_compilation("Cold Chain Cooperative", "../manifest")


def test_delete_compilation_preserves_manifest_with_same_hash_prefix(
    tmp_path: Path,
) -> None:
    store = JsonFileArtifactStore(tmp_path)
    signed = _signed_manifest("a" * 64, "signature-a")
    manifest_path = store.save_manifest(signed)

    assert store.delete_compilation("Cold Chain Cooperative", "a" * 12 + "b" * 52) == (
        False,
        False,
    )
    assert manifest_path.is_file()

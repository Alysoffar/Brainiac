from __future__ import annotations

import json
import uuid
from pathlib import Path

import pytest
from typer.testing import CliRunner

from brainiac_agents.application.agents import CoordinatorAgent, WorkerAgent
from brainiac_agents.application.factory import AgentFactory
from brainiac_agents.cli.main import app
from brainiac_agents.domain.contract import (
    AgentSpecContract,
    AgentTier,
    RuntimeContract,
    WorkerSpecialty,
)
from brainiac_agents.domain.exceptions import (
    AgentNotFoundError,
    CapabilityViolationError,
    ContractLoadError,
    ToolNotFoundError,
)
from brainiac_agents.domain.models import AgentStatus, ToolDefinition, ToolParameter
from brainiac_agents.infrastructure.ir_tool_registry import IRToolRegistry
from brainiac_agents.infrastructure.json_contract_loader import JsonContractLoader
from brainiac_agents.ports.agent import SpawnedAgentPort

REPO_ROOT = Path(__file__).resolve().parents[3]
MERIDIAN_RUNTIME_PATH = (
    REPO_ROOT
    / "brainiac-backend"
    / "artifacts"
    / "meridian_health_network"
    / "bootstrapped_runtime.json"
)
MERIDIAN_IR_PATH = REPO_ROOT / "brainiac-backend" / "hospital_enterprise_unified_ir.json"


def _synthetic_contract_dict() -> dict[str, object]:
    return {
        "organization_name": "Synthetic Clinic",
        "manifest_signature": "UNSIGNED_DEV_MODE",
        "entry_holon_id": "clinical_holon",
        "agents_by_id": {
            "director_coord": {
                "spec": {
                    "agent_id": "director_coord",
                    "role": "Director",
                    "mapped_blueprint_role_id": None,
                    "tier": "tier_1_coordinator",
                    "description": "Top-level coordinator.",
                    "specialty": None,
                    "allowed_tool_ids": [],
                    "delegates_to": ["doctor_worker", "billing_worker"],
                },
                "system_prompt": "You are director_coord.",
            },
            "doctor_worker": {
                "spec": {
                    "agent_id": "doctor_worker",
                    "role": "Doctor",
                    "mapped_blueprint_role_id": "doctor",
                    "tier": "tier_3_worker",
                    "description": "Diagnoses patients.",
                    "specialty": "analytical_reasoner",
                    "allowed_tool_ids": ["Doctor.diagnose", "Doctor.prescribe"],
                    "delegates_to": [],
                },
                "system_prompt": "You are doctor_worker.",
            },
            "billing_worker": {
                "spec": {
                    "agent_id": "billing_worker",
                    "role": "BillingClerk",
                    "mapped_blueprint_role_id": None,
                    "tier": "tier_3_worker",
                    "description": "Settles invoices.",
                    "specialty": "memory_specialist",
                    "allowed_tool_ids": ["Invoice.markPaid"],
                    "delegates_to": [],
                },
                "system_prompt": "You are billing_worker.",
            },
        },
        # Zone 5 fields included to verify RuntimeContract(extra="ignore") decoupling
        "holons_by_id": {"clinical_holon": {"unexpected_zone5_shape": True}},
        "trap_lookup": {"clinical_holon,DONE": "__END__"},
    }


def _synthetic_ir_dict() -> dict[str, object]:
    return {
        "data_model": {
            "entities": [
                {
                    "id": "ent_Doctor",
                    "name": "Doctor",
                    "kind": "class",
                    "methods": [
                        {
                            "name": "diagnose",
                            "visibility": "public",
                            "returns": "MedicalRecord",
                            "params": [
                                {"name": "patient", "type": "Patient"},
                                {"name": "notes", "type": "String"},
                            ],
                        },
                        {
                            "name": "prescribe",
                            "visibility": "public",
                            "returns": "Prescription",
                            "params": [
                                {"name": "patient", "type": "Patient"},
                                {"name": "med", "type": "Medication"},
                            ],
                        },
                    ],
                },
                {
                    "id": "ent_Invoice",
                    "name": "Invoice",
                    "kind": "class",
                    "methods": [
                        {
                            "name": "markPaid",
                            "visibility": "public",
                            "returns": "void",
                            "params": [],
                        }
                    ],
                },
            ]
        }
    }


def test_spawn_all_8_meridian_agents_from_zone4_artifact_in_strict_mode() -> None:
    if not MERIDIAN_RUNTIME_PATH.is_file() or not MERIDIAN_IR_PATH.is_file():
        pytest.skip("Zone 4 Meridian runtime/IR artifacts not present on disk.")

    contract = JsonContractLoader().load(MERIDIAN_RUNTIME_PATH)
    registry = IRToolRegistry.from_ir_file(MERIDIAN_IR_PATH, strict=True)
    pool = AgentFactory(registry).spawn(contract)

    assert pool.organization_name == "Meridian Health Network"
    assert pool.metrics.agent_count == 8
    assert pool.metrics.coordinator_count == 2
    assert pool.metrics.worker_count == 6
    assert pool.metrics.total_tools_bound == 15

    director = pool.get("hospital_director_coord")
    assert isinstance(director, CoordinatorAgent)
    assert director.can_delegate_to("clinical_ops_coord") is True
    assert director.can_delegate_to("doctor_worker") is False

    doctor = pool.get("doctor_worker")
    assert isinstance(doctor, WorkerAgent)
    assert set(doctor.bound_tools.keys()) == {
        "Doctor.diagnose",
        "Doctor.prescribe",
        "MedicalRecord.appendNote",
    }
    diagnose_def = doctor.bound_tools["Doctor.diagnose"]
    assert diagnose_def.returns == "MedicalRecord"
    assert [(p.name, p.param_type) for p in diagnose_def.parameters] == [
        ("patient", "Patient"),
        ("notes", "String"),
    ]

    for agent in pool.all_agents():
        assert isinstance(agent, SpawnedAgentPort)
        assert agent.status == AgentStatus.READY
        uuid.UUID(agent.instance_id)


def test_worker_agent_exact_tool_scoping_and_immutability(tmp_path: Path) -> None:
    runtime_file = tmp_path / "bootstrapped_runtime.json"
    ir_file = tmp_path / "unified_ir.json"
    runtime_file.write_text(json.dumps(_synthetic_contract_dict()), encoding="utf-8")
    ir_file.write_text(json.dumps(_synthetic_ir_dict()), encoding="utf-8")

    contract = JsonContractLoader().load(runtime_file)
    registry = IRToolRegistry.from_ir_file(ir_file, strict=True)
    pool = AgentFactory(registry).spawn(contract, load_ms=0.5)

    doctor = pool.workers["doctor_worker"]
    billing = pool.workers["billing_worker"]

    assert tuple(doctor.bound_tools.keys()) == doctor.spec.allowed_tool_ids
    assert doctor.has_tool("Doctor.diagnose") is True
    assert doctor.has_tool("Invoice.markPaid") is False
    assert doctor.bound_tools["Doctor.prescribe"].parameters == (
        ToolParameter(name="patient", param_type="Patient"),
        ToolParameter(name="med", param_type="Medication"),
    )

    assert tuple(billing.bound_tools.keys()) == ("Invoice.markPaid",)
    assert billing.has_tool("Doctor.diagnose") is False

    # Frozen runtime guarantees: neither attributes nor bound_tools mapping can be mutated
    with pytest.raises(AttributeError):
        doctor.status = AgentStatus.INITIALIZED  # type: ignore[misc]

    with pytest.raises(TypeError):
        doctor.bound_tools["Hack.inject"] = ToolDefinition(  # type: ignore[index]
            tool_id="Hack.inject",
            description="hack",
        )

    with pytest.raises(AgentNotFoundError):
        pool.get("nonexistent_agent")


def test_capability_violations_on_coordinator_with_tools_or_worker_tool_mismatch() -> None:
    coord_spec = AgentSpecContract(
        agent_id="root_coord",
        role="Director",
        tier=AgentTier.TIER_1_COORDINATOR,
        description="Coordinator.",
        delegates_to=("doc_worker",),
    )
    worker_spec = AgentSpecContract(
        agent_id="doc_worker",
        role="Doctor",
        tier=AgentTier.TIER_3_WORKER,
        specialty=WorkerSpecialty.ANALYTICAL_REASONER,
        description="Worker.",
        allowed_tool_ids=("Doctor.diagnose",),
    )
    diagnose_tool = ToolDefinition(
        tool_id="Doctor.diagnose",
        description="Diagnose patient.",
        returns="MedicalRecord",
    )
    unauthorized_tool = ToolDefinition(
        tool_id="Invoice.markPaid",
        description="Mark invoice paid.",
        returns="void",
    )

    # 1. Constructing CoordinatorAgent with tools raises CapabilityViolationError
    with pytest.raises(CapabilityViolationError, match="zero tools"):
        CoordinatorAgent(
            spec=coord_spec,
            system_prompt="You are root_coord.",
            tools={"Doctor.diagnose": diagnose_tool},
        )

    # 2. Constructing CoordinatorAgent with a Tier-3 worker spec raises CapabilityViolationError
    with pytest.raises(CapabilityViolationError, match="Tier 1/2 spec"):
        CoordinatorAgent(spec=worker_spec, system_prompt="Wrong tier.")

    # 3. Constructing WorkerAgent with a Coordinator spec raises CapabilityViolationError
    with pytest.raises(CapabilityViolationError, match="tier_3_worker spec"):
        WorkerAgent(spec=coord_spec, system_prompt="Wrong tier.", bound_tools={})

    # 4. Constructing WorkerAgent with unauthorized or missing tools raises CapabilityViolationError
    with pytest.raises(CapabilityViolationError, match="bound_tools mismatch"):
        WorkerAgent(
            spec=worker_spec,
            system_prompt="You are doc_worker.",
            bound_tools={"Invoice.markPaid": unauthorized_tool},
        )

    with pytest.raises(CapabilityViolationError, match="bound_tools mismatch"):
        WorkerAgent(
            spec=worker_spec,
            system_prompt="You are doc_worker.",
            bound_tools={},
        )


def test_strict_mode_raises_tool_not_found_and_non_strict_synthesizes_placeholder(
    tmp_path: Path,
) -> None:
    ir_file = tmp_path / "partial_ir.json"
    ir_file.write_text(
        json.dumps(
            {
                "data_model": {
                    "entities": [
                        {
                            "id": "ent_Doctor",
                            "name": "Doctor",
                            "kind": "class",
                            "methods": [
                                {
                                    "name": "diagnose",
                                    "visibility": "public",
                                    "returns": "MedicalRecord",
                                    "params": [],
                                }
                            ],
                        }
                    ]
                }
            }
        ),
        encoding="utf-8",
    )

    contract = RuntimeContract.model_validate(_synthetic_contract_dict())

    strict_registry = IRToolRegistry.from_ir_file(ir_file, strict=True)
    with pytest.raises(ToolNotFoundError, match="Doctor.prescribe"):
        AgentFactory(strict_registry).spawn(contract)

    non_strict_registry = IRToolRegistry.from_ir_file(ir_file, strict=False)
    pool = AgentFactory(non_strict_registry).spawn(contract)
    assert pool.workers["doctor_worker"].bound_tools["Doctor.prescribe"].returns == "Any"


def test_contract_loader_raises_contract_load_error_on_missing_or_invalid_file(
    tmp_path: Path,
) -> None:
    loader = JsonContractLoader()

    with pytest.raises(ContractLoadError, match="not found"):
        loader.load(tmp_path / "missing.json")

    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not-json", encoding="utf-8")
    with pytest.raises(ContractLoadError, match="Failed to load"):
        loader.load(bad_json)


def test_cli_spawn_export_writes_complete_spawned_snapshot(tmp_path: Path) -> None:
    runtime_payload = _synthetic_contract_dict()
    runtime_payload["holons_by_id"] = {
        "clinical_holon": {
            "spec": {
                "holon_id": "clinical_holon",
                "holon_type": "sequential_dag",
                "description": "Clinical consultation workflow.",
                "member_agent_ids": ["doctor_worker"],
                "max_artifact_tokens": 1024,
            },
            "members": [],
        }
    }
    runtime_file = tmp_path / "bootstrapped_runtime.json"
    ir_file = tmp_path / "unified_ir.json"
    snapshot_file = tmp_path / "out" / "spawned_snapshot.json"
    runtime_file.write_text(json.dumps(runtime_payload), encoding="utf-8")
    ir_file.write_text(json.dumps(_synthetic_ir_dict()), encoding="utf-8")

    result = CliRunner().invoke(
        app,
        [
            "spawn",
            str(runtime_file),
            "--ir",
            str(ir_file),
            "--strict",
            "--export",
            str(snapshot_file),
        ],
    )
    assert result.exit_code == 0, result.output
    assert snapshot_file.is_file()

    snapshot = json.loads(snapshot_file.read_text(encoding="utf-8"))
    assert snapshot["organization_name"] == "Synthetic Clinic"
    assert snapshot["metrics"]["agent_count"] == 3
    assert snapshot["entry_holon_id"] == "clinical_holon"
    assert "members" not in snapshot["holons_by_id"]["clinical_holon"]
    assert snapshot["holons_by_id"]["clinical_holon"]["holon_type"] == "sequential_dag"
    assert snapshot["trap_lookup"] == {"clinical_holon,DONE": "__END__"}

    agents_by_id = {a["agent_id"]: a for a in snapshot["agents"]}
    uuid.UUID(agents_by_id["doctor_worker"]["instance_id"])
    assert agents_by_id["director_coord"]["delegates_to"] == ["doctor_worker", "billing_worker"]
    assert agents_by_id["director_coord"]["bound_tools"] == []
    assert len(agents_by_id["doctor_worker"]["bound_tools"]) == 2
    assert agents_by_id["doctor_worker"]["bound_tools"][0]["returns"] == "MedicalRecord"


from __future__ import annotations

from pathlib import Path
from typing import TypeVar

import pytest
from pydantic import BaseModel

from brainiac_backend.application.bootstrapper import ColdStartBootstrapper
from brainiac_backend.application.design_orchestrator import DesignOrchestrator, TopologyDraft
from brainiac_backend.domain.models.manifest import (
    AgentSpec,
    AgentTier,
    HolonSpec,
    HolonType,
    TrapRule,
    WorkerSpecialty,
)
from brainiac_backend.domain.models.unified_ir import UnifiedIR
from brainiac_backend.domain.services.comparator import BlueprintComparator
from brainiac_backend.infrastructure.blueprints.json_registry import JsonFileBlueprintRegistry
from brainiac_backend.infrastructure.seams.passthrough import (
    PassThroughSigner,
    PassThroughValidator,
)

T = TypeVar("T", bound=BaseModel)


class FakeStructuredLLM:
    """Deterministic stub implementing StructuredLLMPort for offline testing."""

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[T],
        temperature: float = 0.0,
    ) -> T:
        draft = TopologyDraft(
            agents=(
                AgentSpec(
                    agent_id="clinical_coord",
                    role="Clinical Coordinator",
                    tier=AgentTier.TIER_1_COORDINATOR,
                    description="Routes consultations and billing workflows.",
                    delegates_to=("doctor_worker", "billing_worker"),
                ),
                AgentSpec(
                    agent_id="doctor_worker",
                    role="Doctor",
                    mapped_blueprint_role_id="doctor",
                    tier=AgentTier.TIER_3_WORKER,
                    specialty=WorkerSpecialty.ANALYTICAL_REASONER,
                    description="Diagnoses patients and writes prescriptions.",
                    allowed_tool_ids=("Doctor.diagnose", "Doctor.prescribe"),
                ),
                AgentSpec(
                    agent_id="billing_worker",
                    role="BillingClerk",
                    mapped_blueprint_role_id=None,
                    tier=AgentTier.TIER_3_WORKER,
                    specialty=WorkerSpecialty.MEMORY_SPECIALIST,
                    description="Custom org role: handles invoices and insurance claims.",
                    allowed_tool_ids=(
                        "Invoice.addItem",
                        "InsuranceClaim.submit",
                        "Invoice.markPaid",
                    ),
                ),
            ),
            holon_registry=(
                HolonSpec(
                    holon_id="clinical_dag",
                    holon_type=HolonType.SEQUENTIAL_DAG,
                    description="Standard clinical consultation pipeline.",
                    member_agent_ids=("clinical_coord", "doctor_worker"),
                ),
                HolonSpec(
                    holon_id="billing_dag",
                    holon_type=HolonType.SEQUENTIAL_DAG,
                    description="Custom billing and insurance settlement pipeline.",
                    member_agent_ids=("billing_worker",),
                ),
            ),
            trap_table=(
                TrapRule(
                    source_holon_id="clinical_dag",
                    exit_signal="CONSULTATION_COMPLETE",
                    target_holon_id="billing_dag",
                ),
                TrapRule(
                    source_holon_id="billing_dag",
                    exit_signal="BILLING_COMPLETE",
                    target_holon_id="__END__",
                ),
            ),
            entry_holon_id="clinical_dag",
        )
        return response_schema.model_validate(draft.model_dump())


def test_full_zone4_pipeline(tmp_path: Path) -> None:
    blueprints_dir = Path("blueprints")
    ir_path = Path("hospital_enterprise_unified_ir.json")
    if not ir_path.exists():
        pytest.skip("Place hospital_enterprise_unified_ir.json in repo root to run this test.")

    ir = UnifiedIR.model_validate_json(ir_path.read_text(encoding="utf-8"))
    registry = JsonFileBlueprintRegistry(blueprints_dir)

    orchestrator = DesignOrchestrator(
        blueprint_registry=registry,
        comparator=BlueprintComparator(),
        llm=FakeStructuredLLM(),
        validator=PassThroughValidator(),
        signer=PassThroughSigner(),
    )
    signed = orchestrator.execute(ir)

    assert signed.manifest.metadata.base_blueprint_id == "healthcare_v1"
    assert signed.manifest.metadata.organization_name == "Meridian Health Network"

    runtime = ColdStartBootstrapper().bootstrap(signed)
    assert runtime.entry_holon_id == "clinical_dag"
    assert runtime.trap_lookup[("clinical_dag", "CONSULTATION_COMPLETE")] == "billing_dag"
    assert runtime.trap_lookup[("billing_dag", "BILLING_COMPLETE")] == "__END__"
    assert "DELEGATION-ONLY" in runtime.agents_by_id["clinical_coord"].system_prompt
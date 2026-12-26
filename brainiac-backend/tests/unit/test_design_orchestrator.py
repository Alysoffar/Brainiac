from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypeVar

import pytest
from pydantic import BaseModel

from src.application.bootstrapper import ColdStartBootstrapper
from src.application.design_orchestrator import (
    DesignOrchestrator,
    TopologyCompilationError,
    TopologyDeltaDraft,
    TopologyDraft,
)
from src.application.pipeline import CompilationPipeline
from src.domain.models.manifest import (
    AgentSpec,
    AgentTier,
    HolonSpec,
    HolonType,
    TrapRule,
    WorkerSpecialty,
)
from src.domain.models.unified_ir import (
    IRAudit,
    IRBusinessOps,
    IRCompany,
    IRDataModel,
    IREntity,
    IRMethod,
    IRRole,
    IRWorkflow,
    IRWorkflowStep,
    UnifiedIR,
)
from src.domain.services.comparator import BlueprintComparator
from src.infrastructure.blueprints import JsonBlueprintRegistry
from src.infrastructure.llm.groq_adapter import GroqStructuredLLMAdapter
from src.infrastructure.seams.passthrough import (
    PassThroughSigner,
    PassThroughValidator,
)
from src.infrastructure.storage.json_store import JsonFileArtifactStore

T = TypeVar("T", bound=BaseModel)

IR = UnifiedIR(
    data_model=IRDataModel(
        entities=(
            IREntity(
                id="ent_Doctor",
                name="Doctor",
                kind="class",
                methods=(IRMethod(name="diagnose", returns="Diagnosis"),),
            ),
            IREntity(id="ent_Status", name="AppointmentStatus", kind="enum"),
        ),
    ),
    business_ops=IRBusinessOps(company=IRCompany(name="Test Clinic", domain="clinic")),
    audit=IRAudit(uml_source="a", json_source="b"),
)


def _draft(*, tools: tuple[str, ...], holon_members: tuple[str, ...]) -> TopologyDraft:
    return TopologyDraft(
        agents=(
            AgentSpec(
                agent_id="clinic_coord",
                role="ClinicCoordinator",
                tier=AgentTier.TIER_1_COORDINATOR,
                description="Routes clinic tasks.",
                delegates_to=("doctor_worker", "spare_worker"),
            ),
            AgentSpec(
                agent_id="doctor_worker",
                role="Doctor",
                tier=AgentTier.TIER_3_WORKER,
                specialty=WorkerSpecialty.ANALYTICAL_REASONER,
                description="Diagnoses patients.",
                allowed_tool_ids=tools,
            ),
            AgentSpec(
                agent_id="spare_worker",
                role="Spare",
                tier=AgentTier.TIER_3_WORKER,
                specialty=WorkerSpecialty.MEMORY_SPECIALIST,
                description="Extra worker.",
            ),
        ),
        holon_registry=(
            HolonSpec(
                holon_id="clinic_dag",
                holon_type=HolonType.SEQUENTIAL_DAG,
                description="Clinic pipeline.",
                member_agent_ids=holon_members,
            ),
        ),
        trap_table=(
            TrapRule(
                source_holon_id="clinic_dag",
                exit_signal="CLINIC_COMPLETE",
                target_holon_id="__END__",
            ),
        ),
        entry_holon_id="clinic_dag",
    )


GOOD = _draft(tools=("Doctor.diagnose",), holon_members=("doctor_worker", "spare_worker"))
BAD_TOOL_AND_ORPHAN = _draft(tools=("diagnose",), holon_members=("doctor_worker",))
BAD_GRAPH = TopologyDraft(
    agents=GOOD.agents,
    holon_registry=GOOD.holon_registry,
    entry_holon_id="missing_holon",
)


class ScriptedLLM:
    """Returns pre-scripted drafts in order and records every prompt it receives."""

    def __init__(self, drafts: list[TopologyDraft | TopologyDeltaDraft]) -> None:
        self._drafts = drafts
        self.prompts: list[str] = []

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[T],
        temperature: float = 0.0,
    ) -> T:
        self.prompts.append(user_prompt)
        draft = self._drafts[min(len(self.prompts), len(self._drafts)) - 1]
        return response_schema.model_validate(draft.model_dump())


@dataclass
class _FakeMessage:
    content: str | None


@dataclass
class _FakeChoice:
    message: _FakeMessage


@dataclass
class _FakeCompletion:
    choices: list[_FakeChoice]


class _FakeCompletionsEndpoint:
    def __init__(self, scripted_by_call: list[str]) -> None:
        self._responses = scripted_by_call
        self.models_called: list[str] = []
        self.prompts_called: list[str] = []
        self.requests: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> _FakeCompletion:
        idx = min(len(self.models_called), len(self._responses) - 1)
        self.models_called.append(str(kwargs["model"]))
        self.requests.append(kwargs)
        messages = kwargs["messages"]
        self.prompts_called.append(str(messages[-1]["content"]))
        return _FakeCompletion(choices=[_FakeChoice(message=_FakeMessage(self._responses[idx]))])


class _FakeChatNamespace:
    def __init__(self, completions: _FakeCompletionsEndpoint) -> None:
        self._completions = completions

    @property
    def completions(self) -> _FakeCompletionsEndpoint:
        return self._completions


class FakeGroqClient:
    """In-memory GroqClientLike double recording exact model cascade order."""

    def __init__(self, scripted_json_responses: list[str]) -> None:
        self.endpoint = _FakeCompletionsEndpoint(scripted_json_responses)
        self._chat = _FakeChatNamespace(self.endpoint)

    @property
    def chat(self) -> _FakeChatNamespace:
        return self._chat


def _orchestrator(
    llm: ScriptedLLM | GroqStructuredLLMAdapter,
    *,
    max_attempts: int = 3,
    store: JsonFileArtifactStore | None = None,
    prompt_version: str = "test-v1",
) -> DesignOrchestrator:
    return DesignOrchestrator(
        blueprint_registry=JsonBlueprintRegistry(),
        comparator=BlueprintComparator(),
        llm=llm,
        validator=PassThroughValidator(),
        signer=PassThroughSigner(),
        artifact_store=store,
        max_attempts=max_attempts,
        prompt_version=prompt_version,
    )


def test_prompt_lists_available_tools_and_omits_non_method_enums() -> None:
    llm = ScriptedLLM([GOOD])
    _orchestrator(llm).execute(IR)

    assert '"available_tools":["Doctor.diagnose"]' in llm.prompts[0]
    assert "AppointmentStatus" not in llm.prompts[0]


def test_prompt_uses_canonical_tool_names_for_workflows_without_uml() -> None:
    workflow_ir = UnifiedIR(
        data_model=IRDataModel(),
        business_ops=IRBusinessOps(
            company=IRCompany(name="Org", domain="logistics"),
            workflows=(
                IRWorkflow(
                    id="wf_receiving",
                    name="Receiving",
                    trigger="Delivery arrives",
                    steps=(
                        IRWorkflowStep(
                            action="inspect",
                            target_entity_id="ent_InboundShipment",
                            method_name="recordArrivalInspection",
                        ),
                    ),
                ),
            ),
        ),
        audit=IRAudit(uml_source="", json_source="operations.json"),
    )

    prompt = DesignOrchestrator._build_user_prompt(
        ir=workflow_ir,
        blueprint=None,
        diff=None,
        available_tools=("InboundShipment.recordArrivalInspection",),
    )

    assert '"tools":["InboundShipment.recordArrivalInspection"]' in prompt
    assert "ent_InboundShipment" not in prompt


def test_rule_violation_triggers_retry_with_feedback() -> None:
    llm = ScriptedLLM([BAD_TOOL_AND_ORPHAN, GOOD])
    signed = _orchestrator(llm).execute(IR)

    assert len(llm.prompts) == 2
    assert "REJECTED" not in llm.prompts[0]
    retry_prompt = llm.prompts[1]
    assert "REJECTED" in retry_prompt
    assert "unknown tool ids ['diagnose']" in retry_prompt
    assert "'spare_worker' is not a member of any holon" in retry_prompt
    doctor = next(a for a in signed.manifest.agents if a.agent_id == "doctor_worker")
    assert doctor.allowed_tool_ids == ("Doctor.diagnose",)


def test_manifest_validation_error_triggers_retry() -> None:
    llm = ScriptedLLM([BAD_GRAPH, GOOD])
    signed = _orchestrator(llm).execute(IR)

    assert len(llm.prompts) == 2
    assert "entry_holon_id 'missing_holon' not in holon_registry" in llm.prompts[1]
    assert signed.manifest.entry_holon_id == "clinic_dag"


def test_exhausted_retries_raise_compilation_error() -> None:
    llm = ScriptedLLM([BAD_TOOL_AND_ORPHAN])

    with pytest.raises(TopologyCompilationError) as info:
        _orchestrator(llm, max_attempts=2).execute(IR)

    assert len(llm.prompts) == 2
    assert info.value.attempts == 2
    assert len(info.value.errors) == 2


def test_cache_hit_skips_llm_and_prompt_change_invalidates_cache(tmp_path: Path) -> None:
    store = JsonFileArtifactStore(tmp_path)
    llm = ScriptedLLM([GOOD])
    orchestrator = _orchestrator(llm, store=store, prompt_version="v1")
    pipeline = CompilationPipeline(
        orchestrator=orchestrator,
        bootstrapper=ColdStartBootstrapper(),
        store=store,
    )

    cold = pipeline.run(IR)
    assert cold.metrics.cache_hit is False
    assert len(llm.prompts) == 1

    warm = pipeline.run(IR)
    assert warm.metrics.cache_hit is True
    assert warm.metrics.model_used == "cache"
    assert warm.metrics.llm_synthesis_ms == 0.0
    assert len(llm.prompts) == 1  # LLM completely bypassed on cache hit

    forced_cold = pipeline.run(IR, use_cache=False)
    assert forced_cold.metrics.cache_hit is False
    assert len(llm.prompts) == 2

    # Prompt version bump invalidates stale cache automatically
    bumped_orchestrator = _orchestrator(llm, store=store, prompt_version="v2")
    bumped_pipeline = CompilationPipeline(
        orchestrator=bumped_orchestrator,
        bootstrapper=ColdStartBootstrapper(),
        store=store,
    )
    after_bump = bumped_pipeline.run(IR)
    assert after_bump.metrics.cache_hit is False
    assert len(llm.prompts) == 3


def test_cascading_adapter_falls_back_from_20b_to_120b_on_validation_failure() -> None:
    fake_client = FakeGroqClient(
        [
            "{not-valid-json",  # Try 1 on 20B: Pydantic/JSON failure
            BAD_TOOL_AND_ORPHAN.model_dump_json(),  # Try 2 on 20B: domain rule violation
            GOOD.model_dump_json(),  # Try 3 escalates to 120B and succeeds
        ]
    )
    adapter = GroqStructuredLLMAdapter(
        fast_model="openai/gpt-oss-20b",
        fallback_model="openai/gpt-oss-120b",
        fast_max_retries=2,
        fallback_max_retries=2,
        client=fake_client,
    )

    signed, timing = _orchestrator(adapter).execute_with_metrics(IR)

    assert fake_client.endpoint.models_called == [
        "openai/gpt-oss-20b",
        "openai/gpt-oss-20b",
        "openai/gpt-oss-120b",
    ]
    assert timing.model_used == "openai/gpt-oss-120b"
    assert timing.retry_count == 2
    assert signed.manifest.entry_holon_id == "clinic_dag"


def test_greenfield_domain_escalates_directly_to_fallback_model() -> None:
    greenfield_ir = IR.model_copy(
        update={
            "business_ops": IRBusinessOps(company=IRCompany(name="OrbitX", domain="aerospace")),
        }
    )
    fake_client = FakeGroqClient([GOOD.model_dump_json()])
    adapter = GroqStructuredLLMAdapter(
        fast_model="openai/gpt-oss-20b",
        fallback_model="openai/gpt-oss-120b",
        client=fake_client,
    )

    signed, timing = _orchestrator(adapter).execute_with_metrics(greenfield_ir)

    assert fake_client.endpoint.models_called == ["openai/gpt-oss-120b"]
    assert timing.model_used == "openai/gpt-oss-120b"
    assert timing.retry_count == 0
    assert signed.manifest.metadata.base_blueprint_id == "greenfield"
    request = fake_client.endpoint.requests[0]
    assert request["max_completion_tokens"] == 32_768
    assert "Always include `entry_holon_id`" in request["messages"][0]["content"]


def test_delta_only_compilation_merges_blueprint_defaults_with_custom_delta() -> None:
    hospital_ir = UnifiedIR(
        data_model=IRDataModel(
            entities=(
                IREntity(
                    id="ent_Patient",
                    name="Patient",
                    kind="class",
                    methods=(IRMethod(name="bookAppointment", returns="void"),),
                ),
                IREntity(
                    id="ent_Nurse",
                    name="Nurse",
                    kind="class",
                    methods=(IRMethod(name="recordVitals", returns="void"),),
                ),
                IREntity(
                    id="ent_Doctor",
                    name="Doctor",
                    kind="class",
                    methods=(
                        IRMethod(name="diagnose", returns="void"),
                        IRMethod(name="prescribe", returns="void"),
                    ),
                ),
                IREntity(
                    id="ent_Invoice",
                    name="Invoice",
                    kind="class",
                    methods=(IRMethod(name="markPaid", returns="void"),),
                ),
                IREntity(
                    id="ent_Ward",
                    name="Ward",
                    kind="class",
                    methods=(IRMethod(name="hasAvailableBed", returns="bool"),),
                ),
                IREntity(
                    id="ent_Notifiable",
                    name="Notifiable",
                    kind="interface",
                    methods=(IRMethod(name="sendNotification", returns="void"),),
                ),
            )
        ),
        business_ops=IRBusinessOps(
            company=IRCompany(name="Delta Hospital", domain="hospital"),
            roles=(
                IRRole(id="r_pat", name="Patient", description="Patient role"),
                IRRole(id="r_nur", name="Nurse", description="Nurse role"),
                IRRole(id="r_doc", name="Doctor", description="Doctor role"),
                IRRole(id="r_bil", name="BillingClerk", description="Custom billing role"),
            ),
            workflows=(
                IRWorkflow(
                    id="wf_clin",
                    name="ClinicalConsultation",
                    trigger="Check-in",
                    allowed_role_ids=("r_doc", "r_nur"),
                ),
                IRWorkflow(
                    id="wf_bill",
                    name="SettleBilling",
                    trigger="Post-visit",
                    allowed_role_ids=("r_bil",),
                    steps=(
                        IRWorkflowStep(
                            action="pay",
                            target_entity_id="ent_Invoice",
                            method_name="markPaid",
                        ),
                    ),
                ),
            ),
        ),
        audit=IRAudit(uml_source="h.puml", json_source="h.json"),
    )

    delta_only = TopologyDeltaDraft(
        agents=(
            AgentSpec(
                agent_id="billing_clerk_worker",
                role="BillingClerk",
                mapped_blueprint_role_id=None,
                tier=AgentTier.TIER_3_WORKER,
                specialty=WorkerSpecialty.MEMORY_SPECIALIST,
                description="Settles patient invoices.",
                allowed_tool_ids=("Invoice.markPaid",),
            ),
        ),
        holon_registry=(
            HolonSpec(
                holon_id="settle_billing_holon",
                holon_type=HolonType.SEQUENTIAL_DAG,
                description="Custom billing workflow.",
                member_agent_ids=("billing_clerk_worker",),
            ),
        ),
        trap_table=(
            TrapRule(
                source_holon_id="clinical_consultation_holon",
                exit_signal="CONSULTATION_COMPLETE",
                target_holon_id="settle_billing_holon",
            ),
            TrapRule(
                source_holon_id="settle_billing_holon",
                exit_signal="BILLING_COMPLETE",
                target_holon_id="__END__",
            ),
        ),
        entry_holon_id="clinical_consultation_holon",
    )

    llm = ScriptedLLM([delta_only])
    signed = _orchestrator(llm).execute(hospital_ir)

    # Prompt requested delta only, exposed concrete unclaimed_tools, and excluded interface stubs
    prompt = llm.prompts[0]
    assert "Synthesize ONLY the delta" in prompt
    assert '"default_holons":[{"holon_id":"clinical_consultation_holon"' in prompt
    assert '"BillingClerk"' in prompt
    assert '"unclaimed_tools":["Invoice.markPaid","Ward.hasAvailableBed"]' in prompt

    agents_by_id = {a.agent_id: a for a in signed.manifest.agents}
    holon_ids = {h.holon_id for h in signed.manifest.holon_registry}
    assert set(agents_by_id) == {
        "hospital_director_coord",
        "clinical_ops_coord",
        "patient_worker",
        "nurse_worker",
        "doctor_worker",
        "billing_clerk_worker",
    }
    assert holon_ids == {"clinical_consultation_holon", "settle_billing_holon"}

    # Default Tier-1 -> Tier-2 hierarchy preserved, and custom delta worker wired into Tier-2!
    assert agents_by_id["hospital_director_coord"].delegates_to == ("clinical_ops_coord",)
    assert agents_by_id["clinical_ops_coord"].delegates_to == (
        "patient_worker",
        "nurse_worker",
        "doctor_worker",
        "billing_clerk_worker",
    )

    # Blueprint default tool 'Patient.getHistory' (absent from this IR) was safely filtered out
    assert agents_by_id["patient_worker"].allowed_tool_ids == ("Patient.bookAppointment",)

from brainiac_backend.domain.models.manifest import (
    AgentSpec,
    AgentTier,
    HolonSpec,
    HolonType,
    WorkerSpecialty,
)
from brainiac_backend.domain.models.unified_ir import (
    IRAudit,
    IRBusinessOps,
    IRCompany,
    IRDataModel,
    IREntity,
    IRMethod,
    UnifiedIR,
)
from brainiac_backend.domain.services.topology_rules import (
    extract_available_tools,
    find_topology_violations,
)

TOOLS = ("Doctor.diagnose", "Invoice.markPaid")


def _worker(agent_id: str, tools: tuple[str, ...] = ()) -> AgentSpec:
    return AgentSpec(
        agent_id=agent_id,
        role=agent_id,
        tier=AgentTier.TIER_3_WORKER,
        specialty=WorkerSpecialty.ANALYTICAL_REASONER,
        description="worker",
        allowed_tool_ids=tools,
    )


def _coordinator(agent_id: str, delegates_to: tuple[str, ...] = ()) -> AgentSpec:
    return AgentSpec(
        agent_id=agent_id,
        role=agent_id,
        tier=AgentTier.TIER_1_COORDINATOR,
        description="coordinator",
        delegates_to=delegates_to,
    )


def _holon(*members: str) -> HolonSpec:
    return HolonSpec(
        holon_id="main_holon",
        holon_type=HolonType.SEQUENTIAL_DAG,
        description="main",
        member_agent_ids=members,
    )


def test_extract_available_tools_qualifies_and_skips_private_methods() -> None:
    ir = UnifiedIR(
        data_model=IRDataModel(
            entities=(
                IREntity(
                    id="ent_Doctor",
                    name="Doctor",
                    kind="class",
                    methods=(
                        IRMethod(name="prescribe", returns="void"),
                        IRMethod(name="diagnose", returns="void"),
                        IRMethod(name="_audit", returns="void", visibility="private"),
                    ),
                ),
                IREntity(id="ent_Status", name="Status", kind="enum"),
            ),
        ),
        business_ops=IRBusinessOps(company=IRCompany(name="Org", domain="hospital")),
        audit=IRAudit(uml_source="a", json_source="b"),
    )

    assert extract_available_tools(ir) == ("Doctor.diagnose", "Doctor.prescribe")


def test_valid_topology_has_no_violations() -> None:
    violations = find_topology_violations(
        agents=(_coordinator("root", delegates_to=("doc",)), _worker("doc", ("Doctor.diagnose",))),
        holons=(_holon("doc"),),
        available_tools=TOOLS,
    )
    assert violations == ()


def test_worker_outside_every_holon_is_rejected() -> None:
    violations = find_topology_violations(
        agents=(_worker("doc"), _worker("orphan")),
        holons=(_holon("doc"),),
        available_tools=TOOLS,
    )
    assert len(violations) == 1
    assert "'orphan' is not a member of any holon" in violations[0]


def test_coordinator_outside_holons_needs_delegates() -> None:
    ok = find_topology_violations(
        agents=(_coordinator("root", delegates_to=("doc",)), _worker("doc")),
        holons=(_holon("doc"),),
        available_tools=TOOLS,
    )
    bad = find_topology_violations(
        agents=(_coordinator("root"), _worker("doc")),
        holons=(_holon("doc"),),
        available_tools=TOOLS,
    )
    in_holon = find_topology_violations(
        agents=(_coordinator("root"), _worker("doc")),
        holons=(_holon("root", "doc"),),
        available_tools=TOOLS,
    )

    assert ok == ()
    assert in_holon == ()
    assert len(bad) == 1 and "'root' sits outside every holon" in bad[0]


def test_unknown_tool_ids_are_rejected() -> None:
    violations = find_topology_violations(
        agents=(_worker("doc", ("Doctor.diagnose", "diagnose", "Hack.run")),),
        holons=(_holon("doc"),),
        available_tools=TOOLS,
    )
    assert len(violations) == 1
    assert "['Hack.run', 'diagnose']" in violations[0]

import pytest

from brainiac_backend.domain.models.manifest import (
    TERMINAL_HOLON_ID,
    AgentSpec,
    AgentTier,
    AgentTopologyManifest,
    HolonSpec,
    HolonType,
    ManifestMetadata,
    TrapRule,
    WorkerSpecialty,
)


def _metadata() -> ManifestMetadata:
    return ManifestMetadata(
        organization_name="Sample Org",
        base_blueprint_id="sample_v1",
        phase1_contract_hash="contract-hash",
    )


def _tier1_coord(*delegates_to: str, agent_id: str = "root_coord") -> AgentSpec:
    return AgentSpec(
        agent_id=agent_id,
        role="RootCoordinator",
        tier=AgentTier.TIER_1_COORDINATOR,
        description="Top-level delegating coordinator.",
        delegates_to=delegates_to,
    )


def _worker(agent_id: str = "billing_worker") -> AgentSpec:
    return AgentSpec(
        agent_id=agent_id,
        role="BillingClerk",
        tier=AgentTier.TIER_3_WORKER,
        description="Handles billing.",
        specialty=WorkerSpecialty.ANALYTICAL_REASONER,
    )


def _holon(*members: str, holon_id: str = "billing_dag") -> HolonSpec:
    return HolonSpec(
        holon_id=holon_id,
        holon_type=HolonType.SEQUENTIAL_DAG,
        description="Billing workflow.",
        member_agent_ids=members,
    )


def _end_trap(source_holon_id: str = "billing_dag") -> TrapRule:
    return TrapRule(
        source_holon_id=source_holon_id,
        exit_signal="BILLING_COMPLETE",
        target_holon_id=TERMINAL_HOLON_ID,
    )


def test_manifest_rejects_holons_with_unknown_agents() -> None:
    coord = _tier1_coord("worker_one")
    worker = _worker("worker_one")
    holon = HolonSpec(
        holon_id="main_holon",
        holon_type=HolonType.FLAT_SWARM,
        description="Main processing holon.",
        member_agent_ids=("worker_one", "missing_worker"),
    )

    with pytest.raises(ValueError, match="references unknown agents"):
        AgentTopologyManifest(
            metadata=_metadata(),
            agents=(coord, worker),
            holon_registry=(holon,),
            trap_table=(_end_trap("main_holon"),),
            entry_holon_id="main_holon",
        )


def test_coordinator_rejects_bound_tools() -> None:
    with pytest.raises(ValueError, match="cannot bind tools"):
        AgentSpec(
            agent_id="coordinator_one",
            role="Coordinator",
            tier=AgentTier.TIER_1_COORDINATOR,
            description="Delegates work.",
            allowed_tool_ids=("search",),
        )


def test_adversarial_triad_requires_at_least_two_agents() -> None:
    with pytest.raises(ValueError, match="requires at least 2 member_agent_ids"):
        HolonSpec(
            holon_id="dispense_holon",
            holon_type=HolonType.ADVERSARIAL_TRIAD,
            description="Dispenses medication.",
            member_agent_ids=("pharmacist_worker",),
        )


def test_single_agent_holon_must_use_sequential_dag() -> None:
    with pytest.raises(ValueError, match="must use 'sequential_dag'"):
        HolonSpec(
            holon_id="solo_swarm",
            holon_type=HolonType.FLAT_SWARM,
            description="Single-agent swarm.",
            member_agent_ids=("pharmacist_worker",),
        )

    valid = HolonSpec(
        holon_id="solo_dag",
        holon_type=HolonType.SEQUENTIAL_DAG,
        description="Single-agent pipeline.",
        member_agent_ids=("pharmacist_worker",),
    )
    assert valid.holon_type == HolonType.SEQUENTIAL_DAG


def test_trap_rule_allows_terminal_end_target_and_rejects_unknown_holon() -> None:
    coord = _tier1_coord("billing_worker")
    worker = _worker("billing_worker")
    holon = _holon("billing_worker")

    manifest = AgentTopologyManifest(
        metadata=_metadata(),
        agents=(coord, worker),
        holon_registry=(holon,),
        trap_table=(_end_trap(),),
        entry_holon_id="billing_dag",
    )
    assert manifest.trap_table[0].target_holon_id == "__END__"

    with pytest.raises(ValueError, match="TrapRule references unknown holon"):
        AgentTopologyManifest(
            metadata=_metadata(),
            agents=(coord, worker),
            holon_registry=(holon,),
            trap_table=(
                TrapRule(
                    source_holon_id="billing_dag",
                    exit_signal="BILLING_COMPLETE",
                    target_holon_id="nonexistent_holon",
                ),
            ),
            entry_holon_id="billing_dag",
        )


def test_manifest_rejects_zero_tier_1_coordinators() -> None:
    tier2_only = AgentSpec(
        agent_id="ops_coord",
        role="OpsCoordinator",
        tier=AgentTier.TIER_2_COORDINATOR,
        description="Tier-2 coordinator only.",
        delegates_to=("billing_worker",),
    )
    worker = _worker("billing_worker")

    with pytest.raises(ValueError, match="at least one 'tier_1_coordinator'"):
        AgentTopologyManifest(
            metadata=_metadata(),
            agents=(tier2_only, worker),
            holon_registry=(_holon("billing_worker"),),
            trap_table=(_end_trap(),),
            entry_holon_id="billing_dag",
        )


def test_manifest_rejects_empty_dangling_or_self_delegating_coordinators() -> None:
    worker = _worker("billing_worker")
    holon = _holon("billing_worker")

    with pytest.raises(ValueError, match="non-empty delegates_to"):
        AgentTopologyManifest(
            metadata=_metadata(),
            agents=(_tier1_coord(), worker),
            holon_registry=(holon,),
            trap_table=(_end_trap(),),
            entry_holon_id="billing_dag",
        )

    with pytest.raises(ValueError, match="delegates_to unknown agents"):
        AgentTopologyManifest(
            metadata=_metadata(),
            agents=(_tier1_coord("ghost_worker"), worker),
            holon_registry=(holon,),
            trap_table=(_end_trap(),),
            entry_holon_id="billing_dag",
        )

    with pytest.raises(ValueError, match="cannot self-delegate"):
        AgentTopologyManifest(
            metadata=_metadata(),
            agents=(_tier1_coord("root_coord", "billing_worker"), worker),
            holon_registry=(holon,),
            trap_table=(_end_trap(),),
            entry_holon_id="billing_dag",
        )


def test_manifest_rejects_trap_table_without_terminal_end_rule() -> None:
    coord = _tier1_coord("worker_a", "worker_b")
    worker_a = _worker("worker_a")
    worker_b = _worker("worker_b")
    holon_a = _holon("worker_a", holon_id="holon_a")
    holon_b = _holon("worker_b", holon_id="holon_b")

    with pytest.raises(ValueError, match="at least one TrapRule targeting '__END__'"):
        AgentTopologyManifest(
            metadata=_metadata(),
            agents=(coord, worker_a, worker_b),
            holon_registry=(holon_a, holon_b),
            trap_table=(
                TrapRule(
                    source_holon_id="holon_a",
                    exit_signal="STEP_DONE",
                    target_holon_id="holon_b",
                ),
            ),
            entry_holon_id="holon_a",
        )

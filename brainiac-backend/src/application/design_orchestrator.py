"""Three-stage AI design agent pipeline with caching, delta synthesis, and telemetry."""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from pydantic import Field, ValidationError

from ..domain.models.base import ImmutableModel
from ..domain.models.domain_blueprint import DomainBlueprint
from ..domain.models.manifest import (
    AgentSpec,
    AgentTier,
    AgentTopologyManifest,
    HolonSpec,
    HolonType,
    ManifestMetadata,
    TrapRule,
)
from ..domain.models.unified_ir import UnifiedIR
from ..domain.services.comparator import BlueprintComparator, BlueprintDiff
from ..domain.services.topology_rules import (
    TopologyRuleViolation,
    enforce_topology_rules,
    extract_available_tools,
    extract_concrete_tools,
    tool_id,
)
from ..ports.blueprint_registry import BlueprintRegistryPort
from ..ports.llm import CascadingLLMPort, StructuredLLMPort
from ..ports.security import (
    ManifestSignerPort,
    ManifestValidatorPort,
    SignedManifest,
)
from ..ports.storage import ArtifactStorePort

DESIGN_SYSTEM_PROMPT = """You are the AI Design Agent for Trusted Brainiac, a governance-first multi-agent platform.
Compile the organization into a valid multi-agent topology.

Strict Architectural Rules:
1. Coordinator Hierarchy:
   - Include at least one `tier_1_coordinator`.
   - Tier 1 & Tier 2 Coordinators are DELEGATION-ONLY (`allowed_tool_ids` MUST be empty) and MUST have a non-empty `delegates_to` referencing valid `agents` (no self-delegation).
2. Tier 3 Workers MUST declare a `specialty` (memory_specialist, analytical_reasoner, or sandbox_coder) and hold all tool bindings.
3. Tool Binding & Unclaimed Concrete Operations:
   - `allowed_tool_ids` may ONLY contain verbatim ids from `available_tools` (`Entity.method`). Never invent tool ids.
   - If concrete operational tools in `unclaimed_tools` remain unclaimed by any workflow role (e.g., `Department.assignStaff`, `Ward.hasAvailableBed`, `Appointment.reschedule`, `Appointment.cancel`), either bind them to an appropriate worker or synthesize a dedicated `operations_admin_worker` (and `operations_holon` if needed) so domain capabilities are not silently dropped.
4. Map matched roles to their standard blueprint role IDs; create new agents for custom roles.
5. Every Tier 3 worker MUST belong to at least one holon's `member_agent_ids`.
6. Assign workflows to Holons:
   - `flat_swarm` for parallel exploration/simulation (requires >= 2 `member_agent_ids`)
   - `adversarial_triad` for high-stakes verification/disputes (requires >= 2 `member_agent_ids`)
   - `sequential_dag` for deterministic operational pipelines; single-agent workflows MUST use `sequential_dag`
7. Deterministic DHMT `trap_table` Routing (UPPER_SNAKE_CASE exit signals):
   - Chain multi-stage downstream workflows in sequence rather than terminating early when a subsequent stage exists (e.g., `clinical_consultation_holon --[DISPENSE_MEDICATION]--> dispense_medication_holon --[MEDICATION_DISPENSED]--> settle_patient_billing_holon --[BILLING_COMPLETE]--> __END__`).
   - Keep direct bypass transitions when an intermediate stage is optional (e.g., `clinical_consultation_holon --[SETTLE_BILLING]--> settle_patient_billing_holon`).
   - Route to `target_holon_id: "__END__"` ONLY from genuinely terminal workflow exit signals, and ensure at least one `TrapRule` terminates at `"__END__"`.
8. All `agent_id` and `holon_id` values must be lowercase snake_case (`"__END__"` is only valid as `TrapRule.target_holon_id`).
9. Keep every `description` field concise (strictly under 10 words).
10. Always include `entry_holon_id`, set to the primary starting holon in `holon_registry`.
"""

DELTA_DESIGN_SYSTEM_PROMPT = """You are the AI Design Agent for Trusted Brainiac operating in DELTA mode.
Standard coordinators, workers, and workflows are already compiled in `default_agents` and `default_holons`.
Emit ONLY the organization-specific delta and complete `trap_table` routing:
1. `agents`: ONLY create new agents for `custom_roles` and unclaimed operational capabilities.
   - Do NOT re-emit `default_agents` or default coordinators; the platform automatically appends your new Tier-3 workers (and any new Tier-2 coordinators) into the default coordinators' `delegates_to`.
   - Tier 3 Workers: declare `specialty`, set `mapped_blueprint_role_id` to null, and bind ONLY verbatim ids from `available_tools`.
   - Unclaimed Concrete Tools: review `unclaimed_tools` carefully. Bind workflow tools to their custom role workers; if concrete operational tools remain unclaimed by any workflow role (e.g., `Department.assignStaff`, `Ward.hasAvailableBed`, `Appointment.reschedule`, `Appointment.cancel`), either bind them to an appropriate worker or synthesize a dedicated `operations_admin_worker` (and `operations_holon` if needed) so domain capabilities are not silently dropped.
2. `holon_registry`: ONLY create new holons for `custom_workflows` (plus `operations_holon` if you synthesized `operations_admin_worker`). Do NOT re-emit `default_holons`.
   - Every new Tier 3 worker MUST appear in at least one holon's `member_agent_ids`.
   - Single-agent holons MUST use `sequential_dag`; `adversarial_triad` and `flat_swarm` require >= 2 `member_agent_ids`.
3. `entry_holon_id`: choose the primary starting holon id (from `default_holons` or your new `holon_registry`).
4. Deterministic DHMT `trap_table` Routing (UPPER_SNAKE_CASE exit signals):
   - Chain multi-stage downstream workflows in sequence rather than terminating early when a subsequent stage exists (e.g., `clinical_consultation_holon --[DISPENSE_MEDICATION]--> dispense_medication_holon --[MEDICATION_DISPENSED]--> settle_patient_billing_holon --[BILLING_COMPLETE]--> __END__`).
   - Keep direct bypass transitions when an intermediate stage is optional (e.g., `clinical_consultation_holon --[SETTLE_BILLING]--> settle_patient_billing_holon`).
   - If you synthesized `operations_holon`, wire an auxiliary route from `entry_holon_id` (e.g., `MANAGE_OPERATIONS -> operations_holon` and `OPERATIONS_COMPLETE -> __END__`).
   - Route to `target_holon_id: "__END__"` ONLY from genuinely terminal workflow exit signals, and ensure at least one `TrapRule` targets `"__END__"`.
5. All `agent_id` and `holon_id` values must be lowercase snake_case. Keep every `description` strictly under 10 words.
"""

PROMPT_SCHEMA_EPOCH = "v2.0"
PROMPT_VERSION = (
    f"{PROMPT_SCHEMA_EPOCH}-"
    + hashlib.sha256(
        f"{PROMPT_SCHEMA_EPOCH}\n{DESIGN_SYSTEM_PROMPT}\n---\n{DELTA_DESIGN_SYSTEM_PROMPT}".encode()
    ).hexdigest()[:12]
)

GREENFIELD_BLUEPRINT_ID = "greenfield"
DEFAULT_MAX_ATTEMPTS = 3


class TopologyDraft(ImmutableModel):
    """Full topology schema emitted when no blueprint defaults apply."""

    agents: tuple[AgentSpec, ...] = Field(min_length=1)
    holon_registry: tuple[HolonSpec, ...] = Field(min_length=1)
    trap_table: tuple[TrapRule, ...] = ()
    entry_holon_id: str


class TopologyDeltaDraft(ImmutableModel):
    """Delta topology schema emitted when merging onto matched blueprint defaults."""

    agents: tuple[AgentSpec, ...] = ()
    holon_registry: tuple[HolonSpec, ...] = ()
    trap_table: tuple[TrapRule, ...] = ()
    entry_holon_id: str


@dataclass(frozen=True)
class OrchestratorTiming:
    """Stage timings and model telemetry captured within DesignOrchestrator."""

    ir_hash_ms: float
    blueprint_diff_ms: float
    cache_lookup_ms: float
    llm_synthesis_ms: float
    cache_hit: bool
    model_used: str
    retry_count: int


class TopologyCompilationError(RuntimeError):
    """Raised when no attempt produced a draft that passes deterministic validation."""

    def __init__(self, attempts: int, errors: Sequence[str]) -> None:
        self.attempts = attempts
        self.errors: tuple[str, ...] = tuple(errors)
        details = "\n".join(f"  attempt {i}: {err}" for i, err in enumerate(self.errors, start=1))
        super().__init__(
            f"Design agent failed to produce a valid topology after {attempts} attempts:\n{details}"
        )


def _dedupe_preserve_order(items: Iterable[str], *, exclude: str | None = None) -> tuple[str, ...]:
    seen: set[str] = set()
    ordered: list[str] = []
    for item in items:
        if item == exclude or item in seen:
            continue
        seen.add(item)
        ordered.append(item)
    return tuple(ordered)


class DesignOrchestrator:
    """Zone 4 Use Case: UnifiedIR -> Blueprint Diff -> AgentTopologyManifest -> SignedManifest."""

    def __init__(
        self,
        *,
        blueprint_registry: BlueprintRegistryPort,
        comparator: BlueprintComparator,
        llm: StructuredLLMPort,
        validator: ManifestValidatorPort,
        signer: ManifestSignerPort,
        artifact_store: ArtifactStorePort | None = None,
        max_attempts: int = DEFAULT_MAX_ATTEMPTS,
        prompt_version: str = PROMPT_VERSION,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        self._registry = blueprint_registry
        self._comparator = comparator
        self._llm = llm
        self._validator = validator
        self._signer = signer
        self._store = artifact_store
        self._max_attempts = max_attempts
        self._prompt_version = prompt_version

    def execute(self, ir: UnifiedIR, *, use_cache: bool = True) -> SignedManifest:
        signed, _ = self.execute_with_metrics(ir, use_cache=use_cache)
        return signed

    def execute_with_metrics(
        self, ir: UnifiedIR, *, use_cache: bool = True
    ) -> tuple[SignedManifest, OrchestratorTiming]:
        # Stage 1a: Canonical IR hashing
        t0 = time.perf_counter()
        ir_hash = self._hash_ir(ir)
        ir_hash_ms = (time.perf_counter() - t0) * 1000.0

        # Stage 1b: Deterministic blueprint lookup, diff, and concrete tool extraction
        t1 = time.perf_counter()
        blueprint = self._registry.find_by_domain(ir.business_ops.company.domain)
        diff = self._comparator.compare(ir, blueprint) if blueprint is not None else None
        available_tools = extract_available_tools(ir)
        concrete_tools = extract_concrete_tools(ir)
        default_agents, default_holons = self._active_blueprint_defaults(
            blueprint=blueprint,
            diff=diff,
            available_tools=available_tools,
        )
        use_delta = bool(blueprint is not None and (default_agents or default_holons))
        tools_bound_by_defaults = {
            t for agent in (default_agents if use_delta else ()) for t in agent.allowed_tool_ids
        }
        unclaimed_tools = tuple(sorted(set(concrete_tools) - tools_bound_by_defaults))

        blueprint_version = self._blueprint_version_tag(blueprint)
        cache_key = self.compute_cache_key(
            phase1_contract_hash=ir_hash,
            blueprint_version=blueprint_version,
            prompt_version=self._prompt_version,
        )
        blueprint_diff_ms = (time.perf_counter() - t1) * 1000.0

        # Stage 1c: Content-addressed cache lookup
        t2 = time.perf_counter()
        cached: SignedManifest | None = None
        if use_cache and self._store is not None:
            cached = self._store.load_manifest(ir.business_ops.company.name, cache_key)
        cache_lookup_ms = (time.perf_counter() - t2) * 1000.0

        if cached is not None:
            validated = self._validator.validate(cached.manifest)
            signed_cached = self._signer.sign(validated)
            return signed_cached, OrchestratorTiming(
                ir_hash_ms=ir_hash_ms,
                blueprint_diff_ms=blueprint_diff_ms,
                cache_lookup_ms=cache_lookup_ms,
                llm_synthesis_ms=0.0,
                cache_hit=True,
                model_used="cache",
                retry_count=0,
            )

        # Stage 2 + 3: LLM synthesis (delta or full) + deterministic assembly & validation
        metadata = ManifestMetadata(
            organization_name=ir.business_ops.company.name,
            base_blueprint_id=(
                blueprint.blueprint_id if blueprint is not None else GREENFIELD_BLUEPRINT_ID
            ),
            phase1_contract_hash=ir_hash,
            cache_key=cache_key,
        )
        system_prompt = DELTA_DESIGN_SYSTEM_PROMPT if use_delta else DESIGN_SYSTEM_PROMPT
        base_prompt = self._build_user_prompt(
            ir=ir,
            blueprint=blueprint,
            diff=diff,
            available_tools=available_tools,
            unclaimed_tools=unclaimed_tools,
            default_agents=default_agents if use_delta else (),
            default_holons=default_holons if use_delta else (),
        )

        t3 = time.perf_counter()
        manifest, model_used, retry_count = self._synthesize_manifest(
            system_prompt=system_prompt,
            base_prompt=base_prompt,
            metadata=metadata,
            available_tools=available_tools,
            default_agents=default_agents if use_delta else (),
            default_holons=default_holons if use_delta else (),
            use_delta=use_delta,
            prefer_fallback=(blueprint is None),
        )
        llm_synthesis_ms = (time.perf_counter() - t3) * 1000.0

        return self._signer.sign(manifest), OrchestratorTiming(
            ir_hash_ms=ir_hash_ms,
            blueprint_diff_ms=blueprint_diff_ms,
            cache_lookup_ms=cache_lookup_ms,
            llm_synthesis_ms=llm_synthesis_ms,
            cache_hit=False,
            model_used=model_used,
            retry_count=retry_count,
        )

    def _synthesize_manifest(
        self,
        *,
        system_prompt: str,
        base_prompt: str,
        metadata: ManifestMetadata,
        available_tools: Sequence[str],
        default_agents: tuple[AgentSpec, ...],
        default_holons: tuple[HolonSpec, ...],
        use_delta: bool,
        prefer_fallback: bool,
    ) -> tuple[AgentTopologyManifest, str, int]:
        schema_cls: type[TopologyDeltaDraft | TopologyDraft] = (
            TopologyDeltaDraft if use_delta else TopologyDraft
        )

        if isinstance(self._llm, CascadingLLMPort):
            assembled_holder: list[AgentTopologyManifest] = []

            def validate_draft(draft: TopologyDraft | TopologyDeltaDraft) -> None:
                try:
                    assembled = self._merge_and_validate(
                        draft=draft,
                        metadata=metadata,
                        available_tools=available_tools,
                        default_agents=default_agents,
                        default_holons=default_holons,
                    )
                except (ValidationError, TopologyRuleViolation) as exc:
                    raise ValueError(self._describe(exc)) from exc
                assembled_holder.append(assembled)

            try:
                result = self._llm.generate_cascading(
                    system_prompt=system_prompt,
                    user_prompt=base_prompt,
                    response_schema=schema_cls,
                    temperature=0.0,
                    prefer_fallback=prefer_fallback,
                    domain_validator=validate_draft,
                )
            except RuntimeError as exc:
                raise TopologyCompilationError(1, [str(exc)]) from exc

            return assembled_holder[-1], result.model_used, result.retry_count

        errors: list[str] = []
        model_label = getattr(self._llm, "model_name", type(self._llm).__name__)
        for attempt in range(self._max_attempts):
            draft = self._llm.generate_structured(
                system_prompt=system_prompt,
                user_prompt=self._with_feedback(base_prompt, errors),
                response_schema=schema_cls,
                temperature=0.0,
            )
            try:
                manifest = self._merge_and_validate(
                    draft=draft,
                    metadata=metadata,
                    available_tools=available_tools,
                    default_agents=default_agents,
                    default_holons=default_holons,
                )
            except (ValidationError, TopologyRuleViolation) as exc:
                errors.append(self._describe(exc))
                continue
            return manifest, str(model_label), attempt

        raise TopologyCompilationError(self._max_attempts, errors)

    def _merge_and_validate(
        self,
        *,
        draft: TopologyDraft | TopologyDeltaDraft,
        metadata: ManifestMetadata,
        available_tools: Sequence[str],
        default_agents: tuple[AgentSpec, ...],
        default_holons: tuple[HolonSpec, ...],
    ) -> AgentTopologyManifest:
        merged_agents, merged_holons = self._merge_defaults_with_delta(
            default_agents=default_agents,
            default_holons=default_holons,
            delta_agents=draft.agents,
            delta_holons=draft.holon_registry,
        )
        enforce_topology_rules(
            agents=merged_agents,
            holons=merged_holons,
            available_tools=available_tools,
        )
        manifest = AgentTopologyManifest(
            metadata=metadata,
            agents=merged_agents,
            holon_registry=merged_holons,
            trap_table=draft.trap_table,
            entry_holon_id=draft.entry_holon_id,
        )
        return self._validator.validate(manifest)

    @staticmethod
    def _active_blueprint_defaults(
        *,
        blueprint: DomainBlueprint | None,
        diff: BlueprintDiff | None,
        available_tools: Sequence[str],
    ) -> tuple[tuple[AgentSpec, ...], tuple[HolonSpec, ...]]:
        if blueprint is None or diff is None:
            return (), ()
        if not blueprint.default_agents and not blueprint.default_holons:
            return (), ()
        if not diff.matched_roles and not diff.matched_workflows:
            return (), ()

        role_name_by_id = {r.role_id: r.name for r in blueprint.standard_roles}
        matched_role_names = {name.lower() for name in diff.matched_roles}
        known_tools = set(available_tools)

        preliminary_agents: list[AgentSpec] = []
        for agent in blueprint.default_agents:
            if agent.mapped_blueprint_role_id is not None:
                std_name = role_name_by_id.get(agent.mapped_blueprint_role_id, "")
                if std_name.lower() not in matched_role_names:
                    continue
            filtered_tools = tuple(t for t in agent.allowed_tool_ids if t in known_tools)
            preliminary_agents.append(
                agent.model_copy(update={"allowed_tool_ids": filtered_tools})
            )

        active_ids = {a.agent_id for a in preliminary_agents}
        active_agents = tuple(
            agent.model_copy(
                update={
                    "delegates_to": tuple(d for d in agent.delegates_to if d in active_ids),
                }
            )
            if agent.delegates_to
            else agent
            for agent in preliminary_agents
        )

        active_holons: list[HolonSpec] = []
        for holon in blueprint.default_holons:
            kept_members = tuple(aid for aid in holon.member_agent_ids if aid in active_ids)
            if not kept_members:
                continue
            adjusted_type = (
                HolonType.SEQUENTIAL_DAG if len(set(kept_members)) == 1 else holon.holon_type
            )
            active_holons.append(
                holon.model_copy(
                    update={"member_agent_ids": kept_members, "holon_type": adjusted_type}
                )
            )

        return active_agents, tuple(active_holons)

    @staticmethod
    def _merge_defaults_with_delta(
        *,
        default_agents: tuple[AgentSpec, ...],
        default_holons: tuple[HolonSpec, ...],
        delta_agents: tuple[AgentSpec, ...],
        delta_holons: tuple[HolonSpec, ...],
    ) -> tuple[tuple[AgentSpec, ...], tuple[HolonSpec, ...]]:
        if not default_agents and not default_holons:
            return delta_agents, delta_holons

        delta_agent_ids = {a.agent_id for a in delta_agents}
        kept_defaults = [a for a in default_agents if a.agent_id not in delta_agent_ids]

        new_tier3_ids = [a.agent_id for a in delta_agents if a.tier == AgentTier.TIER_3_WORKER]
        new_tier2_ids = [
            a.agent_id for a in delta_agents if a.tier == AgentTier.TIER_2_COORDINATOR
        ]

        has_default_tier2 = any(a.tier == AgentTier.TIER_2_COORDINATOR for a in kept_defaults)
        wired_defaults: list[AgentSpec] = []
        for agent in kept_defaults:
            if agent.tier == AgentTier.TIER_2_COORDINATOR and new_tier3_ids:
                updated_targets = _dedupe_preserve_order(
                    (*agent.delegates_to, *new_tier3_ids), exclude=agent.agent_id
                )
                wired_defaults.append(agent.model_copy(update={"delegates_to": updated_targets}))
            elif agent.tier == AgentTier.TIER_1_COORDINATOR:
                extra_for_tier1 = new_tier2_ids if has_default_tier2 else [
                    *new_tier2_ids,
                    *new_tier3_ids,
                ]
                if extra_for_tier1:
                    updated_targets = _dedupe_preserve_order(
                        (*agent.delegates_to, *extra_for_tier1), exclude=agent.agent_id
                    )
                    wired_defaults.append(
                        agent.model_copy(update={"delegates_to": updated_targets})
                    )
                else:
                    wired_defaults.append(agent)
            else:
                wired_defaults.append(agent)

        merged_agents = tuple(wired_defaults) + delta_agents

        delta_holon_ids = {h.holon_id for h in delta_holons}
        merged_holons = tuple(
            h for h in default_holons if h.holon_id not in delta_holon_ids
        ) + delta_holons

        return merged_agents, merged_holons

    @staticmethod
    def compute_cache_key(
        *,
        phase1_contract_hash: str,
        blueprint_version: str,
        prompt_version: str,
    ) -> str:
        raw = f"{phase1_contract_hash}:{blueprint_version}:{prompt_version}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    @staticmethod
    def _blueprint_version_tag(blueprint: DomainBlueprint | None) -> str:
        if blueprint is None:
            return GREENFIELD_BLUEPRINT_ID
        canonical = json.dumps(
            blueprint.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
        )
        digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:12]
        return f"{blueprint.blueprint_id}@{blueprint.version}:{digest}"

    @staticmethod
    def _describe(exc: ValidationError | TopologyRuleViolation) -> str:
        if isinstance(exc, TopologyRuleViolation):
            return "; ".join(exc.violations)
        return "; ".join(
            f"{'.'.join(str(p) for p in err['loc']) or 'manifest'}: {err['msg']}"
            for err in exc.errors()
        )

    @staticmethod
    def _with_feedback(base_prompt: str, errors: Sequence[str]) -> str:
        if not errors:
            return base_prompt
        return (
            f"{base_prompt}\n\n"
            "Your previous draft was REJECTED by the deterministic validator for these reasons:\n"
            f"- {errors[-1]}\n"
            "Return a corrected topology that fixes every issue above."
        )

    @staticmethod
    def _hash_ir(ir: UnifiedIR) -> str:
        canonical = json.dumps(ir.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    @staticmethod
    def _compact_workflows(ir: UnifiedIR) -> list[dict[str, Any]]:
        entity_names = {e.id: e.name for e in ir.data_model.entities}
        role_names = {r.id: r.name for r in ir.business_ops.roles}
        return [
            {
                "name": wf.name,
                "trigger": wf.trigger,
                "roles": [role_names.get(rid, rid) for rid in wf.allowed_role_ids],
                "tools": [
                    tool_id(
                        entity_names.get(
                            step.target_entity_id,
                            step.target_entity_id.removeprefix("ent_"),
                        ),
                        step.method_name,
                    )
                    for step in wf.steps
                ],
            }
            for wf in ir.business_ops.workflows
        ]

    @classmethod
    def _build_user_prompt(
        cls,
        *,
        ir: UnifiedIR,
        blueprint: DomainBlueprint | None,
        diff: BlueprintDiff | None,
        available_tools: Sequence[str],
        unclaimed_tools: Sequence[str] = (),
        default_agents: tuple[AgentSpec, ...] = (),
        default_holons: tuple[HolonSpec, ...] = (),
    ) -> str:
        is_delta = bool(default_agents or default_holons)
        all_workflows = cls._compact_workflows(ir)

        if is_delta and diff is not None:
            custom_role_set = {name.lower() for name in diff.custom_roles}
            custom_wf_set = {name.lower() for name in diff.custom_workflows}
            roles_map = {
                r.name: r.description
                for r in ir.business_ops.roles
                if r.name.lower() in custom_role_set
            }
            workflows_payload = [
                wf for wf in all_workflows if str(wf["name"]).lower() in custom_wf_set
            ]
        else:
            roles_map = {r.name: r.description for r in ir.business_ops.roles}
            workflows_payload = all_workflows

        diff_payload: dict[str, Any] | None = None
        if diff is not None:
            diff_payload = diff.model_dump(
                mode="json", exclude={"blueprint_id", "company_name"}
            )
            if blueprint is not None and not is_delta:
                diff_payload["standard_role_ids"] = {
                    r.name: r.role_id for r in blueprint.standard_roles
                }

        payload: dict[str, Any] = {
            "organization": ir.business_ops.company.model_dump(mode="json"),
            "blueprint_diff": diff_payload,
            "roles": roles_map,
            "workflows": workflows_payload,
            "available_tools": list(available_tools),
            "unclaimed_tools": list(unclaimed_tools),
        }
        if is_delta:
            payload["default_agents"] = [
                {"agent_id": a.agent_id, "role": a.role, "tier": a.tier.value}
                for a in default_agents
            ]
            payload["default_holons"] = [
                {"holon_id": h.holon_id, "members": list(h.member_agent_ids)}
                for h in default_holons
            ]

        header = (
            "Synthesize ONLY the delta agents/holons plus complete trap_table.\n"
            if is_delta
            else "Compile the organization into a full agent topology.\n"
        )
        return header + json.dumps(payload, separators=(",", ":"))

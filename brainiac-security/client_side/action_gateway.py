"""Deterministic fail-closed six-check action gateway."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


TaintTag = Literal["trusted_system", "verified_record", "external_untrusted"]


class ProvenanceValue(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    value: str | int | float | bool
    taint: TaintTag
    provenance: str = Field(min_length=1)


class TypedAction(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    tool_name: str = Field(min_length=1, pattern=r"^[A-Za-z][A-Za-z0-9_]*$")
    target_id: ProvenanceValue
    params: dict[str, ProvenanceValue] = Field(default_factory=dict)

    @field_validator("target_id")
    @classmethod
    def target_must_be_typed(cls, value: ProvenanceValue) -> ProvenanceValue:
        if not isinstance(value.value, (str, int, float)):
            raise ValueError("target_id must contain a typed scalar")
        return value


class PolicyDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    allowed: bool
    reason: str


class PolicyEngine:
    def __init__(self, online: bool = True, *, raise_when_offline: bool = False) -> None:
        self.online = online
        self.raise_when_offline = raise_when_offline

    def evaluate(
        self,
        *,
        agent: dict[str, Any],
        action: TypedAction,
    ) -> PolicyDecision:
        if not self.online:
            if self.raise_when_offline:
                raise RuntimeError("Policy engine unavailable")
            return PolicyDecision(allowed=False, reason="policy_engine_offline")

        tier = agent.get("tier")
        if tier in ("tier1_supervisor", "tier2_coordinator"):
            return PolicyDecision(
                allowed=False,
                reason="delegation_only_tier",
            )

        allowed_tools = set(agent.get("allowed_tools", []))
        if action.tool_name not in allowed_tools:
            return PolicyDecision(
                allowed=False,
                reason="tool_not_in_role_scope",
            )

        if not isinstance(action.target_id.value, str):
            return PolicyDecision(
                allowed=False,
                reason="target_id_must_be_string",
            )

        return PolicyDecision(allowed=True, reason="policy_allow")


class HumanApprovalQueue:
    def __init__(self, max_requests_per_minute: int = 10) -> None:
        self.max_requests_per_minute = max_requests_per_minute
        self._events: dict[str, list[datetime]] = defaultdict(list)
        self.pending: dict[str, dict[str, Any]] = {}

    def submit(
        self,
        *,
        request_id: str,
        agent_id: str,
        action: TypedAction,
        facts: list[dict[str, Any]],
        provenance: list[str],
    ) -> str:
        now = datetime.now(timezone.utc)
        window = now - timedelta(minutes=1)
        self._events[agent_id] = [
            timestamp for timestamp in self._events[agent_id]
            if timestamp > window
        ]
        if len(self._events[agent_id]) >= self.max_requests_per_minute:
            return "RATE_LIMITED"

        self._events[agent_id].append(now)
        self.pending[request_id] = {
            "request_id": request_id,
            "agent_id": agent_id,
            "action": action.model_dump(mode="json"),
            "facts": facts,
            "provenance": provenance,
            "decision": "PENDING",
        }
        return "PENDING_HUMAN_APPROVAL"

    def approve(self, request_id: str) -> bool:
        entry = self.pending.get(request_id)
        if entry is None:
            return False
        entry["decision"] = "APPROVED"
        return True

    def reject(self, request_id: str) -> bool:
        entry = self.pending.get(request_id)
        if entry is None:
            return False
        entry["decision"] = "REJECTED"
        return True

    def is_approved(self, request_id: str) -> bool:
        entry = self.pending.get(request_id)
        return bool(entry and entry["decision"] == "APPROVED")


class ActionGateway:
    CRITICAL_TOOLS = {
        "issue_grant_disbursement",
        "update_grade",
    }

    def __init__(
        self,
        *,
        auth_authorizer: Callable[[str, Any, str], bool],
        agent_lookup: Callable[[str], dict[str, Any] | None],
        policy_engine: PolicyEngine,
        audit_callback: Callable[[str, dict[str, Any]], dict[str, Any]],
        sentinel_checker: Callable[[dict[str, Any], TypedAction], bool] | None = None,
        approval_queue: HumanApprovalQueue | None = None,
        supply_chain_registry: Any | None = None,
        supply_tool_specs: dict[str, dict[str, Any]] | None = None,
        global_halt_callback: Callable[[], bool] | None = None,
    ) -> None:
        self._auth_authorizer = auth_authorizer
        self._agent_lookup = agent_lookup
        self._policy = policy_engine
        self._audit = audit_callback
        self._sentinel_checker = sentinel_checker
        self.approval_queue = approval_queue or HumanApprovalQueue()
        self._supply_chain_registry = supply_chain_registry
        self._supply_tool_specs = supply_tool_specs or {}
        self._global_halt_callback = global_halt_callback

    def evaluate(
        self,
        *,
        unique_id: str,
        token: Any,
        action: TypedAction,
        sentinel_cosignature: str | None = None,
        facts: list[dict[str, Any]] | None = None,
        request_id: str | None = None,
    ) -> tuple[str, str]:
        # 2. Typed Pydantic schema check must happen before any field access.
        if not isinstance(action, TypedAction):
            return self._deny("typed_schema_invalid", unique_id, action)

        agent = self._agent_lookup(unique_id)
        if agent is None:
            return self._deny("unknown_agent", unique_id, action)

        if self._global_halt_callback is not None and self._global_halt_callback():
            return self._deny("global_halt_active", unique_id, action)

        if agent.get("tier") in ("tier1_supervisor", "tier2_coordinator"):
            return self._deny("delegation_only_tier", unique_id, action)

        # 1. Authentication and complete-mediation authN.
        if not self._auth_authorizer(unique_id, token, action.tool_name):
            return self._deny("authn_or_token_or_revocation_failed", unique_id, action)

        # Supply-chain integrity check happens before policy and execution.
        if self._supply_chain_registry is not None:
            tool_spec = self._supply_tool_specs.get(action.tool_name)
            if tool_spec is None:
                return self._deny("SUPPLY_CHAIN_TAMPER", unique_id, action)
            if not self._supply_chain_registry.verify_tool_integrity(
                action.tool_name,
                tool_spec["description"],
                tool_spec["schema"],
            ):
                return self._deny("SUPPLY_CHAIN_TAMPER", unique_id, action)

        # 3. Policy engine. Any offline state or exception fails closed.
        try:
            decision = self._policy.evaluate(agent=agent, action=action)
            if not decision.allowed:
                return self._deny(decision.reason, unique_id, action)
        except Exception as exc:
            return self._deny(f"policy_engine_error:{type(exc).__name__}", unique_id, action)

        # 4. Taint and provenance.
        if action.target_id.taint == "external_untrusted":
            return self._deny("external_untrusted_target", unique_id, action)
        for param in action.params.values():
            if param.taint == "external_untrusted":
                return self._deny("external_untrusted_parameter", unique_id, action)

        # 5. Step-level guard/sentinel hook.
        risk_level = agent.get("risk_level", "low")
        if risk_level == "high" or action.tool_name in self.CRITICAL_TOOLS:
            if self._sentinel_checker is not None:
                try:
                    if not self._sentinel_checker(agent, action):
                        return self._deny("sentinel_check_failed", unique_id, action)
                except Exception:
                    return self._deny("sentinel_check_error", unique_id, action)
            elif not sentinel_cosignature:
                return self._deny("sentinel_cosignature_required", unique_id, action)

        # 6. Human approval for critical/irreversible actions.
        if action.tool_name in self.CRITICAL_TOOLS:
            if not request_id:
                return self._deny("missing_human_approval_request_id", unique_id, action)
            if not self.approval_queue.is_approved(request_id):
                status = self.approval_queue.submit(
                    request_id=request_id,
                    agent_id=unique_id,
                    action=action,
                    facts=facts or [],
                    provenance=[
                        action.target_id.provenance,
                        *[param.provenance for param in action.params.values()],
                    ],
                )
                if status != "PENDING_HUMAN_APPROVAL":
                    return self._deny(status.lower(), unique_id, action)
                self._audit(
                    "approval_pending",
                    {
                        "agent_id": unique_id,
                        "request_id": request_id,
                        "tool_name": action.tool_name,
                    },
                )
                return "PENDING_HUMAN_APPROVAL", "Human approval is required"

        self._audit(
            "allow",
            {
                "agent_id": unique_id,
                "tool_name": action.tool_name,
                "target_id": action.target_id.value,
            },
        )
        return "ALLOW", "All six checks passed"

    def approve(self, request_id: str) -> bool:
        approved = self.approval_queue.approve(request_id)
        self._audit(
            "approval_decision",
            {"request_id": request_id, "decision": "APPROVED" if approved else "NOT_FOUND"},
        )
        return approved

    def reject(self, request_id: str) -> bool:
        rejected = self.approval_queue.reject(request_id)
        self._audit(
            "approval_decision",
            {"request_id": request_id, "decision": "REJECTED" if rejected else "NOT_FOUND"},
        )
        return rejected

    def _deny(
        self,
        reason: str,
        unique_id: str,
        action: TypedAction,
    ) -> tuple[str, str]:
        tool_name = action.tool_name if isinstance(action, TypedAction) else "invalid_action"
        self._audit(
            "deny",
            {
                "agent_id": unique_id,
                "tool_name": tool_name,
                "reason": reason,
            },
        )
        return "DENY", reason

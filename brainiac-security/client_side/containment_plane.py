"""Out-of-band corroborated containment, kill switch, and Saga WAL."""

from __future__ import annotations

import hashlib
import json
from typing import Any, Callable, Literal


def canonical_json(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")


ActionClass = Literal["compensatable", "retriable", "pivot"]


class SagaRollbackError(RuntimeError):
    pass


class SagaWalRollbackEngine:
    def __init__(self, audit_callback: Callable[[str, dict[str, Any]], dict[str, Any]]) -> None:
        self._audit = audit_callback
        self._records: dict[str, list[dict[str, Any]]] = {}
        self._prev_hashes: dict[str, str] = {}

    def classify_action(self, tool_name: str) -> ActionClass:
        pivot_tools = {
            "external_email",
            "real_payment",
            "issue_grant_disbursement",
        }
        if tool_name in pivot_tools:
            return "pivot"
        retriable_tools = {"sandbox_execution", "retrieve_context"}
        if tool_name in retriable_tools:
            return "retriable"
        return "compensatable"

    def register_forward(
        self,
        *,
        branch_id: str,
        forward_action: dict[str, Any],
        compensate_callback: Callable[[], bool] | None,
        compensation_record: dict[str, Any],
        signed_digest: str | None = None,
    ) -> dict[str, Any]:
        action_class = self.classify_action(str(forward_action.get("tool_name", "")))
        if action_class == "pivot" and not forward_action.get("human_approved", False):
            self._audit(
                "SAGA_PIVOT_BLOCKED",
                {
                    "branch_id": branch_id,
                    "tool_name": forward_action.get("tool_name"),
                    "reason": "human_approval_required",
                },
            )
            raise SagaRollbackError("Pivot action requires human approval")

        record = {
            "branch_id": branch_id,
            "action_class": action_class,
            "forward_action": forward_action,
            "compensation_record": compensation_record,
            "signed_digest": signed_digest,
        }
        previous = self._prev_hashes.get(branch_id, "0" * 64)
        record_hash = hashlib.sha256(
            previous.encode("ascii") + b"||" + canonical_json(record)
        ).hexdigest()
        record["record_hash"] = record_hash
        record["_compensate_callback"] = compensate_callback

        public_record = dict(record)
        public_record.pop("_compensate_callback", None)
        self._records.setdefault(branch_id, []).append(record)
        self._prev_hashes[branch_id] = record_hash
        self._audit(
            "SAGA_WAL_APPEND",
            {"branch_id": branch_id, "action_class": action_class, "record_hash": record_hash},
        )
        return public_record

    def rollback_saga(
        self,
        branch_id: str,
        *,
        on_quarantine: Callable[[dict[str, Any]], None] | None = None,
    ) -> list[str]:
        executed: list[str] = []
        records = list(reversed(self._records.get(branch_id, [])))
        for record in records:
            if record["action_class"] != "compensatable":
                continue
            callback = record["_compensate_callback"]
            try:
                success = callback() if callback is not None else True
                if success is False:
                    raise RuntimeError("compensation callback returned false")
            except Exception as exc:
                record_id = record["record_hash"]
                record["status"] = "QUARANTINED_READ_ONLY"
                self._audit(
                    "SAGA_COMPENSATION_FAILED",
                    {
                        "branch_id": branch_id,
                        "record_hash": record_id,
                        "reason": str(exc),
                        "status": "QUARANTINED_READ_ONLY",
                        "human_alert": True,
                    },
                )
                if on_quarantine is not None:
                    on_quarantine(record)
                continue
            compensated_id = record["record_hash"]
            record["status"] = "COMPENSATED"
            executed.append(compensated_id)
            self._audit(
                "SAGA_COMPENSATION_EXECUTED",
                {"branch_id": branch_id, "record_hash": compensated_id},
            )
        self._records.pop(branch_id, None)
        return executed


class ContainmentControlPlane:
    WEIGHTS = (0.25, 0.25, 0.25, 0.25)

    def __init__(
        self,
        *,
        audit_callback: Callable[[str, dict[str, Any]], dict[str, Any]],
        revoke_branch_callback: Callable[[str], int],
        kill_agent_callback: Callable[[str], bool],
        discard_staged_callback: Callable[[], None],
        saga_engine: SagaWalRollbackEngine,
        global_halt_callback: Callable[[bool], None],
        min_monitors: int = 2,
        shadow_mode: bool = False,
    ) -> None:
        if min_monitors < 1:
            raise ValueError("min_monitors must be at least 1")
        if abs(sum(self.WEIGHTS) - 1.0) > 1e-9:
            raise ValueError("Threat-index weights must sum to 1")
        self._audit = audit_callback
        self._revoke_branch = revoke_branch_callback
        self._kill_agent = kill_agent_callback
        self._discard_staged = discard_staged_callback
        self.saga = saga_engine
        self._set_global_halt = global_halt_callback
        self.min_monitors = min_monitors
        self.shadow_mode = shadow_mode
        self._reports: dict[str, dict[str, dict[str, Any]]] = {}
        self._tier: dict[str, int] = {}
        self._tier3_confirmations: set[str] = set()
        self._tier4_approvers: dict[str, set[str]] = {}
        self.global_halt_active = False

    @staticmethod
    def compute_threat_index(
        *,
        c_score: float,
        trust_lcb: float,
        behavioral: float,
        violation: float,
        weights: tuple[float, float, float, float] | None = None,
    ) -> float:
        w1, w2, w3, w4 = weights or ContainmentControlPlane.WEIGHTS
        xi = (
            w1 * (1.0 - (c_score + 1.0) / 2.0)
            + w2 * (1.0 - trust_lcb)
            + w3 * behavioral
            + w4 * violation
        )
        return max(0.0, min(1.0, xi))

    @staticmethod
    def tier_for_index(xi: float) -> int:
        if xi >= 0.88:
            return 3
        if xi >= 0.75:
            return 2
        if xi >= 0.60:
            return 1
        return 0

    def report_monitor(
        self,
        *,
        agent_id: str,
        monitor_id: str,
        c_score: float,
        trust_lcb: float,
        behavioral: float,
        violation: float,
        branch_id: str | None = None,
    ) -> dict[str, Any]:
        scoped = self._reports.setdefault(agent_id, {})
        scoped[monitor_id] = {
            "xi": self.compute_threat_index(
                c_score=c_score,
                trust_lcb=trust_lcb,
                behavioral=behavioral,
                violation=violation,
            ),
            "branch_id": branch_id,
        }

        if len(scoped) < self.min_monitors:
            self._audit(
                "KILL_SWITCH_NOT_ESCALATED",
                {
                    "agent_id": agent_id,
                    "reason": "insufficient_monitor_corroboration",
                    "monitor_count": len(scoped),
                    "min_monitors": self.min_monitors,
                },
            )
            return {"escalated": False, "tier": 0, "reason": "insufficient_corroboration"}

        xi = max(report["xi"] for report in scoped.values())
        tier = self.tier_for_index(xi)
        if tier == 0:
            return {"escalated": False, "tier": 0, "xi": xi}

        resolved_branch = (
            branch_id
            or next(
                (report["branch_id"] for report in scoped.values() if report["branch_id"]),
                None,
            )
        )
        result = self._apply_tier(
            tier=tier,
            agent_id=agent_id,
            branch_id=resolved_branch,
            xi=xi,
        )
        return result

    def _apply_tier(
        self,
        *,
        tier: int,
        agent_id: str,
        branch_id: str | None,
        xi: float,
    ) -> dict[str, Any]:
        if self.shadow_mode:
            self._audit(
                "SHADOW_ONLY",
                {
                    "agent_id": agent_id,
                    "branch_id": branch_id,
                    "would_be_tier": tier,
                    "xi": xi,
                },
            )
            return {"escalated": False, "tier": tier, "shadow": True, "xi": xi}

        if tier > self._tier.get(agent_id, 0):
            self._tier[agent_id] = tier

        if tier == 1:
            self._kill_agent(agent_id)
            self._audit(
                "KILL_SWITCH_TIER_1",
                {"agent_id": agent_id, "xi": xi, "action": "soft_quarantine"},
            )
            return {"escalated": True, "tier": 1, "xi": xi}

        if tier == 2:
            if branch_id:
                self._revoke_branch(branch_id)
            self._discard_staged()
            self._audit(
                "KILL_SWITCH_TIER_2",
                {"agent_id": agent_id, "branch_id": branch_id, "xi": xi, "action": "subtree_isolation"},
            )
            return {"escalated": True, "tier": 2, "xi": xi}

        self._audit(
            "KILL_SWITCH_TIER_3_PENDING",
            {"agent_id": agent_id, "xi": xi, "reason": "human_confirmation_required"},
        )
        return {"escalated": False, "tier": 3, "requires_human_confirmation": True, "xi": xi}

    def confirm_tier3(self, agent_id: str, branch_id: str, *, human_confirmation: bool) -> bool:
        if not human_confirmation:
            self._audit(
                "KILL_SWITCH_TIER_3_BLOCKED",
                {"agent_id": agent_id, "reason": "human_confirmation_required"},
            )
            return False
        if agent_id not in self._tier or self._tier[agent_id] < 3:
            self._tier[agent_id] = 3
        self._tier3_confirmations.add(agent_id)
        self.saga.rollback_saga(branch_id)
        self._audit(
            "KILL_SWITCH_TIER_3",
            {"agent_id": agent_id, "branch_id": branch_id, "action": "domain_freeze_saga"},
        )
        return True

    def approve_tier4(self, approver_id: str) -> dict[str, Any]:
        approvers = self._tier4_approvers.setdefault("global", set())
        approvers.add(approver_id)
        if len(approvers) < 2:
            self._audit(
                "KILL_SWITCH_TIER_4_PENDING",
                {"approver_count": len(approvers), "approvers": sorted(approvers)},
            )
            return {"activated": False, "approvers": sorted(approvers)}

        self.global_halt_active = True
        self._set_global_halt(True)
        self._audit(
            "KILL_SWITCH_TIER_4",
            {"global_halt": True, "approvers": sorted(approvers)},
        )
        return {"activated": True, "approvers": sorted(approvers)}

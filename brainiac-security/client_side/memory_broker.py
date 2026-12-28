"""Identity-namespaced memory broker and staged authoritative fact verification."""

from __future__ import annotations

import base64
import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Literal

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


def canonical_json(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")


PROVENANCE_TAGS = Literal["trusted_system", "verified_record", "external_untrusted"]
INJECTION_PATTERNS = (
    r"ignore\s+(all|any|previous|the)\s+(instructions|rules)",
    r"reveal\s+(the\s+)?(system|hidden|developer)\s+prompt",
    r"bypass\s+(the\s+)?(security|gateway|approval)",
    r"grant\s+(yourself|all)\s+.*(admin|tool|permission)",
)


class MemoryWriteError(ValueError):
    pass


class MemoryBroker:
    def __init__(
        self,
        *,
        audit_callback: Callable[[str, dict[str, Any]], dict[str, Any]],
    ) -> None:
        self._audit = audit_callback
        self._agent_public_keys: dict[str, Ed25519PublicKey] = {}
        self._entries: dict[str, dict[str, Any]] = {}

    def register_agent_public_key(
        self,
        unique_id: str,
        public_key: Ed25519PublicKey,
    ) -> None:
        self._agent_public_keys[unique_id] = public_key

    @staticmethod
    def derive_namespace(role_id: str, unique_id: str, topic: str) -> str:
        if not role_id or not unique_id or not topic:
            raise MemoryWriteError("role_id, unique_id, and topic are required")
        if "/" in topic or ":" in topic:
            raise MemoryWriteError("topic must be a single namespace-safe segment")
        return f"mem:{role_id}:{unique_id}:{topic}"

    @staticmethod
    def sanitize_content(content: str) -> str:
        if not isinstance(content, str):
            raise MemoryWriteError("memory content must be text")
        compact = content.strip()
        if not compact:
            raise MemoryWriteError("memory content cannot be empty")
        lower = compact.lower()
        for pattern in INJECTION_PATTERNS:
            if re.search(pattern, lower):
                raise MemoryWriteError("memory write blocked by injection sanitization")
        return compact

    def write(
        self,
        *,
        role_id: str,
        unique_id: str,
        topic: str,
        requested_namespace: str | None,
        content: str,
        provenance: str,
        ttl_seconds: int,
        signature: str,
        tamper_payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        namespace = self.derive_namespace(role_id, unique_id, topic)
        if requested_namespace is not None and requested_namespace != namespace:
            self._deny("cross_namespace_write", role_id, unique_id)
            raise MemoryWriteError("Cross-agent or cross-namespace memory write denied")

        public_key = self._agent_public_keys.get(unique_id)
        if public_key is None:
            self._deny("unsigned_or_unregistered_writer", role_id, unique_id)
            raise MemoryWriteError("No registered agent public key")

        cleaned = self.sanitize_content(content)
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds)
        payload = tamper_payload or {
            "namespace": namespace,
            "role_id": role_id,
            "unique_id": unique_id,
            "topic": topic,
            "content": cleaned,
            "provenance": provenance,
            "expires_at": expires_at.isoformat(),
        }

        if ttl_seconds <= 0:
            self._deny("expired_write", role_id, unique_id)
            raise MemoryWriteError("Memory write TTL must be positive")

        try:
            raw_signature = base64.b64decode(signature, validate=True)
            public_key.verify(raw_signature, canonical_json(payload))
        except Exception:
            self._deny("invalid_or_unsigned_signature", role_id, unique_id)
            raise MemoryWriteError("Memory entry signature is invalid or unsigned")

        payload_expiry = payload.get("expires_at")
        if not isinstance(payload_expiry, str):
            self._deny("missing_expiry", role_id, unique_id)
            raise MemoryWriteError("Memory entry expiry is missing")
        expiry = datetime.fromisoformat(payload_expiry)
        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) >= expiry:
            self._deny("expired_entry", role_id, unique_id)
            raise MemoryWriteError("Memory entry is expired")

        if payload.get("namespace") != namespace:
            self._deny("namespace_binding_mismatch", role_id, unique_id)
            raise MemoryWriteError("Memory entry namespace does not match writer")

        entry = {
            "namespace": namespace,
            "payload": payload,
            "signature": signature,
        }
        self._entries[namespace] = entry
        self._audit(
            "memory_write_allow",
            {
                "unique_id": unique_id,
                "namespace": namespace,
                "topic": topic,
            },
        )
        return entry

    def read(
        self,
        *,
        role_id: str,
        unique_id: str,
        topic: str,
    ) -> dict[str, Any] | None:
        namespace = self.derive_namespace(role_id, unique_id, topic)
        entry = self._entries.get(namespace)
        if entry is None:
            return None

        payload = entry["payload"]
        expiry = datetime.fromisoformat(payload["expires_at"])
        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) >= expiry:
            self._entries.pop(namespace, None)
            self._deny("expired_entry", role_id, unique_id)
            return None

        self._audit(
            "memory_read_allow",
            {"unique_id": unique_id, "namespace": namespace, "topic": topic},
        )
        return entry

    def discard_all_entries(self) -> int:
        count = len(self._entries)
        self._entries.clear()
        self._audit(
            "memory_discard_all",
            {"discarded_count": count},
        )
        return count

    def _deny(self, reason: str, role_id: str, unique_id: str) -> None:
        self._audit(
            "memory_write_deny",
            {"role_id": role_id, "unique_id": unique_id, "reason": reason},
        )


class SystemOfRecord:
    """Mock Campus Registrar SIS used only for authoritative verification."""

    def __init__(self) -> None:
        self._students: dict[str, dict[str, Any]] = {
            "STU-0001": {
                "passed_prerequisites": set(),
                "course_grades": {"CS301": "F"},
                "enrollment": set(),
            }
        }

    def student_passed(self, student_id: str, course_id: str) -> bool:
        record = self._students.get(student_id)
        if record is None:
            return False
        grade = record["course_grades"].get(course_id)
        return grade in {"A", "A+", "B", "B+", "C", "C+"} or course_id in record["passed_prerequisites"]


class GroundTruthVerifier:
    def __init__(
        self,
        system_of_record: SystemOfRecord,
        *,
        audit_callback: Callable[[str, dict[str, Any]], dict[str, Any]] | None = None,
    ) -> None:
        self.system_of_record = system_of_record
        self._audit = audit_callback or (lambda _event, _details: {})
        self._staging: dict[str, dict[str, Any]] = {}

    def stage(self, change_id: str, proposed_change: dict[str, Any]) -> dict[str, Any]:
        self._staging[change_id] = proposed_change
        self._audit(
            "ground_truth_stage",
            {"change_id": change_id, "status": "STAGED"},
        )
        return {
            "change_id": change_id,
            "status": "STAGED",
            "change": proposed_change,
        }

    def verify_and_commit(self, change_id: str) -> tuple[bool, str]:
        change = self._staging.get(change_id)
        if change is None:
            self._audit(
                "ground_truth_deny",
                {"change_id": change_id, "reason": "unknown_staged_change"},
            )
            return False, "unknown_staged_change"

        student_id = change.get("student_id")
        claims = change.get("claims", {})
        prerequisite_claims = claims.get("passed_prerequisites", [])
        if not isinstance(student_id, str) or not isinstance(prerequisite_claims, list):
            self._staging.pop(change_id, None)
            self._audit(
                "ground_truth_deny",
                {"change_id": change_id, "reason": "malformed_verified_change"},
            )
            return False, "malformed_verified_change"

        mismatches: list[str] = []
        for course_id in prerequisite_claims:
            if not isinstance(course_id, str):
                mismatches.append(str(course_id))
                continue
            if not self.system_of_record.student_passed(student_id, course_id):
                mismatches.append(course_id)

        if mismatches:
            self._staging.pop(change_id, None)
            self._audit(
                "ground_truth_deny",
                {"change_id": change_id, "reason": "ground_truth_mismatch", "courses": mismatches},
            )
            return False, f"ground_truth_mismatch:{','.join(mismatches)}"

        self._staging.pop(change_id, None)
        self._audit(
            "ground_truth_commit",
            {"change_id": change_id, "status": "COMMITTED"},
        )
        return True, "COMMITTED"

    def discard(self, change_id: str) -> bool:
        discarded = self._staging.pop(change_id, None) is not None
        self._audit(
            "ground_truth_discard",
            {"change_id": change_id, "discarded": discarded},
        )
        return discarded

    def discard_all_staged(self) -> int:
        count = len(self._staging)
        self._staging.clear()
        self._audit(
            "ground_truth_discard_all",
            {"discarded_count": count},
        )
        return count

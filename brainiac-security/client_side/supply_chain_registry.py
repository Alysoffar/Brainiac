"""Pinned tool integrity and fail-closed egress allowlisting."""

from __future__ import annotations

import hashlib
import json
from typing import Any, Callable
from urllib.parse import urlparse


def canonical_digest(description: str, schema: dict[str, Any]) -> str:
    canonical = json.dumps(
        {"description": description, "schema": schema},
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


class SupplyChainRegistry:
    def __init__(
        self,
        *,
        audit_callback: Callable[[str, dict[str, Any]], dict[str, Any]],
        allowed_domains: set[str] | None = None,
    ) -> None:
        self._pins: dict[str, str] = {}
        self.allowed_domains = {
            domain.lower().strip(".")
            for domain in (allowed_domains or set())
        }
        self._audit = audit_callback

    def register_tool(
        self,
        tool_name: str,
        description: str,
        schema: dict[str, Any],
    ) -> str:
        digest = canonical_digest(description, schema)
        self._pins[tool_name] = digest
        self._audit(
            "SUPPLY_CHAIN_PIN",
            {"tool_name": tool_name, "sha256": digest},
        )
        return digest

    def verify_tool_integrity(
        self,
        tool_name: str,
        live_description: str,
        live_schema: dict[str, Any],
    ) -> bool:
        if tool_name not in self._pins:
            self._audit(
                "SUPPLY_CHAIN_TAMPER",
                {"tool_name": tool_name, "reason": "unregistered_tool"},
            )
            return False
        live_digest = canonical_digest(live_description, live_schema)
        if live_digest != self._pins[tool_name]:
            self._audit(
                "SUPPLY_CHAIN_TAMPER",
                {
                    "tool_name": tool_name,
                    "reason": "description_or_schema_hash_mismatch",
                    "expected": self._pins[tool_name],
                    "actual": live_digest,
                },
            )
            return False
        return True

    def verify_egress(self, domain: str) -> bool:
        normalized = domain.strip().lower().rstrip(".")
        if "://" in normalized:
            normalized = (urlparse(normalized).hostname or "").lower().rstrip(".")
        allowed = normalized in self.allowed_domains
        self._audit(
            "EGRESS_ALLOW" if allowed else "EGRESS_DENY",
            {"domain": normalized},
        )
        return allowed

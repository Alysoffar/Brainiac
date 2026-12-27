"""Catalog and function-calling schemas for the base security engine."""

from __future__ import annotations

from typing import Any


MANDATORY_TOOL_IDS = (
    "identity_pki",
    "macaroon_tokens",
    "quarantined_intake",
    "action_gateway",
    "supply_chain_registry",
    "a2a_signed_envelopes",
    "memory_broker_verifier",
    "audit_saga_wal",
)

ADAPTIVE_TOOL_IDS = (
    "safeclaw_sentinel",
    "ts_guard",
    "bpd_trust_monitor",
    "kill_switch_control_plane",
    "consensus_approval_queue",
)

BASE_SECURITY_TOOLS: dict[str, dict[str, Any]] = {
    "identity_pki": {
        "tool_id": "identity_pki",
        "name": "Identity PKI",
        "category": "mandatory",
        "mode": "deterministic",
        "owasp": ["ASI03", "ASI07", "ASI10"],
        "summary": "Issues UUIDv7/SPIFFE identities, validates CSRs, and issues short-lived certificates.",
        "default_config": {"spiffe_prefix": "spiffe://client.local", "cert_ttl_minutes": 30},
    },
    "macaroon_tokens": {
        "tool_id": "macaroon_tokens",
        "name": "Macaroon Capability Tokens",
        "category": "mandatory",
        "mode": "deterministic",
        "owasp": ["ASI02", "ASI03", "ASI10"],
        "summary": "Issues sender-bound attenuating tokens with branch-generation revocation.",
        "default_config": {"max_ttl_minutes": 60, "branch_generation_revocation": True},
    },
    "quarantined_intake": {
        "tool_id": "quarantined_intake",
        "name": "Quarantined Intake",
        "category": "mandatory",
        "mode": "hybrid",
        "owasp": ["ASI01", "ASI06", "ASI09"],
        "summary": "Runs zero-tool extraction and attaches taint labels while discarding raw text.",
        "default_config": {"zero_tools": True, "zero_credentials": True},
    },
    "action_gateway": {
        "tool_id": "action_gateway",
        "name": "Action Gateway",
        "category": "mandatory",
        "mode": "deterministic",
        "owasp": ["ASI02", "ASI03", "ASI05", "ASI09"],
        "summary": "Runs the ordered six-check fail-closed state-changing action gate.",
        "default_config": {"fail_closed": True, "checks": ["authn", "schema", "policy", "taint", "ts_guard", "human"]},
    },
    "supply_chain_registry": {
        "tool_id": "supply_chain_registry",
        "name": "Supply Chain Registry",
        "category": "mandatory",
        "mode": "deterministic",
        "owasp": ["ASI04"],
        "summary": "Pins tool descriptions, dependencies, SBOM data, and egress allowlists.",
        "default_config": {"hash_algorithm": "sha256", "egress_allowlist_required": True},
    },
    "a2a_signed_envelopes": {
        "tool_id": "a2a_signed_envelopes",
        "name": "Signed A2A Envelopes",
        "category": "mandatory",
        "mode": "deterministic",
        "owasp": ["ASI07", "ASI10"],
        "summary": "Signs A2A envelopes and rejects malformed, replayed, or wrong-task messages.",
        "default_config": {"algorithm": "ed25519", "nonce_ttl_seconds": 60},
    },
    "memory_broker_verifier": {
        "tool_id": "memory_broker_verifier",
        "name": "Memory Broker Verifier",
        "category": "mandatory",
        "mode": "deterministic",
        "owasp": ["ASI06", "ASI09"],
        "summary": "Controls memory namespaces, writes, expiry, encryption, and System-of-Record facts.",
        "default_config": {"signed_writes": True, "identity_namespaces": True, "aad_fields": ["tenant_id", "namespace"]},
    },
    "audit_saga_wal": {
        "tool_id": "audit_saga_wal",
        "name": "Audit and Saga WAL",
        "category": "mandatory",
        "mode": "deterministic",
        "owasp": ["ASI08", "ASI10"],
        "summary": "Maintains a hash-chained audit log and compensating rollback records.",
        "default_config": {"hash_algorithm": "sha256", "append_only": True},
    },
    "safeclaw_sentinel": {
        "tool_id": "safeclaw_sentinel",
        "name": "SafeClaw Sentinel",
        "category": "adaptive",
        "mode": "learned",
        "owasp": ["ASI01", "ASI02", "ASI03", "ASI10"],
        "summary": "Provides independent 1-to-1 sidecar review for high-risk functional agents.",
        "default_config": {"pairing": "one_to_one", "independent_pod": True},
    },
    "ts_guard": {
        "tool_id": "ts_guard",
        "name": "TS-Guard",
        "category": "adaptive",
        "mode": "learned",
        "owasp": ["ASI02", "ASI05"],
        "summary": "Performs step-level semantic inspection inside Action Gateway check 5.",
        "default_config": {"target_latency_ms": 40, "can_repair": True},
    },
    "bpd_trust_monitor": {
        "tool_id": "bpd_trust_monitor",
        "name": "BPD Trust Monitor",
        "category": "adaptive",
        "mode": "advisory",
        "owasp": ["ASI08", "ASI10"],
        "summary": "Tracks signed interaction attribution and proposes edge pruning.",
        "default_config": {"advisory_only": True, "signed_dag": True},
    },
    "kill_switch_control_plane": {
        "tool_id": "kill_switch_control_plane",
        "name": "Kill Switch Control Plane",
        "category": "adaptive",
        "mode": "deterministic",
        "owasp": ["ASI08", "ASI10"],
        "summary": "Coordinates corroborated, shadow-first, tiered containment decisions.",
        "default_config": {"tiers": ["soft_quarantine", "subtree_isolation", "domain_freeze", "global_halt"], "shadow_mode": True},
    },
    "consensus_approval_queue": {
        "tool_id": "consensus_approval_queue",
        "name": "Consensus Approval Queue",
        "category": "adaptive",
        "mode": "hybrid",
        "owasp": ["ASI09", "ASI10"],
        "summary": "Coordinates multi-judge review and rate-limited human approval.",
        "default_config": {"sybil_protection": True, "rate_limited": True},
    },
}


def list_security_tools(category: str | None = None) -> list[dict[str, Any]]:
    if category is not None and category not in ("mandatory", "adaptive"):
        raise ValueError("category must be 'mandatory' or 'adaptive'")
    return [
        dict(tool)
        for tool in BASE_SECURITY_TOOLS.values()
        if category is None or tool["category"] == category
    ]


def get_tool_spec(tool_id: str) -> dict[str, Any]:
    if tool_id not in BASE_SECURITY_TOOLS:
        raise KeyError(f"Unknown security tool: {tool_id}")
    return dict(BASE_SECURITY_TOOLS[tool_id])


def check_owasp_coverage(selected_tool_ids: list[str]) -> dict[str, Any]:
    unknown = sorted(set(selected_tool_ids) - set(BASE_SECURITY_TOOLS))
    covered: set[str] = set()
    for tool_id in selected_tool_ids:
        if tool_id in BASE_SECURITY_TOOLS:
            covered.update(BASE_SECURITY_TOOLS[tool_id]["owasp"])
    all_codes = {f"ASI{i:02d}" for i in range(1, 11)}
    return {
        "selected_tools": list(selected_tool_ids),
        "covered": sorted(covered),
        "missing": sorted(all_codes - covered),
        "unknown": unknown,
    }


def openai_tool_schemas() -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": "list_security_tools",
                "description": "List the base security catalog, optionally filtered by category.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "category": {
                            "type": ["string", "null"],
                            "enum": ["mandatory", "adaptive", None],
                        }
                    },
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_tool_spec",
                "description": "Get one security tool specification.",
                "parameters": {
                    "type": "object",
                    "properties": {"tool_id": {"type": "string"}},
                    "required": ["tool_id"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "check_owasp_coverage",
                "description": "Check ASI01-ASI10 coverage for selected tool IDs.",
                "parameters": {
                    "type": "object",
                    "properties": {"selected_tool_ids": {"type": "array", "items": {"type": "string"}}},
                    "required": ["selected_tool_ids"],
                },
            },
        },
    ]

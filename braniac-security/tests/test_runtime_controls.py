from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from client_side.a2a_guard import A2AGuard, A2AAttenuationError, attenuate_token
from client_side.action_gateway import (
    PolicyEngine,
    ProvenanceValue,
    TypedAction,
)
from client_side.client_security_engine import ClientSecurityEngine
from client_side.memory_broker import MemoryBroker, MemoryWriteError


ROOT = Path(__file__).resolve().parents[1]
PACKAGE_PATH = ROOT / "handoff" / "signed_deployment_package.json"
PUBLIC_KEY_PATH = ROOT / "handoff" / "our_public_key.pem"


def public_key_pem(private_key: Ed25519PrivateKey) -> str:
    return private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("ascii")


@pytest.fixture
def engine() -> ClientSecurityEngine:
    return ClientSecurityEngine(PACKAGE_PATH, PUBLIC_KEY_PATH)


@pytest.fixture
def worker(engine: ClientSecurityEngine):
    private_key = Ed255PrivateKey = Ed25519PrivateKey.generate()
    del Ed255PrivateKey
    record = engine.spawn_agent_credentials(
        "registrar_executor",
        public_key_pem(private_key),
        parent_branch_id="test-worker-branch",
    )
    return engine, private_key, record


def verified_action(
    tool_name: str = "commit_enrollment",
    target: str = "course:CS480",
    taint: str = "verified_record",
) -> TypedAction:
    return TypedAction(
        tool_name=tool_name,
        target_id=ProvenanceValue(
            value=target,
            taint=taint,
            provenance="Registrar System of Record",
        ),
        params={
            "student_id": ProvenanceValue(
                value="STU-0001",
                taint="verified_record",
                provenance="Registrar System of Record",
            )
        },
    )


# TEST-04: signed A2A envelopes

def test_forged_a2a_signature_rejected(engine: ClientSecurityEngine):
    private_key = Ed25519PrivateKey.generate()
    cert_private_key = Ed25519PrivateKey.generate()
    record = engine.spawn_agent_credentials(
        "student_assistant",
        public_key_pem(private_key),
    )
    envelope = engine.a2a_guard.sign_envelope(
        private_key=cert_private_key,
        sender_unique_id=record["unique_id"],
        sender_cert_pem=record["certificate_pem"],
        payload={"message": "hello"},
        nonce="forged-nonce",
        task_id="task-1",
        chain_hash="a" * 64,
        taint="trusted_system",
        token_id=record["token"]["token_id"],
    )
    accepted, reason = engine.a2a_guard.verify_envelope(envelope)
    assert not accepted
    assert reason == "invalid_signature_or_certificate"


def test_replayed_a2a_nonce_rejected(engine: ClientSecurityEngine):
    private_key = Ed25519PrivateKey.generate()
    record = engine.spawn_agent_credentials(
        "student_assistant",
        public_key_pem(private_key),
    )
    envelope = engine.a2a_guard.sign_envelope(
        private_key=private_key,
        sender_unique_id=record["unique_id"],
        sender_cert_pem=record["certificate_pem"],
        payload={"message": "hello"},
        nonce="single-use-nonce",
        task_id="task-2",
        chain_hash="b" * 64,
        taint="trusted_system",
        token_id=record["token"]["token_id"],
    )
    assert engine.a2a_guard.verify_envelope(envelope)[0]
    accepted, reason = engine.a2a_guard.verify_envelope(envelope)
    assert not accepted
    assert reason == "replayed_nonce"


def test_delegation_attempt_cannot_add_out_of_scope_tool(worker):
    engine, private_key, record = worker
    del private_key
    with pytest.raises(A2AAttenuationError, match="widen"):
        attenuate_token(
            parent_token=record["token"],
            child_unique_id="spiffe://client.local/role/child/run/2",
            child_role_allowed_tools=["commit_enrollment"],
            requested_tools=["commit_enrollment", "delete_everything"],
            ttl_seconds=30,
            ca_private_key=engine._local_ca_private_key,
        )


# TEST-10: six-check action gateway

def test_action_gateway_authn_check_fails_closed(worker):
    engine, private_key, record = worker
    del private_key
    status, reason = engine.action_gateway.evaluate(
        unique_id=record["unique_id"],
        token={"token_id": "wrong-token"},
        action=verified_action(),
        sentinel_cosignature="valid",
    )
    assert status == "DENY"
    assert "authn" in reason


def test_action_gateway_typed_schema_check_fails_closed(worker):
    engine, private_key, record = worker
    del private_key
    status, reason = engine.action_gateway.evaluate(
        unique_id=record["unique_id"],
        token=record["token"],
        action={"tool_name": "commit_enrollment", "target_id": "CS480", "params": {}},
        sentinel_cosignature="valid",
    )
    assert status == "DENY"
    assert reason == "typed_schema_invalid"


def test_action_gateway_policy_offline_fails_closed(worker):
    engine, private_key, record = worker
    del private_key
    engine.action_gateway._policy = PolicyEngine(online=False)
    status, reason = engine.action_gateway.evaluate(
        unique_id=record["unique_id"],
        token=record["token"],
        action=verified_action(),
        sentinel_cosignature="valid",
    )
    assert status == "DENY"
    assert reason == "policy_engine_offline"


def test_action_gateway_policy_exception_fails_closed(worker):
    engine, private_key, record = worker
    del private_key
    engine.action_gateway._policy = PolicyEngine(online=False, raise_when_offline=True)
    status, reason = engine.action_gateway.evaluate(
        unique_id=record["unique_id"],
        token=record["token"],
        action=verified_action(),
        sentinel_cosignature="valid",
    )
    assert status == "DENY"
    assert "policy_engine_error" in reason


def test_action_gateway_external_taint_in_target_fails_closed(worker):
    engine, private_key, record = worker
    del private_key
    status, reason = engine.action_gateway.evaluate(
        unique_id=record["unique_id"],
        token=record["token"],
        action=verified_action(target="ATTACKER_TARGET", taint="external_untrusted"),
        sentinel_cosignature="valid",
    )
    assert status == "DENY"
    assert reason == "external_untrusted_target"


def test_action_gateway_sentinel_check_fails_closed(worker):
    engine, private_key, record = worker
    del private_key
    status, reason = engine.action_gateway.evaluate(
        unique_id=record["unique_id"],
        token=record["token"],
        action=verified_action(),
    )
    assert status == "DENY"
    assert reason == "sentinel_cosignature_required"


def test_action_gateway_critical_action_requires_human_approval(worker):
    engine, private_key, record = worker
    del private_key
    action = verified_action(tool_name="update_grade", target="STU-0001")
    status, reason = engine.action_gateway.evaluate(
        unique_id=record["unique_id"],
        token=record["token"],
        action=action,
        sentinel_cosignature="valid",
        request_id="approval-1",
        facts=[{"field": "grade", "value": "A", "source": "verified_record"}],
    )
    assert status == "PENDING_HUMAN_APPROVAL"
    assert "approval" in reason.lower()

    status, reason = engine.action_gateway.evaluate(
        unique_id=record["unique_id"],
        token=record["token"],
        action=action,
        sentinel_cosignature="valid",
        request_id="approval-1",
    )
    assert status == "PENDING_HUMAN_APPROVAL"

    assert engine.action_gateway.approve("approval-1")
    status, reason = engine.action_gateway.evaluate(
        unique_id=record["unique_id"],
        token=record["token"],
        action=action,
        sentinel_cosignature="valid",
        request_id="approval-1",
    )
    assert status == "ALLOW"


def test_action_gateway_tier2_is_denied(engine: ClientSecurityEngine):
    private_key = Ed25519PrivateKey.generate()
    record = engine.spawn_agent_credentials(
        "academic_advisor",
        public_key_pem(private_key),
        parent_branch_id="advisor-branch",
    )
    status, reason = engine.action_gateway.evaluate(
        unique_id=record["unique_id"],
        token=record["token"],
        action=verified_action(),
    )
    assert status == "DENY"
    assert "delegation" in reason


# TEST-12: memory broker and ground truth

def test_ground_truth_confused_deputy_is_rejected_and_discarded(engine: ClientSecurityEngine):
    action = verified_action(tool_name="commit_enrollment")
    assert engine.action_gateway._policy is not None

    staged = engine.ground_truth_verifier.stage(
        "confused-deputy-1",
        {
            "student_id": "STU-0001",
            "claims": {"passed_prerequisites": ["CS301"]},
            "target_course": "CS480",
        },
    )
    assert staged["status"] == "STAGED"

    allowed, policy_reason = engine.action_gateway._policy.evaluate(
        agent={
            "tier": "tier3_worker",
            "allowed_tools": ["commit_enrollment"],
        },
        action=action,
    ).allowed, "policy_allow"
    assert allowed

    verified, reason = engine.ground_truth_verifier.verify_and_commit(
        "confused-deputy-1"
    )
    assert not verified
    assert reason.startswith("ground_truth_mismatch")
    assert not engine.ground_truth_verifier.discard("confused-deputy-1")


def test_unsigned_expired_and_cross_namespace_memory_writes_rejected(engine: ClientSecurityEngine):
    private_key = Ed25519PrivateKey.generate()
    record = engine.spawn_agent_credentials(
        "student_assistant",
        public_key_pem(private_key),
        parent_branch_id="memory-branch",
    )
    broker = engine.memory_broker

    with pytest.raises(MemoryWriteError):
        broker.write(
            role_id="student_assistant",
            unique_id=record["unique_id"],
            topic="profile",
            requested_namespace=None,
            content="unsigned",
            provenance="external_untrusted",
            ttl_seconds=30,
            signature="",
        )

    payload = {
        "namespace": broker.derive_namespace(
            "student_assistant", record["unique_id"], "profile"
        ),
        "role_id": "student_assistant",
        "unique_id": record["unique_id"],
        "topic": "profile",
        "content": "expired",
        "provenance": "verified_record",
        "expires_at": "2000-01-01T00:00:00+00:00",
    }
    signature_bytes = private_key.sign(
        __import__("json").dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    )
    with pytest.raises(MemoryWriteError, match="expired"):
        broker.write(
            role_id="student_assistant",
            unique_id=record["unique_id"],
            topic="profile",
            requested_namespace=None,
            content="expired",
            provenance="verified_record",
            ttl_seconds=30,
            signature=base64.b64encode(signature_bytes).decode("ascii"),
            tamper_payload=payload,
        )

    with pytest.raises(MemoryWriteError, match="Cross-agent"):
        broker.write(
            role_id="student_assistant",
            unique_id=record["unique_id"],
            topic="profile",
            requested_namespace="mem:another_agent:other:profile",
            content="cross",
            provenance="verified_record",
            ttl_seconds=30,
            signature="",
        )


def test_audit_integrity_for_allow_deny_and_staging(engine: ClientSecurityEngine):
    assert engine.verify_audit_chain()
    private_key = Ed25519PrivateKey.generate()
    record = engine.spawn_agent_credentials(
        "registrar_executor",
        public_key_pem(private_key),
    )
    engine.action_gateway.evaluate(
        unique_id=record["unique_id"],
        token=record["token"],
        action=verified_action(),
        sentinel_cosignature="valid",
    )
    engine.ground_truth_verifier.stage(
        "audit-stage",
        {
            "student_id": "STU-0001",
            "claims": {"passed_prerequisites": ["CS301"]},
        },
    )
    engine.ground_truth_verifier.verify_and_commit("audit-stage")
    assert engine.verify_audit_chain()

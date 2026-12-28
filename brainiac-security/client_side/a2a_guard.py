"""Signed A2A envelopes, replay protection, and capability attenuation."""

from __future__ import annotations

import base64
import hashlib
import json
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from cryptography import x509
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)


def canonical_json(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")


class ReplayNonceStore:
    def __init__(self) -> None:
        self._seen: dict[tuple[str, str], float] = {}

    def check_and_store(self, sender_id: str, nonce: str, ttl_seconds: int = 60) -> bool:
        now = time.monotonic()
        self._seen = {
            key: expires
            for key, expires in self._seen.items()
            if expires > now
        }
        key = (sender_id, nonce)
        if key in self._seen:
            return False
        self._seen[key] = now + ttl_seconds
        return True


class A2AAttenuationError(ValueError):
    pass


class A2AGuard:
    def __init__(self, local_ca_cert: x509.Certificate, nonce_store: ReplayNonceStore | None = None) -> None:
        self._local_ca_cert = local_ca_cert
        self.nonce_store = nonce_store or ReplayNonceStore()

    def sign_envelope(
        self,
        *,
        private_key: Ed25519PrivateKey,
        sender_unique_id: str,
        sender_cert_pem: str,
        payload: dict[str, Any],
        nonce: str,
        task_id: str,
        chain_hash: str,
        taint: str,
        token_id: str,
    ) -> dict[str, Any]:
        timestamp_utc = datetime.now(timezone.utc).isoformat()
        unsigned = {
            "payload": payload,
            "timestamp_utc": timestamp_utc,
            "nonce": nonce,
            "task_id": task_id,
            "chain_hash": chain_hash,
            "taint": taint,
            "token_id": token_id,
            "sender_unique_id": sender_unique_id,
            "sender_cert_pem": sender_cert_pem,
        }
        signature = private_key.sign(canonical_json(unsigned))
        return {
            **unsigned,
            "signature": base64.b64encode(signature).decode("ascii"),
        }

    def verify_envelope(self, envelope: dict[str, Any]) -> tuple[bool, str]:
        required = {
            "payload",
            "timestamp_utc",
            "nonce",
            "task_id",
            "chain_hash",
            "taint",
            "token_id",
            "sender_unique_id",
            "sender_cert_pem",
            "signature",
        }
        if not isinstance(envelope, dict) or not required.issubset(envelope):
            return False, "malformed_envelope"

        try:
            cert = x509.load_pem_x509_certificate(
                str(envelope["sender_cert_pem"]).encode("ascii")
            )
            cert_public_key = cert.public_key()
            if not isinstance(cert_public_key, Ed25519PublicKey):
                return False, "invalid_certificate_key_type"

            ca_public_key = self._local_ca_cert.public_key()
            if not isinstance(ca_public_key, Ed25519PublicKey):
                return False, "invalid_local_ca"
            ca_public_key.verify(
                cert.signature,
                cert.tbs_certificate_bytes,
            )

            now = datetime.now(timezone.utc)
            timestamp = datetime.fromisoformat(str(envelope["timestamp_utc"]))
            if timestamp.tzinfo is None:
                timestamp = timestamp.replace(tzinfo=timezone.utc)
            skew = abs((now - timestamp).total_seconds())
            if skew > 60:
                return False, "clock_skew"

            sans = cert.extensions.get_extension_for_class(
                x509.SubjectAlternativeName
            ).value
            uri_ids = set(sans.get_values_for_type(x509.UniformResourceIdentifier))
            if envelope["sender_unique_id"] not in uri_ids:
                return False, "certificate_identity_mismatch"

            unsigned = {
                key: envelope[key]
                for key in (
                    "payload",
                    "timestamp_utc",
                    "nonce",
                    "task_id",
                    "chain_hash",
                    "taint",
                    "token_id",
                    "sender_unique_id",
                    "sender_cert_pem",
                )
            }
            signature = base64.b64decode(str(envelope["signature"]), validate=True)
            cert_public_key.verify(signature, canonical_json(unsigned))
        except Exception:
            return False, "invalid_signature_or_certificate"

        sender_id = str(envelope["sender_unique_id"])
        nonce = str(envelope["nonce"])
        if not nonce:
            return False, "missing_nonce"
        if not self.nonce_store.check_and_store(sender_id, nonce, ttl_seconds=60):
            return False, "replayed_nonce"
        return True, "accepted"


def parent_remaining_seconds(token: dict[str, Any]) -> float:
    payload = token.get("payload")
    if not isinstance(payload, dict):
        raise A2AAttenuationError("Parent token payload is missing")
    expires_at = payload.get("expires_at")
    if not isinstance(expires_at, str):
        raise A2AAttenuationError("Parent token expiry is missing")
    expiry = datetime.fromisoformat(expires_at)
    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)
    return max(0.0, (expiry - datetime.now(timezone.utc)).total_seconds())


def attenuate_token(
    *,
    parent_token: dict[str, Any],
    child_unique_id: str,
    child_role_allowed_tools: list[str],
    requested_tools: list[str],
    ttl_seconds: int,
    ca_private_key: Ed25519PrivateKey,
) -> dict[str, Any]:
    parent_payload = parent_token.get("payload")
    if not isinstance(parent_payload, dict):
        raise A2AAttenuationError("Parent token payload is missing")

    parent_tools = set(parent_payload.get("allowed_tools", []))
    child_role_tools = set(child_role_allowed_tools)
    requested = set(requested_tools)
    child_tools = requested & parent_tools & child_role_tools
    if child_tools != requested:
        raise A2AAttenuationError(
            "Delegation attempts to widen or exceed capability scope"
        )

    remaining = parent_remaining_seconds(parent_token)
    if ttl_seconds <= 0 or ttl_seconds > remaining:
        raise A2AAttenuationError("Child TTL exceeds parent remaining TTL")

    expires_at = datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds)
    payload = {
        "agent_id": child_unique_id,
        "role_id": parent_payload.get("role_id"),
        "tier": parent_payload.get("tier"),
        "branch_id": parent_payload["branch_id"],
        "generation_counter": parent_payload["generation_counter"],
        "allowed_tools": sorted(requested),
        "expires_at": expires_at.isoformat(),
        "parent_token_id": parent_token.get("token_id"),
    }
    payload["nonce"] = hashlib.sha256(
        canonical_json(payload) + child_unique_id.encode("utf-8")
    ).hexdigest()
    signature = ca_private_key.sign(canonical_json(payload))
    return {
        "payload": payload,
        "signature": base64.b64encode(signature).decode("ascii"),
        "token_id": hashlib.sha256(canonical_json(payload)).hexdigest(),
    }

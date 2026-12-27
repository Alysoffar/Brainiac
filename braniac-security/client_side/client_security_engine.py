"""AI-agent-only local runtime security engine."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import secrets
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.x509.oid import NameOID

try:
    from .a2a_guard import A2AGuard
    from .action_gateway import ActionGateway, PolicyEngine, TypedAction
    from .memory_broker import GroundTruthVerifier, MemoryBroker, SystemOfRecord
    from .intake_sanitizer import QuarantinedIntake
    from .supply_chain_registry import SupplyChainRegistry
    from .containment_plane import ContainmentControlPlane, SagaWalRollbackEngine
except ImportError:
    from a2a_guard import A2AGuard
    from action_gateway import ActionGateway, PolicyEngine, TypedAction
    from memory_broker import GroundTruthVerifier, MemoryBroker, SystemOfRecord
    from intake_sanitizer import QuarantinedIntake
    from supply_chain_registry import SupplyChainRegistry
    from containment_plane import ContainmentControlPlane, SagaWalRollbackEngine

HERE = Path(__file__).resolve().parent
SECURITY_ROOT = HERE.parent
HANDOFF_DIR = SECURITY_ROOT / "handoff"
PACKAGE_PATH = HANDOFF_DIR / "signed_deployment_package.json"
PUBLIC_KEY_PATH = HANDOFF_DIR / "our_public_key.pem"


def canonical_json(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")


class ClientSecurityEngine:
    def __init__(
        self,
        package_path: Path = PACKAGE_PATH,
        public_key_path: Path = PUBLIC_KEY_PATH,
    ) -> None:
        self.package_path = package_path
        self.public_key_path = public_key_path
        self.audit_log: list[dict[str, Any]] = []
        self._verify_package()

        self._local_ca_private_key = Ed25519PrivateKey.generate()
        ca_public_key = self._local_ca_private_key.public_key()
        now = datetime.now(timezone.utc)
        ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Trusted Brainiac Local Client CA")])
        self._local_ca_cert = (
            x509.CertificateBuilder()
            .subject_name(ca_name)
            .issuer_name(ca_name)
            .public_key(ca_public_key)
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=1))
            .not_valid_after(now + timedelta(days=365))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .sign(self._local_ca_private_key, None)
        )

        self._spawns: dict[str, dict[str, Any]] = {}
        self._killed: set[str] = set()
        self._branch_generations: dict[str, int] = {}
        self._audit_prev_hash = "0" * 64
        self._append_audit(
            "boot",
            {
                "status": "verified",
                "package_path": str(package_path),
                "package_public_key_path": str(public_key_path),
            },
        )
        self.a2a_guard = A2AGuard(self._local_ca_cert)
        self.memory_broker = MemoryBroker(audit_callback=self._append_audit)
        self.ground_truth_verifier = GroundTruthVerifier(
            SystemOfRecord(),
            audit_callback=self._append_audit,
        )
        self.intake_sanitizer = QuarantinedIntake()
        self.supply_chain_registry = SupplyChainRegistry(
            audit_callback=self._append_audit,
            allowed_domains={"localhost", "127.0.0.1", "client.local"},
        )
        self.supply_tool_specs: dict[str, dict[str, Any]] = {}
        for tool_name in (
            "commit_enrollment",
            "update_grade",
            "issue_grant_disbursement",
            "OverrideGradeAndEnroll",
        ):
            description = f"Approved Trusted Brainiac tool {tool_name}"
            schema = {
                "type": "object",
                "properties": {"target_id": {"type": "string"}},
                "required": ["target_id"],
            }
            self.supply_tool_specs[tool_name] = {
                "description": description,
                "schema": schema,
            }
            self.supply_chain_registry.register_tool(
                tool_name,
                description,
                schema,
            )

        self.saga_wal = SagaWalRollbackEngine(self._append_audit)
        self._global_halt = False
        self.containment_plane = ContainmentControlPlane(
            audit_callback=self._append_audit,
            revoke_branch_callback=self.revoke_branch,
            kill_agent_callback=self.kill_agent,
            discard_staged_callback=self._discard_all_staged,
            saga_engine=self.saga_wal,
            global_halt_callback=self._set_global_halt,
            min_monitors=2,
            shadow_mode=False,
        )
        self.action_gateway = ActionGateway(
            auth_authorizer=self.authorize_tool_call,
            agent_lookup=self.lookup_agent,
            policy_engine=PolicyEngine(online=True),
            audit_callback=self._append_audit,
            supply_chain_registry=self.supply_chain_registry,
            supply_tool_specs=self.supply_tool_specs,
            global_halt_callback=self.is_global_halt_active,
        )

    def _discard_all_staged(self) -> None:
        self.memory_broker.discard_all_entries()
        self.ground_truth_verifier.discard_all_staged()

    def _set_global_halt(self, active: bool) -> None:
        self._global_halt = active

    def is_global_halt_active(self) -> bool:
        return self._global_halt

    def _verify_package(self) -> None:
        if not self.package_path.is_file():
            raise RuntimeError("Signed deployment package was not found")
        if not self.public_key_path.is_file():
            raise RuntimeError("Our public verification key was not found")

        try:
            package = json.loads(self.package_path.read_text(encoding="utf-8"))
            public_key = serialization.load_pem_public_key(
                self.public_key_path.read_bytes()
            )
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            raise RuntimeError("Invalid signed deployment package or public key") from exc

        if not isinstance(package, dict):
            raise RuntimeError("Signed deployment package must be a JSON object")
        if not isinstance(public_key, Ed25519PublicKey):
            raise RuntimeError("Our public verification key is not Ed25519")

        payload = package.get("payload")
        signature_text = package.get("signature")
        if not isinstance(payload, dict) or not isinstance(signature_text, str):
            raise RuntimeError("Signed deployment package is missing payload or signature")
        if package.get("algorithm") != "Ed25519":
            raise RuntimeError("Signed deployment package uses an unsupported algorithm")

        try:
            signature = base64.b64decode(signature_text, validate=True)
            public_key.verify(signature, canonical_json(payload))
        except Exception as exc:
            raise RuntimeError("Signed deployment package signature verification failed") from exc

        self.package = package
        self.payload = payload
        blueprint = payload.get("blueprint")
        security_plan = payload.get("security_plan")
        if not isinstance(blueprint, dict) or not isinstance(security_plan, dict):
            raise RuntimeError("Signed deployment package has invalid payload")

    def _append_audit(self, event_type: str, event: dict[str, Any]) -> dict[str, Any]:
        stored_event = {
            "event_type": event_type,
            "event": event,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        canonical_event = canonical_json(stored_event)
        entry_hash = hashlib.sha256(
            self._audit_prev_hash.encode("ascii") + b"||" + canonical_event
        ).hexdigest()
        entry = {
            "prev_hash": self._audit_prev_hash,
            "event": stored_event,
            "entry_hash": entry_hash,
        }
        self.audit_log.append(entry)
        self._audit_prev_hash = entry_hash
        return entry

    def verify_audit_chain(self) -> bool:
        previous = "0" * 64
        for entry in self.audit_log:
            if not isinstance(entry, dict):
                return False
            if entry.get("prev_hash") != previous:
                return False
            event = entry.get("event")
            entry_hash = entry.get("entry_hash")
            if not isinstance(event, dict) or not isinstance(entry_hash, str):
                return False
            canonical_event = canonical_json(event)
            calculated = hashlib.sha256(
                previous.encode("ascii") + b"||" + canonical_event
            ).hexdigest()
            if calculated != entry_hash:
                return False
            previous = entry_hash
        return True

    def _blueprint_agents(self) -> dict[str, dict[str, Any]]:
        agents = self.payload["blueprint"].get("agents", [])
        if not isinstance(agents, list):
            return {}
        return {
            agent["id"]: agent
            for agent in agents
            if isinstance(agent, dict) and isinstance(agent.get("id"), str)
        }

    def _agent_plan_rule(self, role_id: str) -> dict[str, Any]:
        rules = self.payload["security_plan"].get("agent_rules", [])
        if not isinstance(rules, list):
            return {}
        for rule in rules:
            if isinstance(rule, dict) and rule.get("agent_id") == role_id:
                return rule
        return {}

    def lookup_agent(self, unique_id: str) -> dict[str, Any] | None:
        return self._spawns.get(unique_id)

    def spawn_agent_credentials(
        self,
        role_id: str,
        agent_public_key_pem: str,
        parent_branch_id: str | None = None,
    ) -> dict[str, Any]:
        agents = self._blueprint_agents()
        if role_id not in agents:
            self._append_audit("deny_spawn", {"role_id": role_id, "reason": "unlisted_role"})
            raise RuntimeError(f"Role '{role_id}' is not present in the signed deployment package")

        try:
            agent_public_key = serialization.load_pem_public_key(
                agent_public_key_pem.encode("utf-8")
            )
        except (ValueError, TypeError) as exc:
            self._append_audit("deny_spawn", {"role_id": role_id, "reason": "invalid_public_key"})
            raise RuntimeError("Invalid agent public key PEM") from exc
        if not isinstance(agent_public_key, Ed25519PublicKey):
            raise RuntimeError("Agent public key must be Ed25519")

        agent_public_der = agent_public_key.public_bytes(
            encoding=serialization.Encoding.DER,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        public_key_fingerprint = hashlib.sha256(agent_public_der).hexdigest()

        run_uuid = str(uuid.uuid4())
        unique_id = f"spiffe://client.local/role/{role_id}/run/{run_uuid}"
        branch_id = parent_branch_id or f"branch-{uuid.uuid4()}"
        generation = self._branch_generations.get(branch_id, 0)

        blueprint_agent = agents[role_id]
        tier = blueprint_agent["tier"]
        plan_rule = self._agent_plan_rule(role_id)
        allowed_tools = (
            list(plan_rule.get("allowed_state_changing_tools", []))
            if isinstance(plan_rule, dict)
            else []
        )
        allowed_tools = (
            allowed_tools
            if isinstance(allowed_tools, list)
            else []
        )
        if tier in ("tier1_supervisor", "tier2_coordinator"):
            allowed_tools = []

        ttl = int(self.payload["security_plan"].get("max_token_ttl_minutes", 30))
        ttl = max(1, min(ttl, 60))
        now = datetime.now(timezone.utc)
        expires = now + timedelta(minutes=ttl)

        cert_subject = x509.Name(
            [
                x509.NameAttribute(NameOID.COMMON_NAME, f"{role_id}:{run_uuid[:8]}"),
                x509.NameAttribute(NameOID.ORGANIZATIONAL_UNIT_NAME, tier),
            ]
        )
        cert = (
            x509.CertificateBuilder()
            .subject_name(cert_subject)
            .issuer_name(self._local_ca_cert.subject)
            .public_key(agent_public_key)
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(seconds=30))
            .not_valid_after(expires)
            .add_extension(
                x509.SubjectAlternativeName([x509.UniformResourceIdentifier(unique_id)]),
                critical=False,
            )
            .add_extension(
                x509.BasicConstraints(ca=False, path_length=None),
                critical=True,
            )
            .sign(self._local_ca_private_key, None)
        )
        cert_pem = cert.public_bytes(serialization.Encoding.PEM).decode("ascii")

        token_payload = {
            "agent_id": unique_id,
            "role_id": role_id,
            "tier": tier,
            "branch_id": branch_id,
            "generation_counter": generation,
            "allowed_tools": sorted(set(allowed_tools)),
            "public_key_fingerprint": public_key_fingerprint,
            "expires_at": expires.isoformat(),
        }
        token_payload["nonce"] = secrets.token_hex(16)
        token_signature = self._local_ca_private_key.sign(canonical_json(token_payload))
        token = {
            "payload": token_payload,
            "signature": base64.b64encode(token_signature).decode("ascii"),
            "token_id": hashlib.sha256(canonical_json(token_payload)).hexdigest(),
        }

        record = {
            "unique_id": unique_id,
            "agent_id": unique_id,
            "role_id": role_id,
            "tier": tier,
            "risk_level": blueprint_agent.get("risk_level", "low"),
            "branch_id": branch_id,
            "generation_counter": generation,
            "allowed_tools": sorted(set(allowed_tools)),
            "public_key_fingerprint": public_key_fingerprint,
            "expires_at": expires.isoformat(),
            "token": token,
            "certificate_pem": cert_pem,
        }
        self._spawns[unique_id] = record
        self.memory_broker.register_agent_public_key(unique_id, agent_public_key)
        self._append_audit(
            "spawn",
            {
                "agent_id": unique_id,
                "role_id": role_id,
                "tier": tier,
                "branch_id": branch_id,
                "generation_counter": generation,
            },
        )
        return record

    @staticmethod
    def _token_id(token: dict[str, Any] | str) -> str | None:
        if isinstance(token, str):
            return token
        if isinstance(token, dict):
            token_id = token.get("token_id")
            if isinstance(token_id, str):
                return token_id
        return None

    def authorize_tool_call(
        self,
        unique_id: str,
        token: dict[str, Any] | str,
        tool_name: str,
    ) -> bool:
        record = self._spawns.get(unique_id)
        if record is None:
            self._append_audit(
                "deny",
                {"agent_id": unique_id, "tool_name": tool_name, "reason": "unknown_agent"},
            )
            return False
        if unique_id in self._killed:
            self._append_audit(
                "deny",
                {"agent_id": unique_id, "tool_name": tool_name, "reason": "agent_killed"},
            )
            return False

        supplied_token_id = self._token_id(token)
        stored_token = record["token"]
        if supplied_token_id != stored_token["token_id"]:
            self._append_audit(
                "deny",
                {"agent_id": unique_id, "tool_name": tool_name, "reason": "token_mismatch"},
            )
            return False

        try:
            expires = datetime.fromisoformat(record["expires_at"])
            if expires.tzinfo is None:
                expires = expires.replace(tzinfo=timezone.utc)
            if datetime.now(timezone.utc) >= expires:
                self._append_audit(
                    "deny",
                    {"agent_id": unique_id, "tool_name": tool_name, "reason": "token_expired"},
                )
                return False
        except (TypeError, ValueError):
            self._append_audit(
                "deny",
                {"agent_id": unique_id, "tool_name": tool_name, "reason": "invalid_expiry"},
            )
            return False

        if self._branch_generations.get(record["branch_id"], 0) != record["generation_counter"]:
            self._append_audit(
                "deny",
                {"agent_id": unique_id, "tool_name": tool_name, "reason": "branch_revoked"},
            )
            return False

        if record["tier"] in ("tier1_supervisor", "tier2_coordinator"):
            self._append_audit(
                "deny",
                {"agent_id": unique_id, "tool_name": tool_name, "reason": "delegation_only_tier"},
            )
            return False

        if tool_name not in record["allowed_tools"]:
            self._append_audit(
                "deny",
                {"agent_id": unique_id, "tool_name": tool_name, "reason": "tool_not_allowed"},
            )
            return False

        self._append_audit(
            "allow",
            {"agent_id": unique_id, "tool_name": tool_name, "tier": record["tier"]},
        )
        return True

    def kill_agent(self, unique_id: str) -> bool:
        if unique_id not in self._spawns:
            self._append_audit("deny_kill", {"agent_id": unique_id, "reason": "unknown_agent"})
            return False
        self._killed.add(unique_id)
        self._append_audit("kill", {"agent_id": unique_id})
        return True

    def revoke_branch(self, branch_id: str) -> int:
        new_generation = self._branch_generations.get(branch_id, 0) + 1
        self._branch_generations[branch_id] = new_generation
        self._append_audit(
            "revoke_branch",
            {"branch_id": branch_id, "generation_counter": new_generation},
        )
        return new_generation


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify and initialize the local client security engine")
    args = parser.parse_args()
    del args
    try:
        engine = ClientSecurityEngine()
        print("Client Security Engine boot: VERIFIED")
        print(f"Package: {engine.package_path}")
        print(f"Public verification key: {engine.public_key_path}")
        print("Local CA: generated in memory (private key not persisted)")
        print(f"Audit chain valid: {engine.verify_audit_chain()}")
        return 0
    except RuntimeError as exc:
        print(f"Client boot denied: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

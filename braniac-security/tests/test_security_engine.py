from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from client_side.client_security_engine import ClientSecurityEngine
from our_side.security_composer import build_dry_run_plan
from our_side.sign_package import sign_package
from our_side.tool_catalog import MANDATORY_TOOL_IDS
from our_side.validator import validate_security_plan


ROOT = Path(__file__).resolve().parents[1]
BLUEPRINT_PATH = ROOT / "samples" / "sample_blueprint.json"
PACKAGE_PATH = ROOT / "handoff" / "signed_deployment_package.json"
PUBLIC_KEY_PATH = ROOT / "handoff" / "our_public_key.pem"


@pytest.fixture
def blueprint() -> dict:
    return json.loads(BLUEPRINT_PATH.read_text(encoding="utf-8"))


@pytest.fixture
def valid_plan(blueprint: dict):
    plan = build_dry_run_plan(blueprint)
    valid, errors, parsed = validate_security_plan(blueprint, plan)
    assert valid, errors
    assert parsed is not None
    return parsed


@pytest.fixture
def signed_fixture(tmp_path: Path, blueprint: dict, valid_plan):
    package, _, _ = sign_package(blueprint, valid_plan.model_dump(mode="json"))
    return package, PACKAGE_PATH, PUBLIC_KEY_PATH


def agent_public_key_pem() -> str:
    private_key = Ed25519PrivateKey.generate()
    return private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("ascii")


def test_validator_rejects_missing_mandatory_tools(blueprint: dict, valid_plan):
    raw = valid_plan.model_dump(mode="json")
    raw["selected_tools"] = [
        tool_id
        for tool_id in raw["selected_tools"]
        if tool_id != "action_gateway"
    ]
    valid, errors, parsed = validate_security_plan(blueprint, raw)
    assert not valid
    assert parsed is None
    assert any("Missing mandatory security tools" in error for error in errors)


def test_validator_rejects_hallucinated_tool(blueprint: dict, valid_plan):
    raw = valid_plan.model_dump(mode="json")
    raw["selected_tools"].append("hallucinated_tool")
    valid, errors, parsed = validate_security_plan(blueprint, raw)
    assert not valid
    assert parsed is None
    assert any("Unknown/hallucinated" in error for error in errors)


def test_validator_rejects_tier2_write_tools(blueprint: dict, valid_plan):
    raw = valid_plan.model_dump(mode="json")
    for rule in raw["agent_rules"]:
        if rule["agent_id"] == "academic_advisor":
            rule["allowed_state_changing_tools"] = ["commit_enrollment"]
            break
    valid, errors, parsed = validate_security_plan(blueprint, raw)
    assert not valid
    assert parsed is None
    assert any("Delegation-only tier2_coordinator" in error for error in errors)


def test_all_mandatory_tools_are_in_dry_run(valid_plan):
    selected = set(valid_plan.selected_tools)
    assert set(MANDATORY_TOOL_IDS).issubset(selected)


def test_client_refuses_tampered_package(tmp_path: Path, signed_fixture):
    _, _, public_source = signed_fixture

    package_copy = tmp_path / "signed_deployment_package.json"
    public_copy = tmp_path / "our_public_key.pem"
    shutil.copyfile(PACKAGE_PATH, package_copy)
    shutil.copyfile(public_source, public_copy)

    text = package_copy.read_text(encoding="utf-8")
    old = '"package_version": "1.0"'
    assert old in text
    package_copy.write_text(text.replace(old, '"package_version": "1.1"', 1), encoding="utf-8")

    with pytest.raises(RuntimeError, match="signature verification failed"):
        ClientSecurityEngine(package_copy, public_copy)


def test_client_refuses_unlisted_role(signed_fixture):
    _, package_path, public_path = signed_fixture
    engine = ClientSecurityEngine(package_path, public_path)
    with pytest.raises(RuntimeError, match="not present"):
        engine.spawn_agent_credentials("unknown_role", agent_public_key_pem())


def test_worker_tool_allowed_and_unlisted_blocked(signed_fixture):
    _, package_path, public_path = signed_fixture
    engine = ClientSecurityEngine(package_path, public_path)
    worker = engine.spawn_agent_credentials(
        "registrar_executor",
        agent_public_key_pem(),
        parent_branch_id="registrar-branch",
    )
    assert engine.authorize_tool_call(
        worker["unique_id"], worker["token"], "commit_enrollment"
    )
    assert not engine.authorize_tool_call(
        worker["unique_id"], worker["token"], "delete_everything"
    )


def test_tier2_coordinator_tool_blocked(signed_fixture):
    _, package_path, public_path = signed_fixture
    engine = ClientSecurityEngine(package_path, public_path)
    coordinator = engine.spawn_agent_credentials(
        "academic_advisor",
        agent_public_key_pem(),
        parent_branch_id="academic-branch",
    )
    assert not engine.authorize_tool_call(
        coordinator["unique_id"], coordinator["token"], "commit_enrollment"
    )


def test_kill_agent_immediately_blocks_tools(signed_fixture):
    _, package_path, public_path = signed_fixture
    engine = ClientSecurityEngine(package_path, public_path)
    worker = engine.spawn_agent_credentials(
        "registrar_executor",
        agent_public_key_pem(),
    )
    assert engine.kill_agent(worker["unique_id"])
    assert not engine.authorize_tool_call(
        worker["unique_id"], worker["token"], "commit_enrollment"
    )


def test_revoke_branch_immediately_blocks_tools(signed_fixture):
    _, package_path, public_path = signed_fixture
    engine = ClientSecurityEngine(package_path, public_path)
    worker = engine.spawn_agent_credentials(
        "registrar_executor",
        agent_public_key_pem(),
        parent_branch_id="shared-branch",
    )
    engine.revoke_branch("shared-branch")
    assert not engine.authorize_tool_call(
        worker["unique_id"], worker["token"], "commit_enrollment"
    )


def test_audit_chain_verification(signed_fixture):
    _, package_path, public_path = signed_fixture
    engine = ClientSecurityEngine(package_path, public_path)
    worker = engine.spawn_agent_credentials(
        "student_assistant",
        agent_public_key_pem(),
    )
    assert engine.verify_audit_chain()
    engine.audit_log[-1]["event"]["event"]["role_id"] = "modified"
    assert not engine.verify_audit_chain()

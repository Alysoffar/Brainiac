"""Offline test isolation for signed deployment packages."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from our_side.security_composer import build_dry_run_plan
from our_side.sign_package import sign_package
from our_side.validator import validate_security_plan


ROOT = Path(__file__).resolve().parents[1]
SAMPLE_BLUEPRINT = ROOT / "samples" / "sample_blueprint.json"


@pytest.fixture(scope="session", autouse=True)
def restore_sample_signed_package():
    blueprint = json.loads(SAMPLE_BLUEPRINT.read_text(encoding="utf-8"))
    plan = build_dry_run_plan(blueprint)
    valid, errors, parsed = validate_security_plan(blueprint, plan)
    if not valid or parsed is None:
        pytest.fail("Sample security plan is invalid: " + "; ".join(errors))
    sign_package(blueprint, parsed.model_dump(mode="json"))
    yield

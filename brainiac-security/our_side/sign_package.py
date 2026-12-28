"""Create the one-way Ed25519 signed deployment package handoff."""

from __future__ import annotations

import argparse
import base64
import json
import sys
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

HERE = Path(__file__).resolve().parent
SECURITY_ROOT = HERE.parent
HANDOFF_DIR = SECURITY_ROOT / "handoff"

PRIVATE_KEY_PATH = HERE / "our_private_key.pem"
PUBLIC_KEY_PATH = HANDOFF_DIR / "our_public_key.pem"
PACKAGE_PATH = HANDOFF_DIR / "signed_deployment_package.json"


def canonical_json(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")


def load_or_create_private_key() -> Ed25519PrivateKey:
    if PRIVATE_KEY_PATH.exists():
        loaded = serialization.load_pem_private_key(
            PRIVATE_KEY_PATH.read_bytes(),
            password=None,
        )
        if not isinstance(loaded, Ed25519PrivateKey):
            raise RuntimeError("our_private_key.pem does not contain Ed25519 private key")
        return loaded

    key = Ed25519PrivateKey.generate()
    PRIVATE_KEY_PATH.write_bytes(
        key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    return key


def sign_package(
    blueprint: dict[str, Any],
    security_plan: dict[str, Any],
) -> tuple[dict[str, Any], Path, Path]:
    private_key = load_or_create_private_key()
    public_key = private_key.public_key()

    HANDOFF_DIR.mkdir(parents=True, exist_ok=True)
    PUBLIC_KEY_PATH.write_bytes(
        public_key.public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
    )

    payload = {
        "package_version": "1.0",
        "blueprint": blueprint,
        "security_plan": security_plan,
    }
    signature = private_key.sign(canonical_json(payload))
    package = {
        "payload": payload,
        "signature": base64.b64encode(signature).decode("ascii"),
        "algorithm": "Ed25519",
        "signed_by": "Trusted-Brainiac-Our-Side",
    }
    PACKAGE_PATH.write_text(json.dumps(package, indent=2), encoding="utf-8")
    return package, PACKAGE_PATH, PUBLIC_KEY_PATH


def main() -> int:
    parser = argparse.ArgumentParser(description="Sign a validated Trusted Brainiac package")
    parser.add_argument(
        "--blueprint",
        type=Path,
        default=SECURITY_ROOT / "samples" / "sample_blueprint.json",
    )
    parser.add_argument(
        "--plan",
        type=Path,
        default=HERE / "generated_security_plan.json",
    )
    args = parser.parse_args()

    try:
        blueprint = json.loads(args.blueprint.read_text(encoding="utf-8"))
        plan = json.loads(args.plan.read_text(encoding="utf-8"))
        package, package_path, public_path = sign_package(blueprint, plan)
        print(f"Signed package: {package_path}")
        print(f"Public key:     {public_path}")
        print(f"Algorithm:      {package['algorithm']}")
        print("Private key:    our_side/our_private_key.pem")
        return 0
    except (OSError, json.JSONDecodeError, RuntimeError, ValueError) as exc:
        print(f"Package signing failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

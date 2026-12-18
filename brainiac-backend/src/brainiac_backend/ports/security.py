"""Pluggable security ports for skipped yellow blocks."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from brainiac_backend.domain.models.manifest import AgentTopologyManifest


@dataclass(frozen=True)
class SignedManifest:
    manifest: AgentTopologyManifest
    signature: str
    signed_by: str


class ManifestValidatorPort(Protocol):
    """Seam for the non-LLM Deterministic Validator (yellow block)."""

    def validate(self, manifest: AgentTopologyManifest) -> AgentTopologyManifest: ...


class ManifestSignerPort(Protocol):
    """Seam for Human Sign-off + JWS Signing Service (yellow block)."""

    def sign(self, manifest: AgentTopologyManifest) -> SignedManifest: ...
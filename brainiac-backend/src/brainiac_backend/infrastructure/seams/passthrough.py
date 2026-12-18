"""Development no-op validator and signer."""
from __future__ import annotations

from brainiac_backend.domain.models.manifest import AgentTopologyManifest
from brainiac_backend.ports.security import SignedManifest


class PassThroughValidator:
    def validate(self, manifest: AgentTopologyManifest) -> AgentTopologyManifest:
        return manifest


class PassThroughSigner:
    def sign(self, manifest: AgentTopologyManifest) -> SignedManifest:
        return SignedManifest(
            manifest=manifest,
            signature="UNSIGNED_DEV_MODE",
            signed_by="local_dev_passthrough",
        )
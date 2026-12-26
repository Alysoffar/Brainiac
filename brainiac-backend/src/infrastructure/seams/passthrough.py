"""Development no-op validator and signer."""
from __future__ import annotations

from ...domain.models.manifest import AgentTopologyManifest
from ...ports.security import SignedManifest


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
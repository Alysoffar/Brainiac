from __future__ import annotations

from dataclasses import dataclass

from brainiac_backend.application.bootstrapper import ColdStartBootstrapper
from brainiac_backend.application.design_orchestrator import DesignOrchestrator
from brainiac_backend.application.pipeline import CompilationPipeline
from brainiac_backend.config import BackendSettings
from brainiac_backend.domain.services.comparator import BlueprintComparator
from brainiac_backend.infrastructure.blueprints.json_registry import JsonFileBlueprintRegistry
from brainiac_backend.infrastructure.llm.groq_adapter import GroqStructuredLLMAdapter
from brainiac_backend.infrastructure.seams.passthrough import (
    PassThroughSigner,
    PassThroughValidator,
)
from brainiac_backend.infrastructure.storage.json_store import JsonFileArtifactStore


@dataclass(frozen=True)
class AppContainer:
    settings: BackendSettings
    orchestrator: DesignOrchestrator
    bootstrapper: ColdStartBootstrapper
    store: JsonFileArtifactStore
    pipeline: CompilationPipeline


def build_container(settings: BackendSettings | None = None) -> AppContainer:
    cfg = settings or BackendSettings()
    registry = JsonFileBlueprintRegistry(cfg.blueprints_dir)
    store = JsonFileArtifactStore(cfg.artifacts_dir)
    llm = GroqStructuredLLMAdapter(
        fast_model=cfg.groq_fast_model,
        fallback_model=cfg.groq_fallback_model,
        api_key=cfg.groq_api_key or None,
    )
    bootstrapper = ColdStartBootstrapper()

    orchestrator = DesignOrchestrator(
        blueprint_registry=registry,
        comparator=BlueprintComparator(),
        llm=llm,
        validator=PassThroughValidator(),
        signer=PassThroughSigner(),
        artifact_store=store,
    )
    pipeline = CompilationPipeline(
        orchestrator=orchestrator,
        bootstrapper=bootstrapper,
        store=store,
    )
    return AppContainer(
        settings=cfg,
        orchestrator=orchestrator,
        bootstrapper=bootstrapper,
        store=store,
        pipeline=pipeline,
    )

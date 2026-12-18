"""End-to-end Zone 4 compilation + bootstrapping + persistence pipeline with telemetry."""
from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

from brainiac_backend.application.bootstrapper import BootstrappedRuntime, ColdStartBootstrapper
from brainiac_backend.application.design_orchestrator import DesignOrchestrator
from brainiac_backend.domain.models.telemetry import PipelineMetrics
from brainiac_backend.domain.models.unified_ir import UnifiedIR
from brainiac_backend.ports.security import SignedManifest
from brainiac_backend.ports.storage import ArtifactStorePort


@dataclass(frozen=True)
class CompilationResult:
    """Complete output of a Zone 4 compile + bootstrap + persist invocation."""

    signed_manifest: SignedManifest
    runtime: BootstrappedRuntime
    manifest_path: Path
    runtime_path: Path
    metrics: PipelineMetrics


class CompilationPipeline:
    """Coordinates DesignOrchestrator, ColdStartBootstrapper, and ArtifactStorePort with timing."""

    def __init__(
        self,
        *,
        orchestrator: DesignOrchestrator,
        bootstrapper: ColdStartBootstrapper,
        store: ArtifactStorePort,
    ) -> None:
        self._orchestrator = orchestrator
        self._bootstrapper = bootstrapper
        self._store = store

    def run(self, ir: UnifiedIR, *, use_cache: bool = True) -> CompilationResult:
        t_start = time.perf_counter()

        signed, orch_timing = self._orchestrator.execute_with_metrics(ir, use_cache=use_cache)

        t_boot = time.perf_counter()
        runtime = self._bootstrapper.bootstrap(signed)
        bootstrap_ms = (time.perf_counter() - t_boot) * 1000.0

        t_io = time.perf_counter()
        manifest_path = self._store.save_manifest(signed)
        runtime_path = self._store.save_runtime(runtime)
        disk_io_ms = (time.perf_counter() - t_io) * 1000.0

        total_ms = (time.perf_counter() - t_start) * 1000.0

        metrics = PipelineMetrics(
            ir_hash_ms=round(orch_timing.ir_hash_ms, 3),
            blueprint_diff_ms=round(orch_timing.blueprint_diff_ms, 3),
            cache_lookup_ms=round(orch_timing.cache_lookup_ms, 3),
            llm_synthesis_ms=round(orch_timing.llm_synthesis_ms, 3),
            bootstrap_ms=round(bootstrap_ms, 3),
            disk_io_ms=round(disk_io_ms, 3),
            total_ms=round(total_ms, 3),
            cache_hit=orch_timing.cache_hit,
            model_used=orch_timing.model_used,
            retry_count=orch_timing.retry_count,
        )
        return CompilationResult(
            signed_manifest=signed,
            runtime=runtime,
            manifest_path=manifest_path,
            runtime_path=runtime_path,
            metrics=metrics,
        )

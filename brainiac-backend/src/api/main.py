from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from ..application.bootstrapper import BootstrappedRuntime
from ..application.design_orchestrator import TopologyCompilationError
from ..container import AppContainer, build_container
from ..domain.models.manifest import AgentTopologyManifest
from ..domain.models.telemetry import PipelineMetrics
from ..domain.models.unified_ir import UnifiedIR

_container: AppContainer | None = None


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    global _container
    _container = build_container()
    yield


app = FastAPI(title="Trusted Brainiac — Zone 4 Back-End", version="0.1.0", lifespan=lifespan)


class CompileResponse(BaseModel):
    manifest_path: str
    runtime_path: str
    signature: str
    manifest: AgentTopologyManifest
    runtime: BootstrappedRuntime
    metrics: PipelineMetrics


class DeleteCompilationRequest(BaseModel):
    organization_name: str = Field(min_length=1)
    cache_key: str = Field(pattern=r"^[a-f0-9]{64}$")


class DeleteCompilationResponse(BaseModel):
    manifest_deleted: bool
    runtime_deleted: bool


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/v1/compile", response_model=CompileResponse)
def compile_organization(ir: UnifiedIR, no_cache: bool = False) -> CompileResponse:
    if _container is None:
        raise HTTPException(status_code=503, detail="Container not initialized.")

    try:
        result = _container.pipeline.run(ir, use_cache=not no_cache)
    except LookupError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except TopologyCompilationError as exc:
        raise HTTPException(
            status_code=502,
            detail={"message": "Design agent produced no valid topology.", "errors": exc.errors},
        ) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return CompileResponse(
        manifest_path=str(result.manifest_path),
        runtime_path=str(result.runtime_path),
        signature=result.signed_manifest.signature,
        manifest=result.signed_manifest.manifest,
        runtime=result.runtime,
        metrics=result.metrics,
    )


@app.delete("/v1/compilation", response_model=DeleteCompilationResponse)
def delete_compilation(request: DeleteCompilationRequest) -> DeleteCompilationResponse:
    if _container is None:
        raise HTTPException(status_code=503, detail="Container not initialized.")

    try:
        manifest_deleted, runtime_deleted = _container.store.delete_compilation(
            request.organization_name,
            request.cache_key,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return DeleteCompilationResponse(
        manifest_deleted=manifest_deleted,
        runtime_deleted=runtime_deleted,
    )

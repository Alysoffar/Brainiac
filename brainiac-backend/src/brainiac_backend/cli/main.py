from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from brainiac_backend.container import build_container
from brainiac_backend.domain.models.telemetry import PipelineMetrics
from brainiac_backend.domain.models.unified_ir import UnifiedIR

app = typer.Typer(help="Trusted Brainiac Zone 4 CLI", no_args_is_help=True)


@app.callback()
def main() -> None:
    """Trusted Brainiac Zone 4 CLI."""
    # Explicit callback keeps `compile` as a named subcommand.


def _format_timing(metrics: PipelineMetrics) -> str:
    mode = "HIT" if metrics.cache_hit else "MISS"
    stages = (
        f"hash={metrics.ir_hash_ms:.2f}ms | "
        f"diff={metrics.blueprint_diff_ms:.2f}ms | "
        f"cache={metrics.cache_lookup_ms:.2f}ms ({mode}) | "
        f"llm={metrics.llm_synthesis_ms:.2f}ms | "
        f"bootstrap={metrics.bootstrap_ms:.2f}ms | "
        f"io={metrics.disk_io_ms:.2f}ms | "
        f"total={metrics.total_ms:.2f}ms"
    )
    meta = f"model={metrics.model_used} | retries={metrics.retry_count}"
    return f"Telemetry:      {stages}\nExecution:      {meta}"


@app.command()
def compile(
    ir_file: Annotated[Path, typer.Argument(exists=True, readable=True, dir_okay=False)],
    no_cache: Annotated[
        bool,
        typer.Option("--no-cache", help="Bypass cached manifests to benchmark a cold run."),
    ] = False,
) -> None:
    """Compile a UnifiedIR JSON into a SignedManifest and BootstrappedRuntime."""
    ir = UnifiedIR.model_validate_json(ir_file.read_text(encoding="utf-8"))
    container = build_container()

    result = container.pipeline.run(ir, use_cache=not no_cache)

    typer.echo(f"Manifest saved: {result.manifest_path}")
    typer.echo(f"Runtime saved:  {result.runtime_path}")
    typer.echo(
        f"Agents spawned: {len(result.runtime.agents_by_id)} | "
        f"Holons: {len(result.runtime.holons_by_id)}"
    )
    typer.echo(_format_timing(result.metrics))

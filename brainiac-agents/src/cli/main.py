"""Pure agent instantiation CLI: `brainiac-agents spawn`."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Annotated

import typer

from brainiac_agents.application.agents import CoordinatorAgent, WorkerAgent
from brainiac_agents.application.factory import AgentFactory, SpawnedAgentPool
from brainiac_agents.domain.exceptions import BrainiacAgentError
from brainiac_agents.domain.models import ToolDefinition
from brainiac_agents.infrastructure.ir_tool_registry import IRToolRegistry
from brainiac_agents.infrastructure.json_contract_loader import JsonContractLoader
from brainiac_agents.infrastructure.snapshot_exporter import JsonSnapshotExporter

app = typer.Typer(
    help="Trusted Brainiac — Pure zero-LLM agent instantiation from Zone 4 contracts.",
    no_args_is_help=True,
)


@app.callback()
def main() -> None:
    """Trusted Brainiac pure agent instantiation CLI."""
    # Explicit callback preserves `spawn` as a named subcommand.


def _format_tool(tool: ToolDefinition) -> str:
    if not tool.parameters:
        return f"{tool.tool_id}()->{tool.returns}"
    params = ", ".join(f"{p.name}:{p.param_type}" for p in tool.parameters)
    return f"{tool.tool_id}({params})->{tool.returns}"


def _render_table(pool: SpawnedAgentPool) -> str:
    header = (
        f"Organization: {pool.organization_name} "
        f"(signature: {pool.manifest_signature})\n"
    )
    col_header = (
        f"{'AGENT_ID':<26} {'INSTANCE':<10} {'TIER':<20} {'STATUS':<8} "
        f"CAPABILITIES (DELEGATES_TO / BOUND_TOOLS)"
    )
    divider = "-" * 110
    rows: list[str] = [header, col_header, divider]

    for agent in pool.all_agents():
        short_uuid = agent.instance_id.split("-", 1)[0]
        if isinstance(agent, CoordinatorAgent):
            caps = f"delegates_to=[{', '.join(agent.delegates_to)}]"
        elif isinstance(agent, WorkerAgent):
            formatted_tools = ", ".join(_format_tool(t) for t in agent.bound_tools.values())
            caps = f"bound_tools=[{formatted_tools}]"
        else:
            caps = ""
        rows.append(
            f"{agent.agent_id:<26} {short_uuid:<10} {agent.spec.tier.value:<20} "
            f"{agent.status.value:<8} {caps}"
        )

    m = pool.metrics
    rows.append(divider)
    rows.append(
        f"Summary:   agents={m.agent_count} "
        f"(coordinators={m.coordinator_count}, workers={m.worker_count}) | "
        f"tools_bound={m.total_tools_bound}"
    )
    rows.append(
        f"Telemetry: load_ms={m.load_ms:.3f}ms | "
        f"spawn_ms={m.spawn_ms:.3f}ms | "
        f"total_ms={m.total_ms:.3f}ms"
    )
    return "\n".join(rows)


@app.command()
def spawn(
    runtime_json: Annotated[
        Path,
        typer.Argument(
            exists=True,
            readable=True,
            dir_okay=False,
            help="Path to Zone 4 bootstrapped_runtime.json.",
        ),
    ],
    ir: Annotated[
        Path | None,
        typer.Option(
            "--ir",
            exists=True,
            readable=True,
            dir_okay=False,
            help="Optional UnifiedIR JSON file to populate typed ToolDefinitions.",
        ),
    ] = None,
    strict: Annotated[
        bool,
        typer.Option(
            "--strict",
            help="Fail with ToolNotFoundError if any bound tool is missing from the IR.",
        ),
    ] = False,
    export: Annotated[
        Path | None,
        typer.Option(
            "--export",
            dir_okay=False,
            help="Optional path to write a serialized spawned_snapshot.json file.",
        ),
    ] = None,
) -> None:
    """Ingest bootstrapped_runtime.json and instantiate a verified SpawnedAgentPool."""
    try:
        t_load = time.perf_counter()
        contract = JsonContractLoader().load(runtime_json)
        tool_registry = (
            IRToolRegistry.from_ir_file(ir, strict=strict)
            if ir is not None
            else IRToolRegistry(strict=strict)
        )
        load_ms = (time.perf_counter() - t_load) * 1000.0

        pool = AgentFactory(tool_registry).spawn(contract, load_ms=load_ms)
        exported_path = (
            JsonSnapshotExporter().export(
                pool,
                output_path=export,
                source_runtime_path=runtime_json,
            )
            if export is not None
            else None
        )
    except BrainiacAgentError as exc:
        typer.secho(f"Error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc

    typer.echo(_render_table(pool))
    if exported_path is not None:
        typer.echo(f"Exported:  {exported_path}")

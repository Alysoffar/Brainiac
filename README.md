# Brainiac

Brainiac is an experimental platform for turning business operations and system
models into structured agent topologies. It connects domain inputs, an AI-backed
backend, agent contracts, and visual inspection tools in one development
workflow.

## How it works

```mermaid
flowchart LR
    UML["PlantUML model<br/>(.puml)"] --> Parser["Brainiac Parser"]
    Ops["Business operations<br/>JSON"] --> Parser
    Parser --> IR["Unified IR"]
    IR --> Backend["Backend API"]
    Blueprint["Industry domain<br/>blueprint"] --> Backend
    Groq["Groq API"] --> Backend
    Backend --> Manifest["Agent Manifest"]
    Manifest --> Agents["Agent Factory"]
    Manifest --> Visualizer["3D + 2D Visualizer"]
    Backend -. "WIP security handoff" .-> Security["Security tools<br/>Policy + signing"]
    Security -. "WIP signed package" .-> Agents

    classDef source fill:#eef6ff,stroke:#4a86e8,color:#1f2937
    classDef service fill:#effaf3,stroke:#2e8b57,color:#1f2937
    classDef contract fill:#fff7e6,stroke:#d69e2e,color:#1f2937
    classDef wip fill:#fff1f2,stroke:#d14,color:#1f2937,stroke-dasharray:5 5

    class UML,Ops,Blueprint,Groq source
    class Parser,Backend,Agents,Visualizer service
    class IR,Manifest contract
    class Security wip
```

Solid arrows show the main data flow; dashed arrows mark the security handoff
that is still under development.

1. **Parser** reads PlantUML and business operations JSON and produces a
   Unified Intermediate Representation (Unified IR).
2. **Backend** combines the Unified IR with an industry blueprint and uses a
   Groq-backed orchestration flow to produce an agent manifest.
3. **Agents** consume and validate agent contracts, register tools, and
   instantiate an agent pool.
4. **Visualizer** presents the architecture as an interactive 3D solar-system
   view and a 2D blueprint. It can load supported source files and runtime
   artifacts.
5. **Security** contains work-in-progress package signing, policy composition,
   and runtime guardrails. It is not yet a production security boundary.

## Repository modules

| Path | Purpose |
| --- | --- |
| `brainiac-parser/` | Parses UML and business JSON into Unified IR |
| `brainiac-backend/` | FastAPI service, blueprint handling, and manifest orchestration |
| `brainiac-agents/` | Contract-driven agent factory and tool registry |
| `brainiac-visualizer/` | Browser-based 3D and 2D architecture visualization |
| `brainiac-security/` | Work-in-progress security composition and handoff tooling |
| `brainiac-scripts/` | Local development pipeline scripts |
| `shared_artifacts/` | Intended shared location for generated artifacts |

## Quick start

### Requirements

- Docker Desktop with Docker Compose
- A Groq API key for backend generation

### Configure the backend

Copy the example environment file:

```powershell
Copy-Item .\brainiac-backend\.env.example .\brainiac-backend\.env
```

Set `BRAINIAC_GROQ_API_KEY` in `brainiac-backend/.env`. Keep this file local:
do not commit it or paste the key into logs, issues, or chat.

### Start Brainiac

From the repository root, run:

```powershell
docker compose up --build
```

Open the visualizer at [http://localhost:8080](http://localhost:8080). The
backend API is available at [http://localhost:8000](http://localhost:8000).

To run the containers in the background instead:

```powershell
docker compose up --build -d
docker compose logs -f
```

Stop the stack with `Ctrl+C` when attached to `docker compose up`, or run
`docker compose down` from another terminal.

## Contracts and artifacts

Brainiac uses separate JSON formats for parser input, Unified IR, domain
blueprints, and agent manifests/security handoffs. Read
[CONTRACTS.md](./CONTRACTS.md) before changing any of these formats; update
their producers and consumers together.

Compose mounts the repository's `shared_artifacts/` directory into the backend
and visualizer containers. After a successful visualizer import and compile,
the visualizer saves `<company>_unified_ir.json`,
`<company>_agent_blueprint.json` (manifest and signature), and
`<company>_runtime.json` under a unique, company-named
`shared_artifacts/imports/` subdirectory. Starting the containers alone does
not populate that directory.

## Development and tests

Python 3.11 or newer is used by the Python modules. Module-specific test
commands, the local pipeline instructions, architecture boundaries, and CI
guidance are in [CONTRIBUTING.md](./CONTRIBUTING.md).

The security module is under active development. See
[brainiac-security/sec-guide.md](./brainiac-security/sec-guide.md) for its
current guidance.

## Current status

Brainiac is a development project, not a production-ready agent deployment
platform. The security module is WIP, and some cross-module artifact
integration remains incomplete. Contributions should preserve the JSON
contracts and module boundaries described in the project documentation.

# Brainiac — Contributor & AI Agent Guide

This document defines the architecture, integration contracts, and development workflow for **Brainiac**. Follow these rules strictly so every change integrates cleanly into the full system cycle.

---

## 1. System Architecture & Data Flow

Brainiac is a monorepo with 5 modules connected in a linear pipeline:

```text
[PlantUML (.puml) + Ops JSON]
        │
        ▼
1. brainiac-parser        (Custom UML lexer/parser + JSON normalizer -> Unified IR)
        │
        ▼
2. brainiac-backend       (Hexagonal FastAPI + Groq LLM orchestrator -> Agent Manifest)
        │
        ├──► 4. brainiac-visualizer   (3D Orbital & 2D Blueprint web frontend)
        │
        ▼  (Future: 5. brainiac-security Control Plane & Client Containment)
3. brainiac-agents        (Contract-driven agent factory + IR tool registry)
```

### Module Directory Map

| Module | Architecture / Stack | Role | CI Status |
| :--- | :--- | :--- | :--- |
| `brainiac-parser/` | Python (custom lexer/parser) | Compiles `.puml` + `*_ops.json` into Unified IR | Core |
| `brainiac-backend/` | Python, FastAPI, Ports & Adapters | Orchestrates Unified IR + blueprints into Agent Manifests | **Blocking** (`test-core`) |
| `brainiac-agents/` | Python, Ports & Adapters | Loads contracts, registers IR tools, instantiates agents | **Blocking** (`test-core`) |
| `brainiac-visualizer/` | Vanilla JS/HTML/CSS + `serve.py` | Renders 3D orbital & blueprint views of the system | **Blocking** (`test-core`) |
| `brainiac-security/` | Python (`our_side/` & `client_side/`) | Policy composition, package signing, runtime guardrails | **WIP / Non-blocking** |

> **Security Note (WIP):** `brainiac-security` is currently under active development. `brainiac-backend` uses `src/infrastructure/seams/passthrough.py` as a temporary seam. Do **not** hardcode security dependencies into core modules until the security contract is finalized.

---

## 2. Hard Rules for Humans & AI Agents

1. **Preserve Hexagonal Boundaries:** `brainiac-backend` and `brainiac-agents` use Ports & Adapters (`domain/`, `ports/`, `application/`, `infrastructure/`). Never import infrastructure adapters directly inside `domain/` or `application/`.
2. **Never Break Contracts Silently:** Before changing parser, blueprint, manifest, or security handoff formats, read [CONTRACTS.md](./CONTRACTS.md) for JSON contract rules and versioning. The handoffs between modules are:
   * `Unified IR` (`brainiac-parser` -> `brainiac-backend`)
   * `Agent Manifest` (`brainiac-backend` -> `brainiac-agents` & `brainiac-visualizer`)
   * `Signed Deployment Package` (`brainiac-security/our_side` -> `brainiac-security/client_side`)
   * If you add, rename, or remove a field in any of these JSON structures, you **must** update all affected consumers in the same PR and document the schema change in the PR description.
3. **No Hardcoded Local Paths:** All cross-module file exchanges during local/Docker runs must use the root `shared_artifacts/` directory.
4. **No Secrets in Git:** Never commit `.env` files or private keys. Copy `brainiac-backend/.env.example` to `brainiac-backend/.env` locally.

---

## 3. Git Workflow

* **Never push directly to `main`.**
* Always branch from the latest `main`:

  ```bash
  git checkout main
  git pull origin main
  git checkout -b feat/short-description   # Use feat/, fix/, or chore/
  ```
* Keep Pull Requests small and focused. Merge every 1–2 days to prevent integration drift.

---

## 4. Local Setup & Running as One Unit

### Prerequisites

* Python 3.11+
* Docker Desktop (with `docker compose`)
* Local `brainiac-backend/.env` copied from `brainiac-backend/.env.example`

### Start the Full Stack

From the repository root:

```bash
docker compose up --build
```

* Backend API: `http://localhost:8000`
* Visualizer: `http://localhost:8080`
* Shared volume: `./shared_artifacts`

---

## 5. Verification Checklist (Required Before Opening a PR)

A change is **not done** until all of the following pass locally:

### A. Module Unit Tests

```bash
# Backend
cd brainiac-backend && pip install -e . pytest && pytest tests/unit

# Agents
cd brainiac-agents && pip install -e . pytest && pytest tests/unit

# Visualizer
cd brainiac-visualizer && pip install pytest && pytest test_serve.py

# Security (WIP - run if you touched brainiac-security)
cd brainiac-security && pip install -r requirements.txt pytest && pytest tests/
```

### B. End-to-End System Cycle

From the repository root:

```bash
python brainiac-scripts/run_cycle.py
```

### C. Docker Boot Check

From the repository root:

```bash
docker compose up --build
```

Confirm both `backend` and `visualizer` start cleanly without crashes.

---

## 6. Pull Request & CI Gatekeeper

1. Push your branch and open a Pull Request targeting `main`.
2. Fill out the PR checklist (`.github/PULL_REQUEST_TEMPLATE.md`).
3. GitHub Actions (`.github/workflows/ci.yml`) will automatically run:
   * **`test-core` (Required):** Must be green before merging.
   * **`test-security-wip` (Advisory):** Runs security tests without blocking core merges while security is in progress.
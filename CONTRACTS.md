# Brainiac JSON Contracts

Brainiac uses 4 distinct JSON formats. Do not confuse them or edit a contract silently—update the owning Pydantic model, all downstream consumers, and this file in the same PR.

## Contract Map

1. Ops JSON (Parser Input)
   - Location: brainiac-parser/tests/fixtures/json/*_ops.json
   - Role: Raw domain operations paired with PlantUML (.puml).

2. Unified IR (Post-Parser Output -> Backend Input)
   - Example: brainiac-backend/hospital_enterprise_unified_ir.json
   - Source of truth: brainiac-parser/models/ir.py & brainiac-backend/src/domain/models/unified_ir.py
   - Note: Keep parser and backend IR models strictly aligned.

3. Domain Blueprint (Industry Template)
   - Location: brainiac-backend/blueprints/*.json
   - Source of truth: brainiac-backend/src/domain/models/domain_blueprint.py
   - Current schema version: 1.2.0

4. Agent Manifest & Security Package (Backend/Security Output -> Agents, Sim, Visualizer)
   - Example: brainiac-security/handoff/signed_deployment_package.json
   - Source of truth: brainiac-backend/src/domain/models/manifest.py & brainiac-agents/src/domain/contract.py

## Domain Blueprint Rules (v1.2.0)

Required top-level keys:
- blueprint_id (string, e.g. healthcare_v1)
- industry (lowercase/hyphenated string)
- domain_aliases (string array)
- version (semver string, currently 1.2.0)
- description (string)
- standard_roles[] -> role_id, name, department, description, standard_responsibilities[] (snake_case)
- standard_entities[] (PascalCase strings)
- standard_workflows[] -> workflow_id, name, participating_role_ids[], core_entities[], requires_consensus (bool)
- default_agents[] -> agent_id, role, mapped_blueprint_role_id (role_id or null), tier, specialty, description, allowed_tool_ids[] (Entity.camelCaseAction), delegates_to[]
- default_holons[] -> holon_id, holon_type, description, member_agent_ids[], max_artifact_tokens (int)

Allowed values observed in v1.2.0:
- tier: tier_1_coordinator | tier_2_coordinator | tier_3_worker
- specialty: memory_specialist | analytical_reasoner | null
- holon_type: sequential_dag | adversarial_triad (confirm exact member count rules in domain_blueprint.py / topology_rules.py)

Integrity rules:
- Every mapped_blueprint_role_id (if non-null) and participating_role_ids entry must exist in standard_roles[].role_id.
- Every delegates_to and member_agent_ids entry must exist in default_agents[].agent_id.
- Every core_entities entry must exist in standard_entities[].
- Avoid duplicating blueprint files across modules; point security/tests to the canonical file in brainiac-backend/blueprints/ or a shared fixture path.

## Versioning Rule
- Adding an optional field: bump minor version (1.2.0 -> 1.3.0).
- Renaming, removing, or making a field required: bump major version (1.2.0 -> 2.0.0) and update all consumers in the same PR.

"""Deterministic comparison of parsed organization structure and a domain blueprint."""
from __future__ import annotations

from brainiac_backend.domain.models.base import ImmutableModel
from brainiac_backend.domain.models.domain_blueprint import DomainBlueprint
from brainiac_backend.domain.models.unified_ir import UnifiedIR


class BlueprintDiff(ImmutableModel):
    """Result of comparing an organization's UnifiedIR against a general DomainBlueprint."""

    blueprint_id: str
    company_name: str
    matched_roles: tuple[str, ...]
    custom_roles: tuple[str, ...]          # Org-specific roles not in the general blueprint
    missing_standard_roles: tuple[str, ...]
    matched_entities: tuple[str, ...]
    custom_entities: tuple[str, ...]       # Org-specific entities (e.g., InsuranceClaim, Ward)
    matched_workflows: tuple[str, ...]
    custom_workflows: tuple[str, ...]      # Org-specific workflows (e.g., SettlePatientBilling)


class BlueprintComparator:
    """Deterministically maps an organization's UnifiedIR onto a predefined DomainBlueprint."""

    def compare(self, ir: UnifiedIR, blueprint: DomainBlueprint) -> BlueprintDiff:
        std_roles = {r.name.lower(): r.name for r in blueprint.standard_roles}
        ir_roles = {r.name.lower(): r.name for r in ir.business_ops.roles}

        std_entities = {e.lower(): e for e in blueprint.standard_entities}
        ir_entities = {
            e.name.lower(): e.name
            for e in ir.data_model.entities
            if e.kind in ("class", "abstract class")
        }

        std_workflows = {w.name.lower(): w.name for w in blueprint.standard_workflows}
        ir_workflows = {w.name.lower(): w.name for w in ir.business_ops.workflows}

        return BlueprintDiff(
            blueprint_id=blueprint.blueprint_id,
            company_name=ir.business_ops.company.name,
            matched_roles=tuple(sorted(ir_roles[k] for k in ir_roles.keys() & std_roles.keys())),
            custom_roles=tuple(sorted(ir_roles[k] for k in ir_roles.keys() - std_roles.keys())),
            missing_standard_roles=tuple(sorted(std_roles[k] for k in std_roles.keys() - ir_roles.keys())),
            matched_entities=tuple(sorted(ir_entities[k] for k in ir_entities.keys() & std_entities.keys())),
            custom_entities=tuple(sorted(ir_entities[k] for k in ir_entities.keys() - std_entities.keys())),
            matched_workflows=tuple(sorted(ir_workflows[k] for k in ir_workflows.keys() & std_workflows.keys())),
            custom_workflows=tuple(sorted(ir_workflows[k] for k in ir_workflows.keys() - std_workflows.keys())),
        )
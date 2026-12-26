"""Validated schema for normalized organization data produced by the parser."""
from __future__ import annotations

from pydantic import Field

from brainiac_backend.domain.models.base import ImmutableModel


class IRAttribute(ImmutableModel):
    name: str
    type: str
    visibility: str = "unspecified"
    sensitivity: str | None = None


class IRParam(ImmutableModel):
    name: str
    type: str


class IRMethod(ImmutableModel):
    name: str
    params: tuple[IRParam, ...] = ()
    returns: str
    visibility: str = "public"


class IREntity(ImmutableModel):
    id: str
    name: str
    kind: str
    attributes: tuple[IRAttribute, ...] = ()
    methods: tuple[IRMethod, ...] = ()


class IRRelationship(ImmutableModel):
    source: str
    target: str
    type: str
    source_multiplicity: str | None = None
    target_multiplicity: str | None = None
    label: str | None = None


class IRDataModel(ImmutableModel):
    entities: tuple[IREntity, ...] = ()
    relationships: tuple[IRRelationship, ...] = ()


class IRCompany(ImmutableModel):
    name: str
    domain: str


class IRRole(ImmutableModel):
    id: str
    name: str
    description: str


class IRVisibilityPolicy(ImmutableModel):
    id: str
    entity_id: str
    field_name: str
    sensitivity: str
    allowed_role_ids: tuple[str, ...] = ()


class IRWorkflowStep(ImmutableModel):
    action: str
    target_entity_id: str
    method_name: str


class IRWorkflow(ImmutableModel):
    id: str
    name: str
    trigger: str
    allowed_role_ids: tuple[str, ...] = ()
    steps: tuple[IRWorkflowStep, ...] = ()


class IRBusinessOps(ImmutableModel):
    company: IRCompany
    roles: tuple[IRRole, ...] = ()
    visibility_policies: tuple[IRVisibilityPolicy, ...] = ()
    workflows: tuple[IRWorkflow, ...] = ()


class IRAudit(ImmutableModel):
    uml_source: str
    json_source: str
    warnings: tuple[str, ...] = ()


class UnifiedIR(ImmutableModel):
    """Exact contract for the JSON emitted by the Phase 1 + Phase 2 parser."""

    data_model: IRDataModel
    business_ops: IRBusinessOps
    audit: IRAudit = Field(...)
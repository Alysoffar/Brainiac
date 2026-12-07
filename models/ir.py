from typing import Literal
from pydantic import BaseModel, Field

Visibility = Literal["public", "private", "protected", "package", "unspecified"]
EntityKind = Literal["class", "interface", "enum", "abstract class"]
RelationType = Literal[
    "inheritance",
    "realization",
    "composition",
    "aggregation",
    "association",
    "dependency",
]
Sensitivity = Literal["public", "internal", "confidential", "PII"]


# --- 1. UML Data Model Layer ---

class ParamIR(BaseModel):
    name: str
    type: str = "Any"


class AttributeIR(BaseModel):
    name: str
    type: str = "Any"
    visibility: Visibility = "public"
    sensitivity: Sensitivity | None = None  # Enriched by the Linker from JSON policies


class MethodIR(BaseModel):
    name: str
    params: list[ParamIR] = Field(default_factory=list)
    returns: str = "void"
    visibility: Visibility = "public"


class EntityIR(BaseModel):
    id: str
    name: str
    kind: EntityKind
    attributes: list[AttributeIR] = Field(default_factory=list)
    methods: list[MethodIR] = Field(default_factory=list)


class RelationshipIR(BaseModel):
    source: str  # Entity ID (e.g., "ent_Customer")
    target: str  # Entity ID (e.g., "ent_Order")
    type: RelationType
    source_multiplicity: str | None = None
    target_multiplicity: str | None = None
    label: str | None = None


class DataModelIR(BaseModel):
    entities: list[EntityIR] = Field(default_factory=list)
    relationships: list[RelationshipIR] = Field(default_factory=list)


# --- 2. Business Operations & Visibility Layer ---

class CompanyIR(BaseModel):
    name: str
    domain: str = "general"


class RoleIR(BaseModel):
    id: str  # e.g., "role_SupportAgent"
    name: str
    description: str = ""


class VisibilityPolicyIR(BaseModel):
    id: str  # e.g., "pol_Customer_email"
    entity_id: str  # Linked to EntityIR.id (e.g., "ent_Customer")
    field_name: str
    sensitivity: Sensitivity
    allowed_role_ids: list[str] = Field(default_factory=list)


class WorkflowStepIR(BaseModel):
    action: str
    target_entity_id: str  # Linked to EntityIR.id
    method_name: str


class WorkflowIR(BaseModel):
    id: str  # e.g., "wf_CheckoutOrder"
    name: str
    trigger: str = ""
    allowed_role_ids: list[str] = Field(default_factory=list)
    steps: list[WorkflowStepIR] = Field(default_factory=list)


class BusinessOpsIR(BaseModel):
    company: CompanyIR
    roles: list[RoleIR] = Field(default_factory=list)
    visibility_policies: list[VisibilityPolicyIR] = Field(default_factory=list)
    workflows: list[WorkflowIR] = Field(default_factory=list)


# --- 3. Audit & Unified Root ---

class AuditMetadataIR(BaseModel):
    uml_source: str = ""
    json_source: str = ""
    warnings: list[str] = Field(default_factory=list)


class UnifiedIR(BaseModel):
    data_model: DataModelIR | None = None
    business_ops: BusinessOpsIR | None = None
    audit: AuditMetadataIR = Field(default_factory=AuditMetadataIR)
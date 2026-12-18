from brainiac_backend.domain.models.domain_blueprint import (
    DomainBlueprint,
    StandardRole,
    StandardWorkflow,
)
from brainiac_backend.domain.models.unified_ir import (
    IRAudit,
    IRBusinessOps,
    IRCompany,
    IRDataModel,
    IREntity,
    IRRole,
    IRWorkflow,
    UnifiedIR,
)
from brainiac_backend.domain.services.comparator import BlueprintComparator


def _role(role_id: str, *, name: str | None = None) -> StandardRole:
    return StandardRole(
        role_id=role_id,
        name=name or role_id.title(),
        department="Operations",
        description=f"{role_id} role",
        standard_responsibilities=("review",),
    )


def _workflow(workflow_id: str, role_id: str) -> StandardWorkflow:
    return StandardWorkflow(
        workflow_id=workflow_id,
        name=workflow_id.title(),
        participating_role_ids=(role_id,),
        core_entities=("Record",),
    )


def test_comparator_reports_matched_custom_and_missing_entries() -> None:
    blueprint = DomainBlueprint(
        blueprint_id="sample_v1",
        industry="Sample",
        description="Sample blueprint.",
        standard_roles=(_role("advisor"), _role("registrar")),
        standard_entities=("Record", "Course"),
        standard_workflows=(_workflow("enrollment", "advisor"),),
    )
    unified_ir = UnifiedIR(
        data_model=IRDataModel(
            entities=(
                IREntity(id="e1", name="Record", kind="class"),
                IREntity(id="e2", name="Ward", kind="class"),
                IREntity(id="e3", name="Status", kind="enum"),
            ),
        ),
        business_ops=IRBusinessOps(
            company=IRCompany(name="Sample Org", domain="sample"),
            roles=(
                IRRole(id="r1", name="Advisor", description="advises"),
                IRRole(id="r2", name="Auditor", description="audits"),
            ),
            workflows=(
                IRWorkflow(id="w1", name="Enrollment", trigger="manual"),
                IRWorkflow(id="w2", name="Audit", trigger="manual"),
            ),
        ),
        audit=IRAudit(uml_source="org.puml", json_source="org.json"),
    )

    diff = BlueprintComparator().compare(unified_ir, blueprint)

    assert diff.blueprint_id == "sample_v1"
    assert diff.company_name == "Sample Org"
    assert diff.matched_roles == ("Advisor",)
    assert diff.custom_roles == ("Auditor",)
    assert diff.missing_standard_roles == ("Registrar",)
    assert diff.matched_entities == ("Record",)
    assert diff.custom_entities == ("Ward",)  # enums are ignored
    assert diff.matched_workflows == ("Enrollment",)
    assert diff.custom_workflows == ("Audit",)

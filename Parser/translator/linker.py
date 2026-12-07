from typing import Any

from Parser.models.ir import (
    AuditMetadataIR,
    BusinessOpsIR,
    CompanyIR,
    DataModelIR,
    EntityIR,
    RoleIR,
    UnifiedIR,
    VisibilityPolicyIR,
    WorkflowIR,
    WorkflowStepIR,
)


def _make_role_id(name: str) -> str:
    return f"role_{name}"


def _make_entity_id(name: str) -> str:
    return f"ent_{name}"


def _make_policy_id(entity: str, field: str) -> str:
    return f"pol_{entity}_{field}"


def _make_workflow_id(name: str) -> str:
    return f"wf_{name}"


def link_ir(
    data_model: DataModelIR | None = None,
    normalized_ops: dict[str, Any] | None = None,
    uml_source: str = "",
    json_source: str = "",
) -> UnifiedIR:
    if data_model is None and normalized_ops is None:
        raise ValueError("At least one of data_model or normalized_ops must be provided")

    warnings: list[str] = []

    # Mode 1: UML-only
    if normalized_ops is None:
        warnings.append("Business JSON not provided; output contains UML data model only")
        return UnifiedIR(
            data_model=data_model,
            business_ops=None,
            audit=AuditMetadataIR(
                uml_source=uml_source,
                json_source="",
                warnings=warnings,
            ),
        )

    # Index UML entities only if UML was provided
    has_uml = data_model is not None
    entity_by_name: dict[str, EntityIR] = (
        {ent.name: ent for ent in data_model.entities} if data_model else {}
    )
    if not has_uml:
        warnings.append(
            "UML diagram not provided; skipped entity, field, and method cross-validation"
        )

    # 1. Build & index Roles
    roles: list[RoleIR] = []
    role_ids_by_name: dict[str, str] = {}

    for raw_role in normalized_ops["roles"]:
        r_name = raw_role["name"]
        r_id = _make_role_id(r_name)
        role_ids_by_name[r_name] = r_id
        roles.append(
            RoleIR(
                id=r_id,
                name=r_name,
                description=raw_role.get("description", ""),
            )
        )

    def _resolve_roles(role_names: list[str], context: str) -> list[str]:
        resolved: list[str] = []
        for r_name in role_names:
            if r_name not in role_ids_by_name:
                warnings.append(f"{context}: references unknown role '{r_name}'")
            resolved.append(_make_role_id(r_name))
        return resolved

    # 2. Link Visibility Policies & enrich UML AttributeIR.sensitivity (when UML exists)
    visibility_policies: list[VisibilityPolicyIR] = []

    for pol in normalized_ops["visibility_policies"]:
        ent_name = pol["entity"]
        field_name = pol["field"]
        sensitivity = pol["sensitivity"]
        ctx = f"VisibilityPolicy({ent_name}.{field_name})"

        if has_uml:
            entity = entity_by_name.get(ent_name)
            if entity is None:
                warnings.append(f"{ctx}: entity '{ent_name}' not found in UML diagram")
            else:
                matched_attr = next(
                    (a for a in entity.attributes if a.name == field_name), None
                )
                if matched_attr is None:
                    warnings.append(
                        f"{ctx}: field '{field_name}' not found on UML entity '{ent_name}'"
                    )
                else:
                    matched_attr.sensitivity = sensitivity

        visibility_policies.append(
            VisibilityPolicyIR(
                id=_make_policy_id(ent_name, field_name),
                entity_id=_make_entity_id(ent_name),
                field_name=field_name,
                sensitivity=sensitivity,
                allowed_role_ids=_resolve_roles(pol["allowed_roles"], ctx),
            )
        )

    # 3. Link Workflows & validate target entities + methods (when UML exists)
    workflows: list[WorkflowIR] = []

    for wf in normalized_ops["workflows"]:
        wf_name = wf["name"]
        wf_ctx = f"Workflow({wf_name})"
        linked_steps: list[WorkflowStepIR] = []

        for step in wf["steps"]:
            ent_name = step["target_entity"]
            method_name = step["method"]
            step_ctx = f"{wf_ctx}.step({step['action']})"

            if has_uml:
                entity = entity_by_name.get(ent_name)
                if entity is None:
                    warnings.append(
                        f"{step_ctx}: target entity '{ent_name}' not found in UML diagram"
                    )
                else:
                    has_method = any(m.name == method_name for m in entity.methods)
                    if not has_method:
                        warnings.append(
                            f"{step_ctx}: method '{method_name}' not found on UML entity '{ent_name}'"
                        )

            linked_steps.append(
                WorkflowStepIR(
                    action=step["action"],
                    target_entity_id=_make_entity_id(ent_name),
                    method_name=method_name,
                )
            )

        workflows.append(
            WorkflowIR(
                id=_make_workflow_id(wf_name),
                name=wf_name,
                trigger=wf.get("trigger", ""),
                allowed_role_ids=_resolve_roles(wf["allowed_roles"], wf_ctx),
                steps=linked_steps,
            )
        )

    business_ops = BusinessOpsIR(
        company=CompanyIR(**normalized_ops["company"]),
        roles=roles,
        visibility_policies=visibility_policies,
        workflows=workflows,
    )

    audit = AuditMetadataIR(
        uml_source=uml_source,
        json_source=json_source,
        warnings=warnings,
    )

    return UnifiedIR(
        data_model=data_model,
        business_ops=business_ops,
        audit=audit,
    )
import re
from typing import Any


class NormalizerError(Exception):
    """Raised when required business-ops fields are missing or unusable."""
    pass


# Maps canonical key -> accepted messy aliases (all lowercase snake_case)
KEY_ALIASES: dict[str, tuple[str, ...]] = {
    "company": ("company", "organization", "org", "tenant", "business"),
    "name": ("name", "title", "id", "label", "role_name", "workflow_name"),
    "domain": ("domain", "industry", "sector", "category"),
    "description": ("description", "desc", "summary", "details"),
    "roles": ("roles", "actors", "user_roles", "personas"),
    "visibility_policies": (
        "visibility_policies",
        "visibility",
        "permissions",
        "access_rules",
        "access_policies",
        "data_policies",
    ),
    "entity": ("entity", "class", "model", "table", "target_entity", "resource"),
    "field": ("field", "attribute", "column", "property"),
    "sensitivity": ("sensitivity", "classification", "level", "privacy_level"),
    "allowed_roles": ("allowed_roles", "roles", "permitted_roles", "actors", "access"),
    "workflows": ("workflows", "processes", "operations", "flows", "pipelines"),
    "trigger": ("trigger", "event", "when", "initiated_by"),
    "steps": ("steps", "actions", "tasks", "stages"),
    "action": ("action", "name", "step_name", "operation"),
    "target_entity": ("target_entity", "entity", "class", "model", "service"),
    "method": ("method", "function", "operation_method", "call"),
}

SENSITIVITY_MAP: dict[str, str] = {
    "public": "public",
    "internal": "internal",
    "confidential": "confidential",
    "private": "confidential",
    "restricted": "confidential",
    "pii": "PII",
    "personal": "PII",
    "sensitive": "PII",
}


def _to_snake_case(key: str) -> str:
    s1 = re.sub(r"(.)([A-Z][a-z]+)", r"\1_\2", key)
    s2 = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s1)
    return re.sub(r"[\s\-]+", "_", s2).lower().strip("_")


def _normalize_keys(obj: dict[str, Any]) -> dict[str, Any]:
    return {_to_snake_case(k): v for k, v in obj.items()}


def _pick(data: dict[str, Any], canonical_key: str, default: Any = None) -> Any:
    aliases = KEY_ALIASES.get(canonical_key, (canonical_key,))
    for alias in aliases:
        if alias in data and data[alias] is not None:
            return data[alias]
    return default


def _require_str(data: dict[str, Any], canonical_key: str, context: str) -> str:
    val = _pick(data, canonical_key)
    if not isinstance(val, str) or not val.strip():
        raise NormalizerError(f"Missing or empty required string '{canonical_key}' in {context}")
    return val.strip()


def _as_str_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    return []


def _normalize_sensitivity(raw_value: Any, context: str) -> str:
    if not isinstance(raw_value, str) or not raw_value.strip():
        return "internal"  # safe default if omitted
    key = raw_value.strip().lower()
    if key not in SENSITIVITY_MAP:
        raise NormalizerError(
            f"Unsupported sensitivity '{raw_value}' in {context}. "
            f"Expected one of: public, internal, confidential, PII"
        )
    return SENSITIVITY_MAP[key]


def normalize_business_ops(sanitized_data: dict[str, Any]) -> dict[str, Any]:
    root = _normalize_keys(sanitized_data)

    # 1. Company metadata
    raw_company = _pick(root, "company", {})
    if not isinstance(raw_company, dict):
        raise NormalizerError("'company' must be a JSON object")
    company_norm = _normalize_keys(raw_company)
    company = {
        "name": _require_str(company_norm, "name", "company"),
        "domain": str(_pick(company_norm, "domain", "general")).strip(),
    }

    # 2. Roles
    raw_roles = _pick(root, "roles", [])
    if not isinstance(raw_roles, list):
        raise NormalizerError("'roles' must be a JSON list")

    roles: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_roles):
        if isinstance(item, str):
            # Handles shorthand like "roles": ["Admin", "Customer"]
            roles.append({"name": item.strip(), "description": ""})
        elif isinstance(item, dict):
            r = _normalize_keys(item)
            roles.append({
                "name": _require_str(r, "name", f"roles[{idx}]"),
                "description": str(_pick(r, "description", "")).strip(),
            })
        else:
            raise NormalizerError(f"Invalid role entry at roles[{idx}]")

    # 3. Visibility Policies
    raw_policies = _pick(root, "visibility_policies", [])
    if not isinstance(raw_policies, list):
        raise NormalizerError("'visibility_policies' must be a JSON list")

    visibility_policies: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_policies):
        if not isinstance(item, dict):
            raise NormalizerError(f"Policy at visibility_policies[{idx}] must be an object")
        p = _normalize_keys(item)
        ctx = f"visibility_policies[{idx}]"
        visibility_policies.append({
            "entity": _require_str(p, "entity", ctx),
            "field": _require_str(p, "field", ctx),
            "sensitivity": _normalize_sensitivity(_pick(p, "sensitivity"), ctx),
            "allowed_roles": _as_str_list(_pick(p, "allowed_roles")),
        })

    # 4. Workflows
    raw_workflows = _pick(root, "workflows", [])
    if not isinstance(raw_workflows, list):
        raise NormalizerError("'workflows' must be a JSON list")

    workflows: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_workflows):
        if not isinstance(item, dict):
            raise NormalizerError(f"Workflow at workflows[{idx}] must be an object")
        w = _normalize_keys(item)
        w_ctx = f"workflows[{idx}]"

        raw_steps = _pick(w, "steps", [])
        if not isinstance(raw_steps, list):
            raise NormalizerError(f"'steps' in {w_ctx} must be a list")

        steps: list[dict[str, Any]] = []
        for s_idx, step_item in enumerate(raw_steps):
            if not isinstance(step_item, dict):
                raise NormalizerError(f"Step at {w_ctx}.steps[{s_idx}] must be an object")
            s = _normalize_keys(step_item)
            s_ctx = f"{w_ctx}.steps[{s_idx}]"
            steps.append({
                "action": _require_str(s, "action", s_ctx),
                "target_entity": _require_str(s, "target_entity", s_ctx),
                "method": _require_str(s, "method", s_ctx),
            })

        workflows.append({
            "name": _require_str(w, "name", w_ctx),
            "trigger": str(_pick(w, "trigger", "")).strip(),
            "allowed_roles": _as_str_list(_pick(w, "allowed_roles")),
            "steps": steps,
        })

    return {
        "company": company,
        "roles": roles,
        "visibility_policies": visibility_policies,
        "workflows": workflows,
    }
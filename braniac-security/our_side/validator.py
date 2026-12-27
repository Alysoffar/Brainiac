"""Deterministic, fail-closed validation of proposed security plans."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from .tool_catalog import MANDATORY_TOOL_IDS, BASE_SECURITY_TOOLS


class AgentSecurityRule(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    agent_id: str = Field(min_length=1)
    tier: str
    risk_level: str
    allowed_state_changing_tools: list[str] = Field(default_factory=list)
    requires_sentinel: bool = False
    must_use_action_gateway: bool = False
    applied_tools: list[str] = Field(default_factory=list)


class ChannelSecurityRule(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    source: str = Field(min_length=1)
    target: str = Field(min_length=1)
    signed_envelope_required: bool = True
    taint_tracking_required: bool = True
    applied_tools: list[str] = Field(default_factory=list)


class SecurityPlan(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    blueprint_name: str = Field(min_length=1)
    selected_tools: list[str]
    agent_rules: list[AgentSecurityRule]
    channel_rules: list[ChannelSecurityRule] = Field(default_factory=list)
    spiffe_id_template: str
    max_token_ttl_minutes: int = Field(gt=0, le=60)
    owasp_coverage: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_spiffe(self) -> "SecurityPlan":
        if not self.spiffe_id_template.startswith("spiffe://"):
            raise ValueError("spiffe_id_template must start with 'spiffe://'")
        return self


def _describe_validation_error(exc: ValidationError) -> list[str]:
    return [
        f"{'.'.join(str(part) for part in error['loc']) or 'plan'}: {error['msg']}"
        for error in exc.errors()
    ]


def validate_security_plan(
    blueprint: dict[str, Any],
    plan: SecurityPlan | dict[str, Any],
) -> tuple[bool, list[str], SecurityPlan | None]:
    """Validate a proposed plan without using an LLM or mutating any inputs."""
    try:
        parsed = plan if isinstance(plan, SecurityPlan) else SecurityPlan.model_validate(plan)
    except ValidationError as exc:
        return False, _describe_validation_error(exc), None

    errors: list[str] = []
    known_tools = set(BASE_SECURITY_TOOLS)
    selected = set(parsed.selected_tools)

    unknown_tools = sorted(selected - known_tools)
    if unknown_tools:
        errors.append(f"Unknown/hallucinated tool_id(s): {unknown_tools}")

    missing_mandatory = sorted(set(MANDATORY_TOOL_IDS) - selected)
    if missing_mandatory:
        errors.append(f"Missing mandatory security tools: {missing_mandatory}")

    raw_agents = blueprint.get("agents")
    if not isinstance(raw_agents, list):
        return False, ["Blueprint 'agents' must be a JSON list"], None

    blueprint_agents: dict[str, dict[str, Any]] = {}
    for index, raw_agent in enumerate(raw_agents):
        if not isinstance(raw_agent, dict) or not isinstance(raw_agent.get("id"), str):
            errors.append(f"Blueprint agent at index {index} has no valid id")
            continue
        blueprint_agents[raw_agent["id"]] = raw_agent

    rule_by_id = {rule.agent_id: rule for rule in parsed.agent_rules}
    missing_agents = sorted(set(blueprint_agents) - set(rule_by_id))
    unknown_agents = sorted(set(rule_by_id) - set(blueprint_agents))
    if missing_agents:
        errors.append(f"Every blueprint agent requires an agent_rule; missing: {missing_agents}")
    if unknown_agents:
        errors.append(f"No orphan or unknown agents allowed; unknown agent_rules: {unknown_agents}")
    if len(rule_by_id) != len(parsed.agent_rules):
        errors.append("Duplicate agent_id entries are not allowed")

    for agent_id, raw_agent in blueprint_agents.items():
        rule = rule_by_id.get(agent_id)
        if rule is None:
            continue

        tier = raw_agent.get("tier")
        risk = raw_agent.get("risk_level")
        blueprint_tools = raw_agent.get("state_changing_tools")
        if not isinstance(blueprint_tools, list):
            errors.append(f"Blueprint agent '{agent_id}' has invalid state_changing_tools")
            blueprint_tools = []

        if rule.tier != tier:
            errors.append(f"Agent '{agent_id}' tier mismatch: blueprint={tier}, plan={rule.tier}")
        if rule.risk_level != risk:
            errors.append(f"Agent '{agent_id}' risk_level mismatch: blueprint={risk}, plan={rule.risk_level}")

        if tier in ("tier1_supervisor", "tier2_coordinator") and rule.allowed_state_changing_tools:
            errors.append(
                f"Delegation-only {tier} '{agent_id}' cannot allow state-changing tools"
            )

        if blueprint_tools and not rule.must_use_action_gateway:
            errors.append(
                f"Agent '{agent_id}' has state-changing tools and must_use_action_gateway=True"
            )

        if risk == "high":
            if not rule.requires_sentinel:
                errors.append(f"High-risk agent '{agent_id}' must require a sentinel")
            if "safeclaw_sentinel" not in selected:
                errors.append(
                    f"High-risk agent '{agent_id}' requires safeclaw_sentinel in selected_tools"
                )

        unknown_applied = sorted(set(rule.applied_tools) - selected)
        if unknown_applied:
            errors.append(
                f"Agent '{agent_id}' applied_tools not present in selected_tools: {unknown_applied}"
            )

    for rule in parsed.channel_rules:
        unknown_applied = sorted(set(rule.applied_tools) - selected)
        if unknown_applied:
            errors.append(
                f"Channel {rule.source}->{rule.target} applied_tools not present "
                f"in selected_tools: {unknown_applied}"
            )

    if not parsed.spiffe_id_template.startswith("spiffe://"):
        errors.append("Every spiffe_id_template must start with 'spiffe://'")

    if not (0 < parsed.max_token_ttl_minutes <= 60):
        errors.append("max_token_ttl_minutes must be greater than 0 and at most 60")

    unknown_coverage = sorted(set(parsed.owasp_coverage) - {f"ASI{i:02d}" for i in range(1, 11)})
    if unknown_coverage:
        errors.append(f"Unknown OWASP coverage codes: {unknown_coverage}")

    return (not errors, errors, parsed if not errors else None)

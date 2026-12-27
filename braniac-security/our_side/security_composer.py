"""AI-assisted security plan composer with deterministic bounded validation."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
SECURITY_ROOT = HERE.parent
sys.path.insert(0, str(SECURITY_ROOT))

from our_side.tool_catalog import (  # noqa: E402
    ADAPTIVE_TOOL_IDS,
    MANDATORY_TOOL_IDS,
    check_owasp_coverage,
    get_tool_spec,
    list_security_tools,
    openai_tool_schemas,
)
from our_side.validator import SecurityPlan, validate_security_plan  # noqa: E402


def build_dry_run_plan(blueprint: dict[str, Any]) -> SecurityPlan:
    selected = [*MANDATORY_TOOL_IDS, *ADAPTIVE_TOOL_IDS]
    agent_rules: list[dict[str, Any]] = []

    for agent in blueprint["agents"]:
        state_tools = list(agent.get("state_changing_tools", []))
        risk = agent.get("risk_level", "low")
        tier = agent["tier"]
        applied = []
        if state_tools:
            applied.extend(["action_gateway", "a2a_signed_envelopes"])
        if risk == "high":
            applied.append("safeclaw_sentinel")
        agent_rules.append(
            {
                "agent_id": agent["id"],
                "tier": tier,
                "risk_level": risk,
                "allowed_state_changing_tools": (
                    state_tools if tier == "tier3_worker" else []
                ),
                "requires_sentinel": risk == "high",
                "must_use_action_gateway": bool(state_tools),
                "applied_tools": sorted(set(applied)),
            }
        )

    channel_rules = [
        {
            "source": channel["source"],
            "target": channel["target"],
            "signed_envelope_required": True,
            "taint_tracking_required": True,
            "applied_tools": ["a2a_signed_envelopes", "quarantined_intake"],
        }
        for channel in blueprint.get("channels", [])
    ]
    coverage = check_owasp_coverage(selected)
    return SecurityPlan.model_validate(
        {
            "blueprint_name": blueprint["blueprint_name"],
            "selected_tools": list(selected),
            "agent_rules": agent_rules,
            "channel_rules": channel_rules,
            "spiffe_id_template": "spiffe://client.local/role/{role_id}/run/{uuid}",
            "max_token_ttl_minutes": 30,
            "owasp_coverage": coverage["covered"],
        }
    )


def _extract_json(text: str) -> dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        lines = [line for line in lines if not line.strip().startswith("```")]
        text = "\n".join(lines).strip()
    parsed = json.loads(text)
    if not isinstance(parsed, dict):
        raise ValueError("Security Lead response must be a JSON object")
    return parsed


def compose_with_llm(blueprint: dict[str, Any]) -> SecurityPlan:
    load_dotenv(SECURITY_ROOT / ".env")
    api_key = os.getenv("LLM_API_KEY")
    base_url = os.getenv("LLM_BASE_URL")
    model = os.getenv("LLM_MODEL")
    if not api_key:
        raise RuntimeError("LLM_API_KEY is required unless --dry-run is used")
    if not base_url or not model:
        raise RuntimeError("LLM_BASE_URL and LLM_MODEL must be configured")

    try:
        from openai import OpenAI
    except ImportError as exc:
        raise RuntimeError("Install openai from requirements.txt") from exc

    client = OpenAI(api_key=api_key, base_url=base_url)
    system_prompt = (
        "You are the design-time Security Lead AI. Use only the provided tools to "
        "inspect the base catalog and return one complete SecurityPlan JSON object. "
        "Never add private keys, credentials, or executable code."
    )
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": system_prompt},
        {
            "role": "user",
            "content": (
                "Create a security plan for this blueprint:\n"
                + json.dumps(blueprint, sort_keys=True)
            ),
        },
    ]
    feedback: str | None = None

    for retry in range(3):
        if feedback:
            messages.append({"role": "user", "content": "Previous plan rejected:\n" + feedback})

        response = client.chat.completions.create(
            model=model,
            messages=messages,
            tools=openai_tool_schemas(),
            tool_choice="auto",
            temperature=0,
        )
        message = response.choices[0].message
        if getattr(message, "tool_calls", None):
            messages.append(
                {
                    "role": "assistant",
                    "content": message.content,
                    "tool_calls": [
                        {
                            "id": call.id,
                            "type": "function",
                            "function": {
                                "name": call.function.name,
                                "arguments": call.function.arguments,
                            },
                        }
                        for call in message.tool_calls
                    ],
                }
            )
            for call in message.tool_calls:
                args = json.loads(call.function.arguments or "{}")
                if call.function.name == "list_security_tools":
                    result = list_security_tools(args.get("category"))
                elif call.function.name == "get_tool_spec":
                    result = get_tool_spec(args["tool_id"])
                elif call.function.name == "check_owasp_coverage":
                    result = check_owasp_coverage(args["selected_tool_ids"])
                else:
                    result = {"error": f"Unknown tool call: {call.function.name}"}
                messages.append(
                    {"role": "tool", "tool_call_id": call.id, "content": json.dumps(result)}
                )
            continue

        if not message.content:
            feedback = "The model returned empty content."
            continue
        try:
            raw_plan = _extract_json(message.content)
        except (json.JSONDecodeError, ValueError) as exc:
            feedback = f"Output was not valid JSON: {exc}"
            continue

        valid, errors, approved = validate_security_plan(blueprint, raw_plan)
        if valid and approved is not None:
            return approved
        feedback = "\n".join(f"- {error}" for error in errors)

    raise RuntimeError("Security Lead failed deterministic validation after 2 retries")


def write_artifacts(plan: SecurityPlan) -> tuple[Path, Path]:
    plan_path = HERE / "generated_security_plan.json"
    plan_path.write_text(
        json.dumps(plan.model_dump(mode="json"), indent=2, sort_keys=True),
        encoding="utf-8",
    )

    report_path = HERE / "security_plan_report.md"
    lines = [
        "# Base Security Engine Plan",
        "",
        f"Blueprint: **{plan.blueprint_name}**",
        "",
        "## Selected Tools",
        "",
    ]
    lines.extend(f"- `{tool_id}`" for tool_id in plan.selected_tools)
    lines.extend(["", "## Agent Rules", ""])
    for rule in plan.agent_rules:
        lines.append(
            f"- `{rule.agent_id}` ({rule.tier}, {rule.risk_level}): "
            f"tools={rule.allowed_state_changing_tools}, "
            f"sentinel={rule.requires_sentinel}, "
            f"gateway={rule.must_use_action_gateway}"
        )
    lines.extend(
        [
            "",
            "## Handoff Configuration",
            "",
            f"- SPIFFE template: `{plan.spiffe_id_template}`",
            f"- Maximum token TTL: {plan.max_token_ttl_minutes} minutes",
            f"- OWASP coverage: {', '.join(plan.owasp_coverage)}",
        ]
    )
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return plan_path, report_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Compose a Trusted Brainiac security plan")
    parser.add_argument(
        "--blueprint",
        type=Path,
        default=SECURITY_ROOT / "samples" / "sample_blueprint.json",
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    try:
        blueprint = json.loads(args.blueprint.read_text(encoding="utf-8"))
        plan = build_dry_run_plan(blueprint) if args.dry_run else compose_with_llm(blueprint)
        plan_path, report_path = write_artifacts(plan)
        print(f"Approved security plan: {plan_path}")
        print(f"Markdown report: {report_path}")
        return 0
    except (OSError, json.JSONDecodeError, RuntimeError, ValueError) as exc:
        print(f"Security plan composition failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Normalize backend domain blueprints into Security Engine MVP blueprint JSON."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


TIER_MAP = {
    "tier_1_coordinator": "tier1_supervisor",
    "tier_2_coordinator": "tier2_coordinator",
    "tier_3_worker": "tier3_worker",
}


def adapt_blueprint(source: dict[str, object]) -> dict[str, object]:
    default_agents = source.get("default_agents")
    if not isinstance(default_agents, list):
        raise ValueError("Source blueprint must contain a default_agents list")

    agents: list[dict[str, object]] = []
    channels: list[dict[str, object]] = []
    delegates_seen: set[tuple[str, str]] = set()

    for raw in default_agents:
        if not isinstance(raw, dict):
            continue
        agent_id = raw.get("agent_id")
        source_tier = raw.get("tier")
        if not isinstance(agent_id, str) or not isinstance(source_tier, str):
            raise ValueError("Every default agent requires agent_id and tier")
        if source_tier not in TIER_MAP:
            raise ValueError(f"Unsupported backend tier: {source_tier}")

        tier = TIER_MAP[source_tier]
        allowed_tools = raw.get("allowed_tool_ids")
        allowed_tools = [str(tool) for tool in allowed_tools] if isinstance(allowed_tools, list) else []

        if tier == "tier1_supervisor":
            risk_level = "medium"
            state_tools: list[str] = []
        elif tier == "tier2_coordinator":
            risk_level = "medium"
            state_tools = []
        elif agent_id == "doctor_worker":
            risk_level = "high"
            state_tools = allowed_tools
        elif agent_id == "nurse_worker":
            risk_level = "medium"
            state_tools = allowed_tools
        else:
            risk_level = "low"
            state_tools = allowed_tools

        agents.append(
            {
                "id": agent_id,
                "tier": tier,
                "reads_external_docs": agent_id in {"patient_worker"},
                "state_changing_tools": state_tools,
                "risk_level": risk_level,
            }
        )

        delegates_to = raw.get("delegates_to")
        if isinstance(delegates_to, list):
            for target in delegates_to:
                if isinstance(target, str):
                    edge = (agent_id, target)
                    if edge not in delegates_seen:
                        delegates_seen.add(edge)
                        channels.append({"source": agent_id, "target": target})

    blueprint_name = source.get("blueprint_id")
    industry = source.get("industry")
    domain_aliases = source.get("domain_aliases")
    domain = industry if isinstance(industry, str) else "general"
    if isinstance(domain_aliases, list) and "hospital" in domain_aliases:
        domain = "hospital"

    return {
        "blueprint_name": (
            f"{blueprint_name} Security Test"
            if isinstance(blueprint_name, str)
            else "Healthcare Security Test"
        ),
        "domain": domain,
        "scale": "small_prototype",
        "agents": agents,
        "channels": channels,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Adapt a Brainiac backend blueprint for the security engine"
    )
    parser.add_argument("source", type=Path)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "samples" / "healthcare_security_blueprint.json",
    )
    args = parser.parse_args()

    try:
        source = json.loads(args.source.read_text(encoding="utf-8"))
        if not isinstance(source, dict):
            raise ValueError("Source blueprint must be a JSON object")
        adapted = adapt_blueprint(source)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(adapted, indent=2), encoding="utf-8")
        print(f"Adapted blueprint: {args.output}")
        print(f"Agents: {len(adapted['agents'])}")
        print(f"Channels: {len(adapted['channels'])}")
        return 0
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"Blueprint adaptation failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

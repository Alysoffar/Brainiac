"""Domain exceptions for Zone 4 contract loading and agent capability enforcement."""
from __future__ import annotations


class BrainiacAgentError(Exception):
    """Base exception for all brainiac-agents errors."""


class ContractLoadError(BrainiacAgentError):
    """Raised when bootstrapped_runtime.json cannot be read or fails contract validation."""


class CapabilityViolationError(BrainiacAgentError):
    """Raised when an agent is constructed with tier-incompatible tools or delegates."""


class AgentNotFoundError(BrainiacAgentError, KeyError):
    """Raised when an agent_id does not exist in a SpawnedAgentPool."""


class ToolNotFoundError(BrainiacAgentError, KeyError):
    """Raised in strict mode when an allowed_tool_id is missing from the ToolRegistryPort."""

"""Immutable base class for domain models."""
from pydantic import BaseModel, ConfigDict


class ImmutableModel(BaseModel):
    """Base value object enforcing immutability and rejecting unknown fields."""

    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)
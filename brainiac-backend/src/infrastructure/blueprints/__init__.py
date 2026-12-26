"""Predefined blueprint registry adapters."""

from .json_registry import (
    JsonBlueprintRegistry,
    JsonFileBlueprintRegistry,
)

__all__ = ["JsonBlueprintRegistry", "JsonFileBlueprintRegistry"]

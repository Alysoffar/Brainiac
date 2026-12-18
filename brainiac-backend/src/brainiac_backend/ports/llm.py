"""Provider-agnostic structured LLM ports."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Generic, Protocol, TypeVar, runtime_checkable

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


@dataclass(frozen=True)
class GenerationResult(Generic[T]):
    """Structured LLM result bundled with model-cascade execution metadata."""

    parsed: T
    model_used: str
    retry_count: int


class StructuredLLMPort(Protocol):
    """Provider-agnostic interface for schema-enforced structured generation."""

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[T],
        temperature: float = 0.0,
    ) -> T: ...


@runtime_checkable
class CascadingLLMPort(StructuredLLMPort, Protocol):
    """Extended structured LLM port with fast->fallback cascading and domain validation."""

    def generate_cascading(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[T],
        temperature: float = 0.0,
        prefer_fallback: bool = False,
        domain_validator: Callable[[T], None] | None = None,
    ) -> GenerationResult[T]: ...

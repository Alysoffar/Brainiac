"""Groq structured LLM adapter with 20B fast-path -> 120B fallback cascading."""
from __future__ import annotations

import os
from collections.abc import Callable, Sequence
from typing import Any, Protocol, TypeVar

from groq import BadRequestError, Groq
from pydantic import BaseModel, ValidationError

from ...ports.llm import GenerationResult

T = TypeVar("T", bound=BaseModel)
MAX_COMPLETION_TOKENS = 32_768


class _MessageLike(Protocol):
    @property
    def content(self) -> str | None: ...


class _ChoiceLike(Protocol):
    @property
    def message(self) -> _MessageLike: ...


class _CompletionLike(Protocol):
    @property
    def choices(self) -> Sequence[_ChoiceLike]: ...


class _CompletionsEndpointLike(Protocol):
    def create(self, **kwargs: Any) -> _CompletionLike: ...


class _ChatNamespaceLike(Protocol):
    @property
    def completions(self) -> _CompletionsEndpointLike: ...


class GroqClientLike(Protocol):
    @property
    def chat(self) -> _ChatNamespaceLike: ...


class GroqStructuredLLMAdapter:
    """Concrete CascadingLLMPort adapter using Groq's native JSON Schema mode."""

    def __init__(
        self,
        *,
        fast_model: str = "openai/gpt-oss-20b",
        fallback_model: str = "openai/gpt-oss-120b",
        model: str | None = None,
        api_key: str | None = None,
        fast_max_retries: int = 2,
        fallback_max_retries: int = 2,
        client: Groq | GroqClientLike | None = None,
    ) -> None:
        if fast_max_retries < 1 or fallback_max_retries < 1:
            raise ValueError("Retry counts must be >= 1.")
        if model is not None:
            self._fast_model = model
            self._fallback_model = model
        else:
            self._fast_model = fast_model
            self._fallback_model = fallback_model
        self._fast_max_retries = fast_max_retries
        self._fallback_max_retries = fallback_max_retries
        self._client: Groq | GroqClientLike = (
            client if client is not None else Groq(api_key=api_key or os.environ.get("GROQ_API_KEY"))
        )

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[T],
        temperature: float = 0.0,
    ) -> T:
        return self.generate_cascading(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_schema=response_schema,
            temperature=temperature,
        ).parsed

    def generate_cascading(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[T],
        temperature: float = 0.0,
        prefer_fallback: bool = False,
        domain_validator: Callable[[T], None] | None = None,
    ) -> GenerationResult[T]:
        schedule = self._build_schedule(prefer_fallback=prefer_fallback)
        schema_dict = response_schema.model_json_schema()
        active_user_prompt = user_prompt
        errors: list[str] = []
        attempts_made = 0

        for model_name, max_tries in schedule:
            for _ in range(max_tries):
                attempts_made += 1
                try:
                    response = self._client.chat.completions.create(
                        model=model_name,
                        temperature=temperature,
                        messages=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": active_user_prompt},
                        ],
                        max_completion_tokens=MAX_COMPLETION_TOKENS,
                        response_format={
                            "type": "json_schema",
                            "json_schema": {
                                "name": response_schema.__name__,
                                "strict": False,
                                "schema": schema_dict,
                            },
                        },
                    )
                    content = response.choices[0].message.content
                    if not content:
                        raise ValueError("LLM returned empty content.")
                    parsed = response_schema.model_validate_json(content)
                    if domain_validator is not None:
                        domain_validator(parsed)
                    return GenerationResult(
                        parsed=parsed,
                        model_used=model_name,
                        retry_count=attempts_made - 1,
                    )
                except (ValidationError, ValueError, BadRequestError) as exc:
                    reason = self._format_error(exc)
                    errors.append(f"[{model_name}] {reason}")
                    active_user_prompt = (
                        f"{user_prompt}\n\n"
                        f"Your previous output was REJECTED:\n- {reason}\n"
                        "Return corrected JSON satisfying every schema and domain rule."
                    )

        detail = "\n".join(f"  attempt {i}: {err}" for i, err in enumerate(errors, start=1))
        raise RuntimeError(
            f"Groq failed to produce valid '{response_schema.__name__}' "
            f"after {attempts_made} attempts:\n{detail}"
        )

    def _build_schedule(self, *, prefer_fallback: bool) -> list[tuple[str, int]]:
        if prefer_fallback or self._fast_model == self._fallback_model:
            return [(self._fallback_model, self._fallback_max_retries)]
        return [
            (self._fast_model, self._fast_max_retries),
            (self._fallback_model, self._fallback_max_retries),
        ]

    @staticmethod
    def _format_error(exc: ValidationError | ValueError | BadRequestError) -> str:
        if isinstance(exc, ValidationError):
            return "; ".join(
                f"{'.'.join(str(p) for p in err['loc']) or 'schema'}: {err['msg']}"
                for err in exc.errors()
            )
        return str(exc)

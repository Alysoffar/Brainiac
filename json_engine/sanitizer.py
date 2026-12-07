import json
import re
from typing import Any

MAX_PAYLOAD_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_NESTING_DEPTH = 20

HTML_TAG_RE = re.compile(r"<[^>]+>")
CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(all\s+)?prior\s+instructions", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+a", re.IGNORECASE),
    re.compile(r"system\s+prompt\s*:", re.IGNORECASE),
]

class SanitizerError(Exception):
    """Raised when raw JSON fails size, syntax, depth, or security checks."""
    pass

def _clean_string(value: str, path: str) -> str:
    # 1. Strip null bytes and non-printable control chars
    cleaned = CONTROL_CHAR_RE.sub("", value)

    # 2. Strip raw HTML/script tags
    cleaned = HTML_TAG_RE.sub("", cleaned).strip()

    # 3. Fail-closed on prompt-injection patterns
    for pattern in INJECTION_PATTERNS:
        if pattern.search(cleaned):
            raise SanitizerError(
                f"Potential prompt injection detected at '{path}'"
            )

    return cleaned


def _walk_and_sanitize(obj: Any, depth: int = 0, path: str = "$") -> Any:
    if depth > MAX_NESTING_DEPTH:
        raise SanitizerError(
            f"JSON nesting depth exceeded limit ({MAX_NESTING_DEPTH}) at '{path}'"
        )

    if isinstance(obj, dict):
        sanitized_dict: dict[str, Any] = {}
        for key, val in obj.items():
            clean_key = _clean_string(str(key), f"{path}.{key}")
            sanitized_dict[clean_key] = _walk_and_sanitize(
                val, depth + 1, f"{path}.{clean_key}"
            )
        return sanitized_dict

    if isinstance(obj, list):
        return [
            _walk_and_sanitize(item, depth + 1, f"{path}[{idx}]")
            for idx, item in enumerate(obj)
        ]

    if isinstance(obj, str):
        return _clean_string(obj, path)

    # int, float, bool, None pass through untouched
    return obj


def sanitize_json(raw_text: str) -> dict[str, Any]:
    # 1. Payload size guard (before parsing)
    byte_size = len(raw_text.encode("utf-8"))
    if byte_size > MAX_PAYLOAD_BYTES:
        raise SanitizerError(
            f"Payload size ({byte_size} bytes) exceeds {MAX_PAYLOAD_BYTES} byte limit"
        )

    # 2. Safe JSON deserialization
    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise SanitizerError(f"Invalid JSON syntax: {exc}") from exc

    # 3. Enforce object root
    if not isinstance(parsed, dict):
        raise SanitizerError("Root JSON value must be an object ({...})")

    # 4. Recursive depth & string sanitization
    return _walk_and_sanitize(parsed)
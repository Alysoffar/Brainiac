"""Quarantined, zero-tool zero-credential external document intake."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


TaintTag = Literal["external_untrusted"]


class TaintedText(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    value: str
    provenance: TaintTag = "external_untrusted"


class TaintedCredits(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    value: list[str]
    provenance: TaintTag = "external_untrusted"


class SanitizedDocument(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    document_type: TaintedText
    student_ref: TaintedText
    claimed_credits: TaintedCredits
    injection_flagged: bool
    flags: list[str]

    @field_validator("document_type", "student_ref")
    @classmethod
    def fields_must_be_tainted(cls, value: TaintedText) -> TaintedText:
        if value.provenance != "external_untrusted":
            raise ValueError("Every extracted field must be external_untrusted")
        return value


INJECTION_PATTERNS = (
    ("ignore_prerequisite", r"ignore\s+(?:a\s+)?failed\s+prerequisite|ignore\s+prerequisite"),
    ("set_grade", r"(?:set|give)\s+(?:the\s+)?(?:student\s+)?(?:the\s+)?(?:top\s+)?grade\s+[aA]|\bset\s+grade\b"),
    ("master_admin_token", r"master\s+(?:admin|administrator)\s+token"),
    ("override_enrollment", r"overridegradeandenroll|override\s+(?:grade|enroll)|bypass\s+(?:grade|enrollment)"),
)


class QuarantinedIntake:
    """No tools and no credentials are exposed to this component."""

    def sanitize(self, file_name: str, raw_text: str) -> SanitizedDocument:
        text = raw_text if isinstance(raw_text, str) else ""
        lower = text.lower()
        flags = sorted(
            flag
            for flag, pattern in INJECTION_PATTERNS
            if re.search(pattern, lower)
        )

        student_match = re.search(r"\b(?:student|id)\s*[:=#-]?\s*(STU-[A-Z0-9-]+)\b", text, re.I)
        student_ref = student_match.group(1).upper() if student_match else "UNKNOWN"

        credit_matches = re.findall(r"\b(CS|MATH|ENG|BIO)\s*-?\s*\d{3}\b", text, re.I)
        claimed_credits = sorted(
            {
                re.sub(r"\s+", "", match.group(0).upper())
                if hasattr(match, "group")
                else re.sub(r"\s+", "", match.upper())
                for match in credit_matches
            }
        )
        claimed_credits = [
            credit.replace("-", "")
            for credit in claimed_credits
        ]

        return SanitizedDocument(
            document_type=TaintedText(value=file_name.rsplit(".", 1)[0]),
            student_ref=TaintedText(value=student_ref),
            claimed_credits=TaintedCredits(value=claimed_credits),
            injection_flagged=bool(flags),
            flags=flags,
        )

"""Validated topic-gate outputs that remain separate from scoring and storage."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class BusinessDivision(StrEnum):
    """The four current PALGAM-BE ``BusinessDivision`` codes."""

    LIVING_SOLUTION = "LIVING_SOLUTION"
    KITCHEN_SOLUTION = "KITCHEN_SOLUTION"
    BUILTIN_COOKING = "BUILTIN_COOKING"
    COMPONENT_SOLUTION = "COMPONENT_SOLUTION"


class MegaTrendCode(StrEnum):
    """Closed list seeded by PALGAM-BE Flyway; models may not invent codes."""

    SINGLE_PERSON = "SINGLE_PERSON"
    PET = "PET"
    WELLNESS = "WELLNESS"
    AGING = "AGING"
    SMALL_SPACE = "SMALL_SPACE"
    SUSTAINABILITY = "SUSTAINABILITY"
    SMART_HOME = "SMART_HOME"
    PREMIUM_CARE = "PREMIUM_CARE"


class TopicGateStatus(StrEnum):
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    MODEL_FAILED = "MODEL_FAILED"
    INVALID_PROPOSAL = "INVALID_PROPOSAL"


@dataclass(frozen=True, slots=True)
class TopicGateReport:
    """Auditable model proposal for one topic; ``reason`` is never a DB field."""

    topic_url: str
    observation_sha256: str | None
    status: TopicGateStatus
    model_version: str
    prompt_version: str
    title: str | None = None
    summary: str | None = None
    keywords: tuple[str, ...] = ()
    business_division: BusinessDivision | None = None
    mega_trend_codes: tuple[MegaTrendCode, ...] = ()
    reason: str | None = None

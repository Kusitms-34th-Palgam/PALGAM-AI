"""Candidate and evidence-query models independent of collectors and AI providers."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class EvidenceAxis(StrEnum):
    PAIN = "Pain"
    ATTENTION = "Attention"
    PRODUCT = "Product"
    TECHNOLOGY = "Technology"
    COMMITMENT = "Commitment"


class EvidenceIntent(StrEnum):
    SUPPORT = "support"
    COUNTER = "counter"


@dataclass(frozen=True, slots=True)
class CandidateMention:
    """An attributable discovery observation, not independent market evidence."""

    topic_slug: str
    topic_url: str
    quote: str
    observation_sha256: str | None
    independence: str = "unknown_same_platform"


@dataclass(frozen=True, slots=True)
class CandidateEntity:
    """A product/model candidate eligible for corroborating evidence collection."""

    candidate_id: str
    brand: str
    product_or_model: str
    household_tasks: tuple[str, ...]
    mentions: tuple[CandidateMention, ...]


@dataclass(frozen=True, slots=True)
class EvidenceQuery:
    """One planned support or counter-evidence search; result collection is separate."""

    candidate_id: str
    axis: EvidenceAxis
    intent: EvidenceIntent
    query_shape: str
    query: str

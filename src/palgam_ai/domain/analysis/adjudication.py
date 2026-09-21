"""Evidence adjudication contracts with no dependency on an LLM SDK or storage."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from palgam_ai.domain.analysis.candidates import EvidenceAxis


class EvidenceStance(StrEnum):
    SUPPORT = "support"
    COUNTER = "counter"
    CONTEXT = "context"


class SourceRole(StrEnum):
    DISCOVERY = "discovery"
    INTERESTED = "interested"
    THIRD_PARTY = "third_party"


class ClaimType(StrEnum):
    """What a quoted statement establishes, independent of its source role."""

    CUSTOMER_PAIN = "customer_pain"
    ATTENTION_SIGNAL = "attention_signal"
    PRODUCT_OFFERING = "product_offering"
    TECHNOLOGY_CAPABILITY = "technology_capability"
    PURCHASE_OR_ADOPTION = "purchase_or_adoption"


class Applicability(StrEnum):
    """The subject scope explicitly supported by a judgment proposal."""

    PRODUCT_MODEL = "product_model"
    CUSTOMER_TASK = "customer_task"


def claim_type_for_axis(axis: EvidenceAxis) -> ClaimType:
    """Return the server-owned claim type allowed for one requested axis."""

    return {
        EvidenceAxis.PAIN: ClaimType.CUSTOMER_PAIN,
        EvidenceAxis.ATTENTION: ClaimType.ATTENTION_SIGNAL,
        EvidenceAxis.PRODUCT: ClaimType.PRODUCT_OFFERING,
        EvidenceAxis.TECHNOLOGY: ClaimType.TECHNOLOGY_CAPABILITY,
        EvidenceAxis.COMMITMENT: ClaimType.PURCHASE_OR_ADOPTION,
    }[axis]


@dataclass(frozen=True, slots=True)
class EvidenceDocument:
    """One preserved original document supplied as untrusted text to a model."""

    document_id: str
    source_url: str
    content: str
    content_sha256: str
    source_role: SourceRole
    product_model_verified: bool = False
    direct_experience_verified: bool = False
    verified_claim_type: ClaimType | None = None


@dataclass(frozen=True, slots=True)
class AcceptedJudgment:
    """A proposal that passed deterministic attribution and identity checks."""

    candidate_id: str
    document_id: str
    document_sha256: str
    source_url: str
    axis: EvidenceAxis
    stance: EvidenceStance
    quote: str
    source_role: SourceRole
    claim_type: ClaimType
    applicability: Applicability
    direct_experience: bool


@dataclass(frozen=True, slots=True)
class AdjudicationResult:
    """Valid proposals and rejected proposal count; failures do not erase source text."""

    accepted: tuple[AcceptedJudgment, ...]
    rejected_count: int
    error_category: str | None = None

"""Scoring inputs and outputs; arithmetic is implemented in the application layer."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from palgam_ai.domain.analysis.adjudication import EvidenceStance, SourceRole
from palgam_ai.domain.analysis.candidates import EvidenceAxis


class EvidenceReadiness(StrEnum):
    INSUFFICIENT = "INSUFFICIENT"
    PROVISIONAL = "PROVISIONAL"
    DIRECT_READY = "DIRECT_READY"


class CommitmentSignal(StrEnum):
    """Auditable customer-commitment evidence classes."""

    PURCHASE_INTENT = "purchase_intent"
    SELF_REPORTED_PURCHASE_OR_USE = "self_reported_purchase_or_use"
    TRANSACTION_PROXY = "transaction_proxy"
    VERIFIED_TRANSACTION = "verified_transaction"


@dataclass(frozen=True, slots=True)
class ScoringEvidence:
    """A deterministic projection of an accepted judgment for score calculation."""

    axis: EvidenceAxis
    stance: EvidenceStance
    source_role: SourceRole
    source_group: str
    independence: str
    disclosure: str
    limits_noted: bool = False
    # Whether the source evaluated the thing itself rather than relaying an
    # announcement. Both are one named third party and share a rubric integer,
    # but they are not equally strong evidence.
    first_hand: bool = False
    commitment_signal: CommitmentSignal | None = None


@dataclass(frozen=True, slots=True)
class CandidateScore:
    """Separate a coverage-labelled research priority from operational readiness."""

    pain: float | None
    attention: float | None
    product: float | None
    technology: float | None
    commitment: float | None
    demand: float | None
    market: float | None
    overall: float | None
    coverage: float
    direct_demand: float | None
    direct_market: float | None
    direct_overall: float | None
    direct_coverage: float
    technology_gate: str
    momentum_state: str
    momentum_growth: float | None
    readiness: EvidenceReadiness
    comparison_status: str
    status: str
    reason: str | None

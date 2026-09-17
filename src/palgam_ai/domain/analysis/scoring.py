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


@dataclass(frozen=True, slots=True)
class ScoringEvidence:
    """A deterministic projection of an accepted judgment for score calculation."""

    axis: EvidenceAxis
    stance: EvidenceStance
    source_role: SourceRole
    source_group: str
    independence: str
    disclosure: str


@dataclass(frozen=True, slots=True)
class CandidateScore:
    """Separate discovery priority from evidence-backed operational readiness."""

    demand: float | None
    market: float | None
    overall: float | None
    direct_demand: float | None
    direct_market: float | None
    direct_overall: float | None
    technology_gate: str
    momentum_state: str
    momentum_growth: float | None
    readiness: EvidenceReadiness
    comparison_status: str
    status: str
    reason: str | None

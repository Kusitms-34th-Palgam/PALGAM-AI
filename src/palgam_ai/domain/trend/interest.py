"""Immutable, comparable search-interest observations and their provenance."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, replace
from datetime import date, datetime
from enum import StrEnum

from palgam_ai.domain.collection.models import CollectionStatus


class AttentionState(StrEnum):
    """A measurement state; only MEASURED carries a relative change value."""

    UNOBSERVED = "UNOBSERVED"
    SNAPSHOT_ONLY = "SNAPSHOT_ONLY"
    MEASURED = "MEASURED"
    CONDITIONS_CHANGED = "CONDITIONS_CHANGED"
    COLLECTION_FAILED = "COLLECTION_FAILED"
    COLLECTION_INCOMPLETE = "COLLECTION_INCOMPLETE"
    INCOMPLETE_PERIOD = "INCOMPLETE_PERIOD"
    ZERO_BASELINE = "ZERO_BASELINE"


@dataclass(frozen=True, slots=True)
class InterestObservation:
    """One provider value for a bounded calendar period, never an inferred sales value."""

    observation_id: str
    query: str
    query_version: str
    conditions_version: str
    normalization_version: str
    period_start: date
    period_end: date
    value: float | None
    status: CollectionStatus
    retrieved_at: datetime
    source: str
    source_method: str
    cohort_id: str

    def __post_init__(self) -> None:
        if self.retrieved_at.utcoffset() is None:
            raise ValueError("interest observation retrieval time must be timezone-aware")
        if self.period_end < self.period_start:
            raise ValueError("interest observation period must end on or after it starts")
        if self.value is not None and (not math.isfinite(self.value) or self.value < 0):
            raise ValueError("interest observation value must be finite and non-negative")

    @property
    def comparison_key(self) -> tuple[str, str, str, str, str, str, str]:
        """All provider/query/normalization conditions that must agree before comparison."""

        return (
            self.source,
            self.query,
            self.query_version,
            self.conditions_version,
            self.normalization_version,
            self.source_method,
            self.cohort_id,
        )


@dataclass(frozen=True, slots=True)
class AttentionMeasurement:
    """Comparison result that exposes why change cannot be calculated."""

    state: AttentionState
    growth: float | None
    baseline_observation_id: str | None
    current_observation_id: str | None
    interpretation: str | None
    seasonality: str


@dataclass(frozen=True, slots=True)
class ObservationProvenance:
    """Versioned, append-only lineage for a saved raw observation or analysis input."""

    source_run_id: str
    source_url: str
    collected_at: datetime
    published_at: datetime | None
    raw_sha256: str
    duplicate_key: str
    input_version: str
    adjudication_version: str | None
    model_version: str | None
    prompt_version: str | None
    rule_version: str | None
    query_version: str | None
    comparison_group_version: str | None
    normalization_version: str | None
    change_reason: str
    supersedes_key: str | None = None

    @property
    def idempotency_key(self) -> str:
        """Stable key includes content and every rule that can change its interpretation."""

        payload = {
            "adjudication_version": self.adjudication_version,
            "comparison_group_version": self.comparison_group_version,
            "duplicate_key": self.duplicate_key,
            "input_version": self.input_version,
            "model_version": self.model_version,
            "normalization_version": self.normalization_version,
            "prompt_version": self.prompt_version,
            "query_version": self.query_version,
            "raw_sha256": self.raw_sha256,
            "rule_version": self.rule_version,
            "source_url": self.source_url,
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

    def with_raw_sha256(self, raw_sha256: str, change_reason: str) -> ObservationProvenance:
        """Make a linked new record; a changed body may never overwrite the old record."""

        return replace(self, raw_sha256=raw_sha256, change_reason=change_reason, supersedes_key=self.idempotency_key)

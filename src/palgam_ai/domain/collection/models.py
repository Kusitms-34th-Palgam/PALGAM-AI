"""Collection-stage models with no HTTP, database, or analysis dependencies."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID, uuid4


class CollectionStatus(StrEnum):
    """States shared by collection runs and individual source executions."""

    COLLECTED = "collected"
    PARTIAL = "partial"
    EMPTY = "empty"
    RATE_LIMITED = "rate_limited"
    AUTH_REQUIRED = "auth_required"
    ACCESS_BLOCKED = "access_blocked"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class CollectionRequest:
    """A bounded collection request supplied to one registered source at a time."""

    queries: tuple[str, ...]
    source_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.source_ids:
            raise ValueError("at least one source must be requested")
        if len(self.source_ids) != len(set(self.source_ids)):
            raise ValueError("requested source IDs must be unique")
        if any(not source_id.strip() for source_id in self.source_ids):
            raise ValueError("source IDs must not be blank")


@dataclass(frozen=True, slots=True)
class SourceCollectionResult:
    """Safe source-level outcome; raw content persistence is introduced separately."""

    source_id: str
    status: CollectionStatus
    detail: str | None = None


@dataclass(frozen=True, slots=True)
class CollectionRun:
    """An immutable record of one orchestration attempt."""

    run_id: UUID
    started_at: datetime
    completed_at: datetime
    status: CollectionStatus
    source_results: tuple[SourceCollectionResult, ...]

    @classmethod
    def create(
        cls,
        *,
        started_at: datetime,
        status: CollectionStatus,
        source_results: tuple[SourceCollectionResult, ...],
    ) -> CollectionRun:
        return cls(
            run_id=uuid4(),
            started_at=started_at,
            completed_at=datetime.now(UTC),
            status=status,
            source_results=source_results,
        )

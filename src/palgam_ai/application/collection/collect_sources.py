"""Orchestrate registered collection sources without persistence or analysis coupling."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Protocol

from palgam_ai.domain.collection.models import (
    CollectionRequest,
    CollectionRun,
    CollectionStatus,
    SourceCollectionResult,
)


class SourceCollector(Protocol):
    """The small application-facing boundary for one collection source."""

    source_id: str

    def collect(self, request: CollectionRequest) -> SourceCollectionResult:
        """Collect one source and return a safe, source-specific status."""


class CollectionCoordinator:
    """Invoke all requested sources even when individual sources fail."""

    def __init__(self, collectors: Iterable[SourceCollector]) -> None:
        self._collectors = {collector.source_id: collector for collector in collectors}

    def collect(self, request: CollectionRequest) -> CollectionRun:
        """Run sources sequentially to preserve per-source API budget accounting."""

        missing_sources = set(request.source_ids) - self._collectors.keys()
        if missing_sources:
            raise ValueError(f"requested sources are not registered: {sorted(missing_sources)}")

        started_at = datetime.now(UTC)
        source_results: list[SourceCollectionResult] = []
        for source_id in request.source_ids:
            collector = self._collectors[source_id]
            try:
                result = collector.collect(request)
                if result.source_id != source_id:
                    raise ValueError("collector returned a result for a different source")
            except Exception:
                result = SourceCollectionResult(
                    source_id=source_id,
                    status=CollectionStatus.FAILED,
                    detail="source collection failed",
                )
            source_results.append(result)

        result_tuple = tuple(source_results)
        return CollectionRun.create(
            started_at=started_at,
            status=_run_status(result_tuple),
            source_results=result_tuple,
        )


def _run_status(source_results: tuple[SourceCollectionResult, ...]) -> CollectionStatus:
    statuses = {result.status for result in source_results}
    if len(statuses) == 1:
        return next(iter(statuses))
    return CollectionStatus.PARTIAL

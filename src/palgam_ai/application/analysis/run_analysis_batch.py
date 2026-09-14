"""Batch orchestration over persistence ports; adapters wait for the BE contract."""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Protocol
from uuid import NAMESPACE_URL, UUID, uuid5

from palgam_ai.domain.analysis.clustering import CandidateCluster
from palgam_ai.domain.analysis.scoring import CandidateScore


@dataclass(frozen=True, slots=True)
class AnalysisInput:
    """A candidate-specific, already persisted analysis input reference."""

    candidate_id: str
    input_observation_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class AnalysisResultRecord:
    """Portable result DTO; its final table/API mapping is owned by PALGAM-BE."""

    result_id: UUID
    source_run_id: UUID
    candidate_id: str
    score: CandidateScore
    cluster: CandidateCluster | None
    rule_version: str
    model_version: str | None
    prompt_version: str | None
    input_observation_ids: tuple[str, ...]


class AnalysisInputRepository(Protocol):
    """Read saved observations only; collection must not be called by analysis."""

    def load_inputs(self, run_id: UUID) -> Iterable[AnalysisInput]:
        """Return inputs belonging to a persisted collection run."""


class AnalysisResultRepository(Protocol):
    """Persist immutable results idempotently once PALGAM-BE's contract is available."""

    def save_if_absent(self, result: AnalysisResultRecord) -> None:
        """Save by a BE-agreed idempotency key without overwriting a prior result."""


class AnalysisProcessor(Protocol):
    """Produce the score and optional deterministic cluster for one saved input."""

    def process(self, item: AnalysisInput) -> tuple[CandidateScore, CandidateCluster | None]:
        """Perform analysis without fetching a source."""


class AnalysisBatch:
    """Connect stored inputs to stored results while preserving run lineage."""

    def __init__(
        self, inputs: AnalysisInputRepository, results: AnalysisResultRepository, processor: AnalysisProcessor
    ) -> None:
        self._inputs = inputs
        self._results = results
        self._processor = processor

    def run(
        self,
        source_run_id: UUID,
        *,
        rule_version: str,
        model_version: str | None = None,
        prompt_version: str | None = None,
    ) -> tuple[AnalysisResultRecord, ...]:
        saved: list[AnalysisResultRecord] = []
        for item in self._inputs.load_inputs(source_run_id):
            score, cluster = self._processor.process(item)
            result = AnalysisResultRecord(
                result_id=_result_id(source_run_id, item, rule_version, model_version, prompt_version),
                source_run_id=source_run_id,
                candidate_id=item.candidate_id,
                score=score,
                cluster=cluster,
                rule_version=rule_version,
                model_version=model_version,
                prompt_version=prompt_version,
                # The idempotency key sorts these IDs, so the stored record must sort them
                # too. Otherwise two orderings share one result ID with different payloads.
                input_observation_ids=tuple(sorted(item.input_observation_ids)),
            )
            self._results.save_if_absent(result)
            saved.append(result)
        return tuple(saved)


def _result_id(
    source_run_id: UUID,
    item: AnalysisInput,
    rule_version: str,
    model_version: str | None,
    prompt_version: str | None,
) -> UUID:
    """Derive a stable idempotency key from every versioned input to a result."""

    payload = {
        "candidate_id": item.candidate_id,
        "input_observation_ids": sorted(item.input_observation_ids),
        "model_version": model_version,
        "prompt_version": prompt_version,
        "rule_version": rule_version,
        "source_run_id": str(source_run_id),
    }
    return uuid5(
        NAMESPACE_URL,
        "palgam-ai.analysis-result:" + json.dumps(payload, ensure_ascii=True, separators=(",", ":"), sort_keys=True),
    )

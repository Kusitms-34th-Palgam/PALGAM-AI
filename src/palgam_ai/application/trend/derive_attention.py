"""Derive Attention only from comparable completed search-interest periods."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, date, datetime

from palgam_ai.domain.collection.models import CollectionStatus
from palgam_ai.domain.trend.interest import AttentionMeasurement, AttentionState, InterestObservation


def derive_attention(
    observations: Iterable[InterestObservation], *, as_of: date | None = None
) -> AttentionMeasurement:
    """Compare the latest two observations only when their measurement contract agrees.

    Search-provider indexes are relative interest signals, not sales, market size, or
    seasonally adjusted growth. The caller persists the result alongside both IDs.
    """

    ordered = tuple(sorted(observations, key=lambda item: (item.period_end, item.retrieved_at, item.observation_id)))
    if not ordered:
        return _result(AttentionState.UNOBSERVED)
    current = ordered[-1]
    if current.status is CollectionStatus.FAILED:
        return _result(AttentionState.COLLECTION_FAILED, current=current)
    if current.status is not CollectionStatus.COLLECTED or current.value is None:
        return _result(AttentionState.COLLECTION_INCOMPLETE, current=current)
    today = as_of or datetime.now(UTC).date()
    if current.period_end > today:
        return _result(AttentionState.INCOMPLETE_PERIOD, current=current)
    previous = ordered[:-1]
    if not previous:
        return _result(AttentionState.SNAPSHOT_ONLY, current=current)
    same_conditions = tuple(item for item in previous if item.comparison_key == current.comparison_key)
    compatible = tuple(
        item
        for item in same_conditions
        if (item.period_start, item.period_end) != (current.period_start, current.period_end)
    )
    if not compatible:
        if same_conditions:
            return _result(AttentionState.SNAPSHOT_ONLY, current=current)
        return _result(AttentionState.CONDITIONS_CHANGED, baseline=previous[-1], current=current)
    baseline = compatible[-1]
    if baseline.status is CollectionStatus.FAILED:
        return _result(AttentionState.COLLECTION_FAILED, baseline=baseline, current=current)
    if baseline.status is not CollectionStatus.COLLECTED or baseline.value is None:
        return _result(AttentionState.COLLECTION_INCOMPLETE, baseline=baseline, current=current)
    if baseline.period_end > today:
        return _result(AttentionState.INCOMPLETE_PERIOD, baseline=baseline, current=current)
    if baseline.value == 0:
        return _result(AttentionState.ZERO_BASELINE, baseline=baseline, current=current)
    return AttentionMeasurement(
        AttentionState.MEASURED,
        round((current.value - baseline.value) / baseline.value, 6),
        baseline.observation_id,
        current.observation_id,
        "RELATIVE_SEARCH_INTEREST",
        "NOT_SEASONALLY_ADJUSTED",
    )


def _result(
    state: AttentionState,
    *,
    baseline: InterestObservation | None = None,
    current: InterestObservation | None = None,
) -> AttentionMeasurement:
    return AttentionMeasurement(
        state,
        None,
        baseline.observation_id if baseline else None,
        current.observation_id if current else None,
        None,
        "NOT_SEASONALLY_ADJUSTED",
    )

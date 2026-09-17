from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime

import pytest

from palgam_ai.application.trend.derive_attention import derive_attention
from palgam_ai.domain.collection.models import CollectionStatus
from palgam_ai.domain.trend.interest import (
    AttentionState,
    InterestObservation,
    ObservationProvenance,
)
from palgam_ai.infrastructure.persistence.observation_history_store import FileObservationHistoryStore
from palgam_ai.infrastructure.persistence.run_layout import RunLayout


def observation(
    period_start: date,
    period_end: date,
    value: float | None,
    *,
    query_version: str = "query-v1",
    conditions_version: str = "conditions-v1",
    cohort_id: str = "fixture-cohort",
    observation_id: str | None = None,
    retrieved_at: datetime = datetime(2026, 9, 17, 12, 0, tzinfo=UTC),
    status: CollectionStatus = CollectionStatus.COLLECTED,
) -> InterestObservation:
    return InterestObservation(
        observation_id=observation_id or f"{period_start}:{query_version}:{conditions_version}",
        query="robot vacuum",
        query_version=query_version,
        conditions_version=conditions_version,
        normalization_version="provider-index-v1",
        period_start=period_start,
        period_end=period_end,
        value=value,
        status=status,
        retrieved_at=retrieved_at,
        source="fixture-search",
        source_method="historical_series",
        cohort_id=cohort_id,
    )


def test_single_completed_observation_is_snapshot_only_not_zero_growth() -> None:
    result = derive_attention((observation(date(2026, 7, 1), date(2026, 7, 31), 42),))

    assert result.state is AttentionState.SNAPSHOT_ONLY
    assert result.growth is None


def test_recollected_or_corrected_same_period_is_snapshot_only_not_measured() -> None:
    result = derive_attention(
        (
            observation(date(2026, 7, 1), date(2026, 7, 31), 42),
            observation(date(2026, 7, 1), date(2026, 7, 31), 43, observation_id="correction"),
        )
    )

    assert result.state is AttentionState.SNAPSHOT_ONLY
    assert result.growth is None


def test_latest_retrieval_wins_when_corrected_observations_share_a_period() -> None:
    result = derive_attention(
        (
            observation(date(2026, 4, 1), date(2026, 4, 30), 20, observation_id="baseline"),
            observation(
                date(2026, 7, 1),
                date(2026, 7, 31),
                30,
                observation_id="z-old",
                retrieved_at=datetime(2026, 9, 16, 12, 0, tzinfo=UTC),
            ),
            observation(
                date(2026, 7, 1),
                date(2026, 7, 31),
                40,
                observation_id="a-correction",
                retrieved_at=datetime(2026, 9, 17, 12, 0, tzinfo=UTC),
            ),
        )
    )

    assert result.current_observation_id == "a-correction"
    assert result.growth == 1.0


def test_same_conditions_and_completed_periods_produce_relative_interest_change() -> None:
    result = derive_attention(
        (
            observation(date(2026, 4, 1), date(2026, 6, 30), 20),
            observation(date(2026, 7, 1), date(2026, 9, 16), 30),
        )
    )

    assert result.state is AttentionState.MEASURED
    assert result.growth == 0.5
    assert result.baseline_observation_id == "2026-04-01:query-v1:conditions-v1"
    assert result.current_observation_id == "2026-07-01:query-v1:conditions-v1"
    assert result.interpretation == "RELATIVE_SEARCH_INTEREST"


def test_changed_query_or_conditions_is_not_compared() -> None:
    result = derive_attention(
        (
            observation(date(2026, 4, 1), date(2026, 6, 30), 20),
            observation(date(2026, 7, 1), date(2026, 9, 16), 30, query_version="query-v2"),
        )
    )

    assert result.state is AttentionState.CONDITIONS_CHANGED
    assert result.growth is None


def test_a_changed_intermediate_observation_does_not_hide_the_latest_compatible_baseline() -> None:
    result = derive_attention(
        (
            observation(date(2026, 1, 1), date(2026, 3, 31), 10),
            observation(date(2026, 4, 1), date(2026, 6, 30), 15, query_version="query-v2"),
            observation(date(2026, 7, 1), date(2026, 9, 16), 20),
        )
    )

    assert result.state is AttentionState.MEASURED
    assert result.baseline_observation_id == "2026-01-01:query-v1:conditions-v1"


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (CollectionStatus.FAILED, AttentionState.COLLECTION_FAILED),
        (CollectionStatus.PARTIAL, AttentionState.COLLECTION_INCOMPLETE),
    ],
)
def test_unsuccessful_latest_period_is_not_treated_as_zero_or_a_comparison(status, expected) -> None:
    result = derive_attention(
        (
            observation(date(2026, 4, 1), date(2026, 6, 30), 20),
            observation(date(2026, 7, 1), date(2026, 9, 16), None, status=status),
        )
    )

    assert result.state is expected
    assert result.growth is None


def test_zero_baseline_is_preserved_as_a_non_comparable_reason() -> None:
    result = derive_attention(
        (
            observation(date(2026, 4, 1), date(2026, 6, 30), 0),
            observation(date(2026, 7, 1), date(2026, 9, 16), 30),
        )
    )

    assert result.state is AttentionState.ZERO_BASELINE
    assert result.growth is None


def test_an_incomplete_calendar_period_is_never_used_even_when_collected() -> None:
    result = derive_attention(
        (
            observation(date(2026, 4, 1), date(2026, 6, 30), 20),
            observation(date(2026, 7, 1), date(2026, 9, 30), 30),
        ),
        as_of=date(2026, 9, 17),
    )

    assert result.state is AttentionState.INCOMPLETE_PERIOD
    assert result.growth is None


@pytest.mark.parametrize("value", (float("nan"), float("inf"), float("-inf")))
def test_non_finite_interest_value_is_rejected(value: float) -> None:
    with pytest.raises(ValueError, match="finite"):
        observation(date(2026, 7, 1), date(2026, 7, 31), value)


def test_naive_interest_retrieval_time_is_rejected() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        observation(date(2026, 7, 1), date(2026, 7, 31), 42, retrieved_at=datetime(2026, 9, 17, 12, 0))


def test_provenance_has_an_idempotency_key_that_changes_for_a_new_raw_hash_or_version() -> None:
    first = ObservationProvenance(
        source_run_id="run-a",
        source_url="https://example.com/a",
        collected_at=datetime(2026, 9, 17, 12, 0),
        published_at=None,
        raw_sha256="a" * 64,
        duplicate_key="url:a",
        input_version="input-v1",
        adjudication_version="adjudication-v1",
        model_version="model-v1",
        prompt_version="prompt-v1",
        rule_version="rule-v1",
        query_version="query-v1",
        comparison_group_version="group-v1",
        normalization_version="normalization-v1",
        change_reason="initial capture",
    )
    changed_raw = first.with_raw_sha256("b" * 64, "new response body")
    changed_rule = replace(first, rule_version="rule-v2", change_reason="rule revised")
    rerun = replace(first, source_run_id="run-b")

    assert first.idempotency_key != changed_raw.idempotency_key
    assert first.idempotency_key != changed_rule.idempotency_key
    assert first.idempotency_key == rerun.idempotency_key
    assert changed_raw.supersedes_key == first.idempotency_key


def test_provenance_store_keeps_versions_append_only_without_raw_content(tmp_path) -> None:
    record = ObservationProvenance(
        source_run_id="run-a",
        source_url="https://example.com/a",
        collected_at=datetime(2026, 9, 17, 12, 0),
        published_at=None,
        raw_sha256="a" * 64,
        duplicate_key="url:a",
        input_version="input-v1",
        adjudication_version=None,
        model_version=None,
        prompt_version=None,
        rule_version="rule-v1",
        query_version="query-v1",
        comparison_group_version=None,
        normalization_version="normalization-v1",
        change_reason="initial capture",
    )
    store = FileObservationHistoryStore(RunLayout(tmp_path, date(2026, 9, 17), "run-a"))

    first_path = store.save_if_absent(record)
    second_path = store.save_if_absent(record.with_raw_sha256("b" * 64, "content hash changed"))

    assert first_path != second_path
    assert len(tuple(first_path.parent.iterdir())) == 2
    assert "raw_content" not in second_path.read_text()


def test_provenance_store_converges_an_equivalent_rerun_without_overwriting_history(tmp_path) -> None:
    record = ObservationProvenance(
        source_run_id="run-a",
        source_url="https://example.com/a",
        collected_at=datetime(2026, 9, 17, 12, 0),
        published_at=None,
        raw_sha256="a" * 64,
        duplicate_key="url:a",
        input_version="input-v1",
        adjudication_version=None,
        model_version=None,
        prompt_version=None,
        rule_version="rule-v1",
        query_version=None,
        comparison_group_version=None,
        normalization_version=None,
        change_reason="initial capture",
    )
    first = FileObservationHistoryStore(RunLayout(tmp_path, date(2026, 9, 17), "run-a")).save_if_absent(record)
    rerun = FileObservationHistoryStore(RunLayout(tmp_path, date(2026, 9, 18), "run-b")).save_if_absent(
        replace(record, source_run_id="run-b")
    )

    assert first == rerun
    assert len(tuple(first.parent.iterdir())) == 1

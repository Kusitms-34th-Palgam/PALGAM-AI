from __future__ import annotations

import pytest

from palgam_ai.domain.collection.frontier import TopicObservation, aggregate_frontier_status
from palgam_ai.domain.collection.models import CollectionStatus


def _observation(status: CollectionStatus, slug: str = "cleaning") -> TopicObservation:
    return TopicObservation(slug, 0, f"https://www.instagram.com/popular/{slug}/", status)


def test_a_completed_run_is_collected_only_when_every_observation_was_collected() -> None:
    observations = (_observation(CollectionStatus.COLLECTED, "a"), _observation(CollectionStatus.COLLECTED, "b"))

    assert aggregate_frontier_status(observations, has_pending=False) is CollectionStatus.COLLECTED


def test_one_failed_observation_makes_a_completed_run_partial_rather_than_collected() -> None:
    observations = (_observation(CollectionStatus.COLLECTED, "a"), _observation(CollectionStatus.FAILED, "b"))

    assert aggregate_frontier_status(observations, has_pending=False) is CollectionStatus.PARTIAL


@pytest.mark.parametrize(
    "status",
    [
        CollectionStatus.ACCESS_BLOCKED,
        CollectionStatus.RATE_LIMITED,
        CollectionStatus.AUTH_REQUIRED,
        CollectionStatus.EMPTY,
        CollectionStatus.FAILED,
    ],
)
def test_a_homogeneous_terminal_status_survives_aggregation(status: CollectionStatus) -> None:
    # access_blocked and rate_limited drive different operator responses than failed.
    observations = (_observation(status, "a"), _observation(status, "b"))

    assert aggregate_frontier_status(observations, has_pending=False) is status


def test_mixed_failures_without_any_success_collapse_to_failed() -> None:
    observations = (
        _observation(CollectionStatus.ACCESS_BLOCKED, "a"),
        _observation(CollectionStatus.RATE_LIMITED, "b"),
    )

    assert aggregate_frontier_status(observations, has_pending=False) is CollectionStatus.FAILED


def test_a_run_with_queue_left_is_partial_regardless_of_observed_statuses() -> None:
    observations = (_observation(CollectionStatus.COLLECTED, "a"),)

    assert aggregate_frontier_status(observations, has_pending=True) is CollectionStatus.PARTIAL


def test_a_run_without_observations_is_empty() -> None:
    assert aggregate_frontier_status((), has_pending=False) is CollectionStatus.EMPTY

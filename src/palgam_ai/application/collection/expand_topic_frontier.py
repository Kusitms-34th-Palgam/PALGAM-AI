"""Bounded breadth-first expansion of saved public topic observations."""

from __future__ import annotations

from typing import Protocol

from palgam_ai.domain.collection.frontier import (
    FrontierQueueItem,
    FrontierRun,
    FrontierState,
    TopicObservation,
    aggregate_frontier_status,
)
from palgam_ai.domain.collection.models import CollectionStatus


class TopicPageCollector(Protocol):
    """Application boundary for a single saved-topic request."""

    def collect(self, slug: str, depth: int) -> TopicObservation:
        """Collect one topic without mutating frontier state."""


class TopicFrontierExpander:
    """Advance one checkpointed FIFO queue without re-requesting visited pages."""

    def __init__(self, collector: TopicPageCollector) -> None:
        self._collector = collector

    def expand(self, state: FrontierState, *, page_budget: int) -> FrontierRun:
        if page_budget < 0:
            raise ValueError("page_budget must not be negative")
        pending = list(state.pending)
        visited = set(state.visited_slugs)
        observations = list(state.observations)
        collected_count = 0

        while pending and collected_count < page_budget:
            item = pending.pop(0)
            if item.slug in visited:
                continue
            visited.add(item.slug)
            observation = self._collector.collect(item.slug, item.depth)
            if observation.slug != item.slug or observation.depth != item.depth:
                raise ValueError("topic collector returned a mismatched observation")
            observations.append(observation)
            collected_count += 1
            if observation.status is CollectionStatus.COLLECTED:
                _append_unseen(pending, visited, observation.adjacent_slugs, item.depth + 1)

        next_state = FrontierState(tuple(pending), frozenset(visited), tuple(observations))
        return FrontierRun(
            status=aggregate_frontier_status(next_state.observations, has_pending=bool(next_state.pending)),
            state=next_state,
            collected_count=collected_count,
            remaining_queue_count=len(next_state.pending),
        )


def _append_unseen(
    pending: list[FrontierQueueItem], visited: set[str], adjacent_slugs: tuple[str, ...], depth: int
) -> None:
    queued = {item.slug for item in pending}
    for slug in adjacent_slugs:
        if slug not in visited and slug not in queued:
            pending.append(FrontierQueueItem(slug, depth))
            queued.add(slug)

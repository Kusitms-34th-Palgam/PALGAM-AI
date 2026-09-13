"""Run and checkpoint public topic discovery without coupling it to a DB adapter."""

from __future__ import annotations

import time
from contextlib import AbstractContextManager
from typing import Protocol

from palgam_ai.domain.collection.frontier import DEFAULT_FRONTIER_SEEDS, FrontierQueueItem, FrontierRun, FrontierState
from palgam_ai.domain.collection.models import CollectionStatus
from palgam_ai.infrastructure.collection.instagram_frontier import TopicPageFetch


class CheckpointStore(Protocol):
    def lock(self) -> AbstractContextManager[None]: ...

    def load_state(self) -> FrontierState | None: ...

    def save_page(self, observation: object, raw_content: str | None) -> None: ...

    def save_run(self, run: FrontierRun) -> None: ...


class TopicPageFetcher(Protocol):
    def fetch(self, slug: str, depth: int) -> TopicPageFetch: ...


class CheckpointedTopicFrontierRun:
    """Advance the FIFO frontier and make every network response resumable on disk."""

    def __init__(self, fetcher: TopicPageFetcher, store: CheckpointStore, *, pace_seconds: float = 1.5) -> None:
        self._fetcher = fetcher
        self._store = store
        self._pace_seconds = pace_seconds

    def run(self, *, page_budget: int, seeds: tuple[str, ...] = DEFAULT_FRONTIER_SEEDS) -> FrontierRun:
        if page_budget < 0:
            raise ValueError("page_budget must not be negative")
        with self._store.lock():
            state = self._store.load_state() or FrontierState.new(seeds)
            pending = list(state.pending)
            visited = set(state.visited_slugs)
            observations = list(state.observations)
            calls = 0
            while pending and calls < page_budget:
                item = pending.pop(0)
                if item.slug in visited:
                    continue
                visited.add(item.slug)
                fetched = self._fetcher.fetch(item.slug, item.depth)
                observation = fetched.observation
                if observation.slug != item.slug or observation.depth != item.depth:
                    raise ValueError("topic fetcher returned a mismatched observation")
                self._store.save_page(observation, fetched.raw_content)
                observations.append(observation)
                calls += 1
                if observation.status is CollectionStatus.COLLECTED:
                    _append_unseen(pending, visited, observation.adjacent_slugs, item.depth + 1)
                run = _run(pending, visited, observations, calls)
                self._store.save_run(run)
                if pending and calls < page_budget and self._pace_seconds:
                    time.sleep(self._pace_seconds)
            run = _run(pending, visited, observations, calls)
            self._store.save_run(run)
            return run


def _append_unseen(
    pending: list[FrontierQueueItem], visited: set[str], adjacent_slugs: tuple[str, ...], depth: int
) -> None:
    queued = {item.slug for item in pending}
    for slug in adjacent_slugs:
        if slug not in visited and slug not in queued:
            pending.append(FrontierQueueItem(slug, depth))
            queued.add(slug)


def _run(pending: list[FrontierQueueItem], visited: set[str], observations: list[object], calls: int) -> FrontierRun:
    typed_observations = tuple(observations)
    status = CollectionStatus.PARTIAL if pending else CollectionStatus.EMPTY
    if not pending and any(getattr(item, "status", None) is CollectionStatus.COLLECTED for item in typed_observations):
        status = CollectionStatus.COLLECTED
    elif not pending and calls and status is CollectionStatus.EMPTY:
        status = CollectionStatus.FAILED
    return FrontierRun(
        status, FrontierState(tuple(pending), frozenset(visited), typed_observations), calls, len(pending)
    )

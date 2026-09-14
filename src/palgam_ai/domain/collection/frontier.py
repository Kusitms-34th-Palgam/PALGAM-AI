"""Pure state and observations for recommendation-topic frontier discovery."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from palgam_ai.domain.collection.models import CollectionStatus

DEFAULT_FRONTIER_SEEDS = ("home", "kitchen", "cleaning", "laundry", "pet", "storage", "gadget")


@dataclass(frozen=True, slots=True)
class FrontierQueueItem:
    """One unvisited topic in deterministic breadth-first order."""

    slug: str
    depth: int


@dataclass(frozen=True, slots=True)
class TopicObservation:
    """A bounded, non-authoritative observation from one public topic page."""

    slug: str
    depth: int
    requested_url: str
    status: CollectionStatus
    title: str | None = None
    display_summary: str | None = None
    post_codes: tuple[str, ...] = ()
    adjacent_slugs: tuple[str, ...] = ()
    content_sha256: str | None = None
    error_category: str | None = None


@dataclass(frozen=True, slots=True)
class FrontierState:
    """Checkpoint payload; persistence is supplied by the application boundary."""

    pending: tuple[FrontierQueueItem, ...] = ()
    visited_slugs: frozenset[str] = frozenset()
    observations: tuple[TopicObservation, ...] = ()

    @classmethod
    def new(cls, seeds: tuple[str, ...] = DEFAULT_FRONTIER_SEEDS) -> FrontierState:
        return cls(pending=tuple(FrontierQueueItem(slug, 0) for slug in seeds))


@dataclass(frozen=True, slots=True)
class FrontierRun:
    """Result of one bounded expansion, suitable for later persistence."""

    status: CollectionStatus
    state: FrontierState
    collected_count: int
    remaining_queue_count: int


def aggregate_frontier_status(
    observations: Iterable[TopicObservation], *, has_pending: bool
) -> CollectionStatus:
    """Report a completed run honestly; success never absorbs a failed observation.

    A run that collected some pages and failed others is `PARTIAL`, not `COLLECTED`.
    A run whose observations all share one terminal failure keeps that status, because
    `access_blocked` and `rate_limited` drive different operator responses than `failed`.
    """

    if has_pending:
        return CollectionStatus.PARTIAL
    statuses = {observation.status for observation in observations}
    if not statuses:
        return CollectionStatus.EMPTY
    if statuses == {CollectionStatus.COLLECTED}:
        return CollectionStatus.COLLECTED
    if CollectionStatus.COLLECTED in statuses:
        return CollectionStatus.PARTIAL
    if len(statuses) == 1:
        return statuses.pop()
    return CollectionStatus.FAILED

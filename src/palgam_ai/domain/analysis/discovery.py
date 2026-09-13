"""Discovery-only seeds that must not be mistaken for product candidates."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class DiscoverySeed:
    """A task hypothesis traced to one collected frontier topic.

    A seed is deliberately not a ``CandidateEntity``: it has no verified brand or
    model and therefore cannot be sent to scoring.
    """

    seed_id: str
    topic_slug: str
    topic_url: str
    household_task: str
    evidence_query: str
    status: str = "DISCOVERY_ONLY"

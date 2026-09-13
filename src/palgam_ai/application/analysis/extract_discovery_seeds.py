"""Create bounded, reviewable task seeds from saved frontier observations."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from palgam_ai.domain.analysis.discovery import DiscoverySeed
from palgam_ai.domain.collection.frontier import TopicObservation
from palgam_ai.domain.collection.models import CollectionStatus


@dataclass(frozen=True, slots=True)
class TopicSeedRule:
    """An explicit task pattern; topic matching never invents a product entity."""

    slug: str
    household_task: str
    evidence_query: str


DEFAULT_TOPIC_SEED_RULES = (
    TopicSeedRule(
        slug="washing-machine-drum-cleaning-powder",
        household_task="세탁조 세척",
        evidence_query="세탁기 통세척 세척 파우더 불편 구매 후기",
    ),
    TopicSeedRule(
        slug="how-to-clean-mold-in-shower",
        household_task="욕실 곰팡이 청소",
        evidence_query="욕실 곰팡이 청소 불편 제품 후기",
    ),
)


def extract_discovery_seeds(
    observations: Iterable[TopicObservation], *, rules: tuple[TopicSeedRule, ...] = DEFAULT_TOPIC_SEED_RULES
) -> tuple[DiscoverySeed, ...]:
    """Return only allowlisted task hypotheses whose source topic was collected.

    The explicit rules make the narrow pilot auditable and prevent noisy adjacent
    topic links from becoming seeds simply because they share a word with a task.
    """

    collected = {
        observation.slug: observation
        for observation in observations
        if observation.status is CollectionStatus.COLLECTED
    }
    seeds: list[DiscoverySeed] = []
    for rule in rules:
        observation = collected.get(rule.slug)
        if observation is None:
            continue
        seeds.append(
            DiscoverySeed(
                seed_id=f"topic:{rule.slug}",
                topic_slug=rule.slug,
                topic_url=observation.requested_url,
                household_task=rule.household_task,
                evidence_query=rule.evidence_query,
            )
        )
    return tuple(seeds)

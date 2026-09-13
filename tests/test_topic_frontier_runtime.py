from __future__ import annotations

from contextlib import nullcontext

from palgam_ai.application.collection.run_topic_frontier import CheckpointedTopicFrontierRun
from palgam_ai.domain.collection.frontier import FrontierState, TopicObservation
from palgam_ai.domain.collection.models import CollectionStatus
from palgam_ai.infrastructure.collection.instagram_frontier import TopicPageFetch


class Store:
    def __init__(self) -> None:
        self.state: FrontierState | None = None
        self.pages: list[tuple[TopicObservation, str | None]] = []
        self.runs = []

    def lock(self):
        return nullcontext()

    def load_state(self):
        return self.state

    def save_page(self, observation: TopicObservation, raw_content: str | None) -> None:
        self.pages.append((observation, raw_content))

    def save_run(self, run) -> None:
        self.state = run.state
        self.runs.append(run)


class Fetcher:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def fetch(self, slug: str, depth: int) -> TopicPageFetch:
        self.calls.append(slug)
        observation = TopicObservation(
            slug,
            depth,
            f"https://www.instagram.com/popular/{slug}/",
            CollectionStatus.COLLECTED,
            adjacent_slugs=("child",) if slug == "seed" else (),
        )
        return TopicPageFetch(observation, f"raw:{slug}")


def test_runtime_saves_each_raw_page_before_resumable_state_and_never_refetches() -> None:
    fetcher = Fetcher()
    store = Store()
    runner = CheckpointedTopicFrontierRun(fetcher, store, pace_seconds=0)

    first = runner.run(page_budget=1, seeds=("seed",))
    second = runner.run(page_budget=1, seeds=("seed",))

    assert fetcher.calls == ["seed", "child"]
    assert [raw for _, raw in store.pages] == ["raw:seed", "raw:child"]
    assert first.status is CollectionStatus.PARTIAL
    assert second.status is CollectionStatus.COLLECTED

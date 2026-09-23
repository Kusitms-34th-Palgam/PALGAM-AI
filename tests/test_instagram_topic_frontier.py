from __future__ import annotations

from palgam_ai.application.collection.expand_topic_frontier import TopicFrontierExpander
from palgam_ai.domain.collection.frontier import FrontierQueueItem, FrontierState, TopicObservation
from palgam_ai.domain.collection.models import CollectionStatus
from palgam_ai.infrastructure.collection.insane_search_result import MAX_UNTRUSTED_TEXT_BYTES
from palgam_ai.infrastructure.collection.instagram_frontier import (
    InsaneSearchTopicPageCollector,
    extract_adjacent_topics,
    extract_post_codes,
    extract_title_and_summary,
)


def test_extracts_only_observed_instagram_topic_pills_and_safe_page_fields() -> None:
    page = """# Kitchen Gadgets

    A platform display summary... 더 보기

    ## Related topics
    [valid](/popular/smart-kitchen/?utm_source=topic_pill)
    <a href="https://www.instagram.com/popular/Pet%20Care/?utm_source=topic_pill">valid two</a>
    [not a pill](/popular/ignored/)
    [wrong host](https://evil.example/popular/ignored/?utm_source=topic_pill)
    https://www.instagram.com/reel/ABCdef123/?x=1
    https://www.instagram.com/p/ZXcvbn456/
    """

    assert extract_adjacent_topics(page) == ("smart-kitchen", "pet care")
    assert extract_post_codes(page) == ("ABCdef123", "ZXcvbn456")
    assert extract_title_and_summary(page) == ("Kitchen Gadgets", "A platform display summary")


class StubCollector:
    def __init__(self, adjacent: dict[str, tuple[str, ...]]) -> None:
        self.adjacent = adjacent
        self.calls: list[tuple[str, int]] = []

    def collect(self, slug: str, depth: int) -> TopicObservation:
        self.calls.append((slug, depth))
        return TopicObservation(
            slug=slug,
            depth=depth,
            requested_url=f"https://www.instagram.com/popular/{slug}/",
            status=CollectionStatus.COLLECTED,
            adjacent_slugs=self.adjacent.get(slug, ()),
        )


def test_frontier_is_fifo_deduplicated_and_resume_never_refetches_a_saved_page() -> None:
    collector = StubCollector({"home": ("a", "b"), "kitchen": ("b", "c"), "a": ()})
    expander = TopicFrontierExpander(collector)
    initial = FrontierState(pending=(FrontierQueueItem("home", 0), FrontierQueueItem("kitchen", 0)))

    first = expander.expand(initial, page_budget=2)
    second = expander.expand(first.state, page_budget=1)

    assert collector.calls == [("home", 0), ("kitchen", 0), ("a", 1)]
    assert tuple(item.slug for item in first.state.pending) == ("a", "b", "c")
    assert tuple(item.slug for item in second.state.pending) == ("b", "c")
    assert first.status is CollectionStatus.PARTIAL


def test_frontier_marks_empty_only_after_the_saved_queue_is_exhausted() -> None:
    collector = StubCollector({"home": ()})
    result = TopicFrontierExpander(collector).expand(
        FrontierState(pending=(FrontierQueueItem("home", 0),)), page_budget=1
    )

    assert result.status is CollectionStatus.COLLECTED
    assert result.remaining_queue_count == 0
    assert result.state.visited_slugs == {"home"}


class EngineResult:
    def __init__(self, text: str, *, ok: bool = True, stop_reason: str = "success") -> None:
        self.ok = ok
        self.stop_reason = stop_reason
        self.text = text

    def to_untrusted_text(self) -> str:
        return self.text


class CurrentEngineResult:
    def __init__(self, content: str, *, ok: bool = True, verdict: str = "weak_ok") -> None:
        self.content = content
        self.ok = ok
        self.verdict = verdict


def test_insane_search_adapter_parses_engine_text_and_keeps_it_for_checkpointing() -> None:
    page = """# Kitchen Gadgets

    A display summary.

    ## Related
    [next](/popular/robot-vacuum/?utm_source=topic_pill)
    """
    calls: list[dict[str, object]] = []

    def fetch(_url: str, **kwargs: object) -> EngineResult:
        calls.append(kwargs)
        return EngineResult(page)

    fetched = InsaneSearchTopicPageCollector(fetch).fetch("kitchen", 0)

    assert fetched.raw_content == page
    assert fetched.observation.adjacent_slugs == ("robot-vacuum",)
    assert fetched.observation.display_summary == "A display summary."
    assert calls[0]["enable_playwright"] is False
    assert calls[0]["max_attempts"] == 12


def test_insane_search_adapter_marks_unrecognizable_engine_output_as_source_changed() -> None:
    observation = InsaneSearchTopicPageCollector(
        lambda _url, **_kwargs: EngineResult("unexpected landing page")
    ).collect("kitchen", 0)

    assert observation.status is CollectionStatus.FAILED
    assert observation.error_category == "source_changed"


def test_insane_search_adapter_accepts_current_engine_content_field() -> None:
    page = "[next](/popular/robot-vacuum/?utm_source=topic_pill)"

    fetched = InsaneSearchTopicPageCollector(lambda _url, **_kwargs: CurrentEngineResult(page)).fetch("kitchen", 0)

    assert fetched.observation.status is CollectionStatus.COLLECTED
    assert fetched.observation.adjacent_slugs == ("robot-vacuum",)


def test_insane_search_adapter_rejects_an_oversized_response() -> None:
    page = "x" * (MAX_UNTRUSTED_TEXT_BYTES + 1)

    fetched = InsaneSearchTopicPageCollector(lambda _url, **_kwargs: CurrentEngineResult(page)).fetch("kitchen", 0)

    assert fetched.observation.status is CollectionStatus.FAILED
    assert fetched.observation.error_category == "engine_failed"
    assert fetched.raw_content is None

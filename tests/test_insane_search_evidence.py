from __future__ import annotations

import hashlib

from palgam_ai.domain.collection.models import CollectionStatus
from palgam_ai.infrastructure.collection.insane_search_evidence import (
    InsaneSearchEvidenceCollector,
    extract_original_url_candidates,
)


class Result:
    def __init__(self, text: str, *, ok: bool = True, stop_reason: str = "success") -> None:
        self.text = text
        self.ok = ok
        self.stop_reason = stop_reason

    def to_untrusted_text(self) -> str:
        return self.text


class CurrentResult:
    def __init__(self, content: str, *, ok: bool = True, verdict: str = "weak_ok") -> None:
        self.content = content
        self.ok = ok
        self.verdict = verdict


def test_search_query_is_collected_only_through_the_engine() -> None:
    calls: list[tuple[str, dict[str, object]]] = []

    def fetch(url: str, **kwargs: object) -> Result:
        calls.append((url, kwargs))
        return Result("untrusted search response")

    result = InsaneSearchEvidenceCollector(fetch).collect_search("  Roborock   Saros Z70  ")

    assert result.status is CollectionStatus.COLLECTED
    assert result.requested_url == "https://search.naver.com/search.naver?query=Roborock+Saros+Z70"
    assert result.content_sha256 == hashlib.sha256(b"untrusted search response").hexdigest()
    assert calls[0][1]["enable_playwright"] is True
    assert calls[0][1]["max_attempts"] == 12


def test_original_url_is_admitted_before_engine_collection_and_search_surfaces_are_rejected() -> None:
    calls: list[str] = []
    collector = InsaneSearchEvidenceCollector(
        lambda url, **_kwargs: calls.append(url) or Result("original text"),
        resolve=lambda _host: ("8.8.8.8",),
    )

    rejected = collector.collect_original("https://search.naver.com/search.naver?query=test")
    collected = collector.collect_original("https://publisher.example/article?id=1#tracking")

    assert rejected.status is CollectionStatus.ACCESS_BLOCKED
    assert rejected.error_category == "url_rejected"
    assert collected.status is CollectionStatus.COLLECTED
    assert collected.requested_url == "https://publisher.example/article?id=1"
    assert calls == ["https://publisher.example/article?id=1"]


def test_private_or_non_https_original_url_never_reaches_the_engine() -> None:
    calls: list[str] = []
    collector = InsaneSearchEvidenceCollector(
        lambda url, **_kwargs: calls.append(url) or Result("unexpected"),
        resolve=lambda _host: ("127.0.0.1",),
    )

    private = collector.collect_original("https://internal.example/article")
    insecure = collector.collect_original("http://publisher.example/article")

    assert private.status is CollectionStatus.ACCESS_BLOCKED
    assert insecure.status is CollectionStatus.ACCESS_BLOCKED
    assert calls == []


def test_current_engine_result_uses_content_and_verdict() -> None:
    collector = InsaneSearchEvidenceCollector(lambda _url, **_kwargs: CurrentResult("current engine response"))

    result = collector.collect_search("fixture")

    assert result.status is CollectionStatus.COLLECTED
    assert result.text == "current engine response"
    assert result.engine_stop_reason == "success"


def test_encoded_search_links_are_decoded_without_fetching_them() -> None:
    text = (
        "href=https%3A%2F%2Fpublisher.example%2Farticle%2F123%3Fref%3Dsearch "
        "https://publisher.example/article/123?ref=search#fragment "
        "https%3A%2F%2Fimages.example%2Fimage.jpg"
        " https%3A%2F%2Fsearch.naver.com%2Fsearch.naver%3Fquery%3Dtest"
        " https%3A%2F%2Fads.naver.com%2Ftracking%2F123"
    )

    candidates = extract_original_url_candidates(text)

    assert candidates == ("https://publisher.example/article/123?ref=search",)

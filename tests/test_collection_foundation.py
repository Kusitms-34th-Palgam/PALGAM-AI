from __future__ import annotations

from dataclasses import dataclass

import pytest

from palgam_ai.application.collection.collect_sources import CollectionCoordinator
from palgam_ai.domain.collection.models import CollectionRequest, CollectionStatus, SourceCollectionResult
from palgam_ai.infrastructure.collection.fetch_policy import FetchPolicy, UrlRejection, validate_url
from palgam_ai.infrastructure.collection.source_registry import PUBLIC_API_SOURCES, audit_public_api_sources


@dataclass
class FakeCollector:
    source_id: str
    result: SourceCollectionResult | Exception
    calls: list[str]

    def collect(self, request: CollectionRequest) -> SourceCollectionResult:
        self.calls.append(self.source_id)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def test_public_api_registry_is_unique_and_has_no_analysis_semantics() -> None:
    audit_public_api_sources()

    assert {source.source_id for source in PUBLIC_API_SOURCES} == {
        "hn",
        "arxiv",
        "apple_app_store",
        "github",
        "hugging_face",
        "youtube",
        "naver_news",
        "naver_shopping",
    }
    assert all(not hasattr(source, "role") for source in PUBLIC_API_SOURCES)


def test_naver_sources_declare_separate_credential_namespaces() -> None:
    declared = {
        source.source_id: source.credential_environment_variables
        for source in PUBLIC_API_SOURCES
        if source.source_id.startswith("naver_")
    }

    assert declared == {
        "naver_news": ("NAVER_API_HUB_KEY_ID", "NAVER_API_HUB_KEY"),
        "naver_shopping": ("NAVER_DEVELOPERS_CLIENT_ID", "NAVER_DEVELOPERS_CLIENT_SECRET"),
    }


def test_collection_continues_after_a_source_failure_without_leaking_exception_text() -> None:
    request = CollectionRequest(queries=("dryer",), source_ids=("hn", "arxiv"))
    calls: list[str] = []
    coordinator = CollectionCoordinator(
        (
            FakeCollector("hn", RuntimeError("secret=https://token.example"), calls),
            FakeCollector("arxiv", SourceCollectionResult("arxiv", CollectionStatus.EMPTY), calls),
        )
    )

    run = coordinator.collect(request)

    assert calls == ["hn", "arxiv"]
    assert run.status is CollectionStatus.PARTIAL
    assert [result.status for result in run.source_results] == [CollectionStatus.FAILED, CollectionStatus.EMPTY]
    assert run.source_results[0].detail == "source collection failed"
    assert "token" not in run.source_results[0].detail


def test_collection_rejects_duplicate_or_unknown_sources_before_running() -> None:
    with pytest.raises(ValueError, match="unique"):
        CollectionRequest(queries=("dryer",), source_ids=("hn", "hn"))

    coordinator = CollectionCoordinator(())
    with pytest.raises(ValueError, match="not registered"):
        coordinator.collect(CollectionRequest(queries=("dryer",), source_ids=("hn",)))


def test_fetch_policy_rejects_credentialed_and_non_allowlisted_urls() -> None:
    policy = FetchPolicy(allowed_hosts=frozenset({"api.example.com"}), https_only=True)

    assert validate_url("https://api.example.com/v1/search", policy).allowed
    assert validate_url("http://api.example.com/v1/search", policy).reason is UrlRejection.HTTPS_REQUIRED
    assert validate_url("https://user:pass@api.example.com/v1/search", policy).reason is UrlRejection.INVALID_URL
    assert validate_url("https://private.example/v1/search", policy).reason is UrlRejection.NOT_ALLOWLISTED

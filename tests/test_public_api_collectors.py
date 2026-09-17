from __future__ import annotations

import json
from collections.abc import Callable
from urllib.parse import parse_qs, urlsplit

import pytest

from palgam_ai.domain.collection.models import CollectionRequest, CollectionStatus, SourceCollectionResult
from palgam_ai.infrastructure.collection.public_api_collectors import (
    HttpResponse,
    PublicApiCollector,
    collect_public_source,
)


class FixtureTransport:
    def __init__(self, handler: Callable[[str, dict[str, str]], HttpResponse]) -> None:
        self.handler = handler
        self.calls: list[tuple[str, dict[str, str]]] = []

    def __call__(self, url: str, *, headers: dict[str, str] | None = None, **_kwargs: object) -> HttpResponse:
        request_headers = {key.lower(): value for key, value in (headers or {}).items()}
        self.calls.append((url, request_headers))
        return self.handler(url, request_headers)


def response(payload: object, status: int = 200) -> HttpResponse:
    body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
    return HttpResponse(status, {"content-type": "application/json"}, body)


def test_hn_keeps_pagination_metrics_and_provenance() -> None:
    def handler(url: str, _headers: dict[str, str]) -> HttpResponse:
        page = int(parse_qs(urlsplit(url).query)["page"][0])
        if page == 0:
            return response(
                {
                    "nbPages": 2,
                    "hits": [
                        {
                            "objectID": "1",
                            "title": "Dryer discussion",
                            "url": "https://example.com/post#comments",
                            "story_text": "A compact dryer question",
                            "created_at": "2026-09-06T00:00:00Z",
                            "points": 8,
                            "num_comments": 3,
                        }
                    ],
                }
            )
        return response(
            {
                "nbPages": 2,
                "hits": [
                    {
                        "objectID": "2",
                        "story_title": "Another post",
                        "story_url": "https://news.ycombinator.com/item?id=2",
                        "points": 0,
                    }
                ],
            }
        )

    result = collect_public_source("hn", ("dryer",), max_pages=2, page_size=2, transport=FixtureTransport(handler))

    assert result["status"] == "collected"
    assert len(result["rows"]) == 2
    assert result["rows"][0]["metrics"] == {"points": 8, "comment_count": 3}
    assert result["rows"][0]["canonical_url"] == "https://news.ycombinator.com/item?id=1"
    assert result["rows"][0]["source_native"]["external_story_url"] == "https://example.com/post#comments"
    assert result["rows"][1]["provenance"]["page"] == 1


def test_rate_limit_preserves_prior_rows_and_stops_remaining_queries() -> None:
    def handler(url: str, _headers: dict[str, str]) -> HttpResponse:
        page = int(parse_qs(urlsplit(url).query)["page"][0])
        if page == 0:
            return response(
                {"nbPages": 2, "hits": [{"objectID": "1", "title": "First", "url": "https://example.com/1"}]}
            )
        return response({}, 429)

    transport = FixtureTransport(handler)
    result = collect_public_source("hn", ("first", "second"), max_pages=2, page_size=2, transport=transport)

    assert len(transport.calls) == 2
    assert result["status"] == "partial"
    assert [run["status"] for run in result["query_runs"]] == ["rate_limited", "rate_limited"]
    assert len(result["rows"]) == 1


def test_arxiv_apple_and_hugging_face_preserve_safe_native_observations() -> None:
    atom = b"""<?xml version="1.0"?>
    <feed xmlns="http://www.w3.org/2005/Atom">
      <entry>
        <id>http://arxiv.org/abs/2609.00001</id>
        <title>Household robotics</title>
        <summary>Robots for small tasks.</summary>
        <published>2026-09-01T00:00:00Z</published>
        <author><name>A. Researcher</name></author>
        <category term="cs.RO" />
      </entry>
    </feed>"""
    arxiv = collect_public_source(
        "arxiv",
        ("household robot",),
        transport=FixtureTransport(lambda _url, _headers: HttpResponse(200, {}, atom)),
    )
    apple = collect_public_source(
        "apple_app_store",
        ("dryer",),
        transport=FixtureTransport(
            lambda _url, _headers: response(
                {
                    "results": [
                        {
                            "trackName": "Drying helper",
                            "trackViewUrl": "https://apps.apple.com/kr/app/id7",
                            "price": 0,
                            "userRatingCount": 12,
                        }
                    ]
                }
            )
        ),
    )
    hugging_face = collect_public_source(
        "hugging_face",
        ("dryer",),
        transport=FixtureTransport(
            lambda _url, _headers: response(
                [{"id": "maker/dryer-model", "downloads": 101, "likes": 4, "pipeline_tag": "image-classification"}]
            )
        ),
    )

    assert arxiv["rows"][0]["source_native"]["authors"] == ["A. Researcher"]
    assert arxiv["rows"][0]["published_at"] == "2026-09-01T00:00:00Z"
    assert apple["rows"][0]["metrics"]["rating_count"] == 12
    assert hugging_face["rows"][0]["metrics"]["downloads"] == 101


def test_youtube_enrichment_and_naver_credentials_are_redacted() -> None:
    def youtube_handler(url: str, _headers: dict[str, str]) -> HttpResponse:
        if urlsplit(url).path.endswith("/search"):
            return response(
                {
                    "items": [
                        {
                            "id": {"videoId": "abc"},
                            "snippet": {
                                "title": "Dryer review",
                                "description": "Video description",
                                "publishedAt": "2026-09-05T00:00:00Z",
                            },
                        }
                    ]
                }
            )
        return response(
            {
                "items": [
                    {
                        "id": "abc",
                        "statistics": {"viewCount": "100", "likeCount": "8", "commentCount": "2"},
                        "contentDetails": {"duration": "PT2M"},
                    }
                ]
            }
        )

    youtube = collect_public_source(
        "youtube",
        ("dryer",),
        credentials={"YOUTUBE_API_KEY": "fixture-youtube-key"},
        transport=FixtureTransport(youtube_handler),
    )
    naver = collect_public_source(
        "naver_shopping",
        ("로봇청소기",),
        credentials={"NAVER_CLIENT_ID": "fixture-id", "NAVER_CLIENT_SECRET": "fixture-secret"},
        transport=FixtureTransport(
            lambda _url, headers: response(
                {
                    "total": 1,
                    "items": [
                        {
                            "title": "<b>로봇청소기</b> 본체",
                            "link": "https://search.shopping.naver.com/catalog/123",
                            "lprice": "399000",
                        }
                    ],
                }
            )
            if headers["x-naver-client-id"] == "fixture-id"
            else response({}, 401)
        ),
    )

    assert youtube["rows"][0]["metrics"] == {"view_count": 100, "like_count": 8, "comment_count": 2}
    assert youtube["rows"][0]["source_native"]["duration"] == "PT2M"
    assert naver["rows"][0]["title"] == "로봇청소기 본체"
    assert "fixture-secret" not in json.dumps(naver, ensure_ascii=False)
    assert "fixture-id" not in json.dumps(naver, ensure_ascii=False)


def test_youtube_paginates_search_and_enriches_each_page_within_the_request_bound() -> None:
    def handler(url: str, _headers: dict[str, str]) -> HttpResponse:
        parsed = urlsplit(url)
        parameters = parse_qs(parsed.query)
        if parsed.path.endswith("/search"):
            if parameters.get("pageToken") == ["second"]:
                return response({"items": [{"id": {"videoId": "two"}, "snippet": {"title": "Two"}}]})
            return response(
                {
                    "items": [{"id": {"videoId": "one"}, "snippet": {"title": "One"}}],
                    "nextPageToken": "second",
                }
            )
        video_id = parameters["id"][0]
        return response({"items": [{"id": video_id, "statistics": {"viewCount": "1"}}]})

    result = collect_public_source(
        "youtube",
        ("dryer",),
        max_pages=2,
        credentials={"YOUTUBE_API_KEY": "fixture-youtube-key"},
        transport=FixtureTransport(handler),
    )

    assert result["status"] == "collected"
    assert [row["source_native"]["video_id"] for row in result["rows"]] == ["one", "two"]
    assert [row["provenance"]["page"] for row in result["rows"]] == [0, 1]
    assert result["query_runs"][0]["pages"][-1]["next_page"] is False


@pytest.mark.parametrize("failed_endpoint", ["search", "videos"])
def test_youtube_later_page_failure_keeps_its_actual_page_number(failed_endpoint: str) -> None:
    def handler(url: str, _headers: dict[str, str]) -> HttpResponse:
        parsed = urlsplit(url)
        parameters = parse_qs(parsed.query)
        is_search = parsed.path.endswith("/search")
        is_second_page = parameters.get("pageToken") == ["second"]
        if (failed_endpoint == "search" and is_search and is_second_page) or (
            failed_endpoint == "videos" and not is_search and parameters["id"] == ["two"]
        ):
            return response({}, 429)
        if is_search:
            if is_second_page:
                return response({"items": [{"id": {"videoId": "two"}, "snippet": {"title": "Two"}}]})
            return response(
                {
                    "items": [{"id": {"videoId": "one"}, "snippet": {"title": "One"}}],
                    "nextPageToken": "second",
                }
            )
        return response({"items": [{"id": parameters["id"][0], "statistics": {"viewCount": "1"}}]})

    result = collect_public_source(
        "youtube",
        ("dryer",),
        max_pages=2,
        credentials={"YOUTUBE_API_KEY": "fixture-youtube-key"},
        transport=FixtureTransport(handler),
    )

    assert result["status"] == "partial"
    assert result["query_runs"][0]["pages"][-1]["page"] == 1


def test_missing_required_credentials_and_untrusted_failures_are_safe() -> None:
    missing = collect_public_source("youtube", ("dryer",), credentials={})

    assert missing["status"] == "auth_required"
    assert missing["rows"] == []

    secret = "fixture-secret-123"
    transport = FixtureTransport(lambda _url, _headers: response({"message": secret}, 401))
    result = collect_public_source("github", ("dryer",), credentials={"GITHUB_TOKEN": secret}, transport=transport)

    assert result["status"] == "auth_required"
    assert secret not in json.dumps(result)
    assert transport.calls[0][1]["authorization"] == f"Bearer {secret}"


def test_input_bounds_and_unknown_sources_are_rejected_before_request() -> None:
    transport = FixtureTransport(lambda _url, _headers: response({"hits": []}))

    for source, max_pages, page_size in (("unknown", 1, 1), ("hn", 0, 1), ("hn", 1, 51)):
        try:
            collect_public_source(source, ("x",), max_pages=max_pages, page_size=page_size, transport=transport)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid request was accepted")
    assert transport.calls == []


def test_public_api_collector_returns_only_safe_source_status() -> None:
    collector = PublicApiCollector(
        "hn",
        collect=lambda *_args, **_kwargs: {"status": "collected", "rows": [{"secret": "not returned"}]},
    )

    result = collector.collect(CollectionRequest(queries=("dryer",), source_ids=("hn",)))

    assert result == SourceCollectionResult("hn", CollectionStatus.COLLECTED, "hn collected")

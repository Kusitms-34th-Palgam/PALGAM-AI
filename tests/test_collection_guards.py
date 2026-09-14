from __future__ import annotations

import json
from collections.abc import Callable
from urllib.parse import parse_qs, urlsplit

import pytest

from palgam_ai.cli import main
from palgam_ai.infrastructure.collection.candidate_extractor import _tasks_for
from palgam_ai.infrastructure.collection.instagram_frontier import extract_adjacent_topics
from palgam_ai.infrastructure.collection.public_api_collectors import HttpResponse, collect_public_source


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


def test_an_air_fryer_is_a_kitchen_task_and_not_an_air_quality_task() -> None:
    tasks = _tasks_for("Ninja Air Fryer review")

    assert "주방" in tasks
    assert "공기" not in tasks


def test_an_air_purifier_is_still_an_air_quality_task() -> None:
    assert "공기" in _tasks_for("Levoit air purifier review")


def test_a_protocol_relative_link_to_another_host_is_not_added_to_the_frontier() -> None:
    foreign = '<a href="//evil.example/popular/injected/?utm_source=topic_pill">x</a>'
    same_host = '<a href="/popular/cleaning/?utm_source=topic_pill">y</a>'

    assert extract_adjacent_topics(foreign) == ()
    assert extract_adjacent_topics(same_host) == ("cleaning",)


@pytest.mark.parametrize("limit", [1.5, "3", None])
def test_non_integer_pagination_limits_are_rejected_as_value_errors(limit: object) -> None:
    with pytest.raises(ValueError):
        collect_public_source("hn", ("robot vacuum",), max_pages=limit)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        collect_public_source("hn", ("robot vacuum",), page_size=limit)  # type: ignore[arg-type]


def test_a_repeated_source_is_a_cli_usage_error_rather_than_a_traceback() -> None:
    with pytest.raises(SystemExit):
        main(["collect", "--query", "robot vacuum", "--source", "hn", "--source", "hn"])


def test_an_arxiv_rate_limit_is_preserved_and_stops_the_remaining_queries() -> None:
    def handler(_url: str, _headers: dict[str, str]) -> HttpResponse:
        return HttpResponse(429, {"retry-after": "60"}, b"")

    transport = FixtureTransport(handler)

    result = collect_public_source("arxiv", ("robot vacuum", "air purifier"), transport=transport)

    assert result["status"] == "rate_limited"
    assert [run["status"] for run in result["query_runs"]] == ["rate_limited", "rate_limited"]
    # The second query must not reach the network while the source is rate limited.
    assert len(transport.calls) == 1


def test_a_failed_youtube_metrics_request_is_not_reported_as_a_full_collection() -> None:
    search_payload = {
        "items": [
            {
                "id": {"videoId": "abc123"},
                "snippet": {"title": "청소기 리뷰", "description": "요약", "publishedAt": "2026-09-06T00:00:00Z"},
            }
        ]
    }

    def handler(url: str, _headers: dict[str, str]) -> HttpResponse:
        if "/videos?" in url:
            return HttpResponse(429, {"retry-after": "30"}, b"")
        return response(search_payload)

    result = collect_public_source(
        "youtube",
        ("robot vacuum",),
        credentials={"YOUTUBE_API_KEY": "key"},
        transport=FixtureTransport(handler),
    )

    assert result["query_runs"][0]["status"] == "rate_limited"
    assert result["status"] == "partial"


def test_the_caller_page_size_limit_reaches_every_adapter() -> None:
    seen: list[int] = []

    def handler(url: str, _headers: dict[str, str]) -> HttpResponse:
        seen.append(int(parse_qs(urlsplit(url).query)["max_results"][0]))
        return HttpResponse(200, {}, b"<feed xmlns='http://www.w3.org/2005/Atom'></feed>")

    collect_public_source("arxiv", ("robot vacuum",), page_size=3, transport=FixtureTransport(handler))

    assert seen == [3]

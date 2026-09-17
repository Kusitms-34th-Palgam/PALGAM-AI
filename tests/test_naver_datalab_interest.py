from __future__ import annotations

import json
from datetime import UTC, date, datetime

from palgam_ai.application.trend.derive_attention import derive_attention
from palgam_ai.domain.collection.models import CollectionStatus
from palgam_ai.infrastructure.collection.naver_datalab_interest import (
    InterestHttpResponse,
    NaverDataLabInterestCollector,
    NaverDataLabRequest,
)


def request() -> NaverDataLabRequest:
    return NaverDataLabRequest(
        "로봇청소기",
        "query-v1",
        ("로봇청소기",),
        date(2026, 4, 1),
        date(2026, 6, 30),
        "month",
        device="mo",
    )


def fixture_transport(*, status: int = 200, payload: object | None = None):
    captured: dict[str, object] = {}

    def transport(url, *, body, headers, timeout, max_bytes):
        captured.update(url=url, body=json.loads(body), headers=headers, timeout=timeout, max_bytes=max_bytes)
        return InterestHttpResponse(status, json.dumps(payload if payload is not None else {}).encode())

    return transport, captured


def response(data: list[dict[str, object]], *, end_date: str = "2026-06-30", keywords: list[str] | None = None):
    return {
        "startDate": "2026-04-01",
        "endDate": end_date,
        "timeUnit": "month",
        "results": [{"title": "로봇청소기", "keywords": keywords or ["로봇청소기"], "data": data}],
    }


def test_monthly_historical_series_preserves_request_conditions_and_raw_hash() -> None:
    transport, captured = fixture_transport(
        payload=response(
            [
                {"period": "2026-04-01", "ratio": 20.0},
                {"period": "2026-05-01", "ratio": 30.0},
                {"period": "2026-06-01", "ratio": 25.0},
            ]
        )
    )
    collector = NaverDataLabInterestCollector(
        "https://fixture.example/v1/datalab/search", client_id="id", client_secret="secret", transport=transport
    )

    fetched = collector.collect(request(), retrieved_at=datetime(2026, 7, 1, tzinfo=UTC))

    assert fetched.status is CollectionStatus.COLLECTED
    assert [item.period_end for item in fetched.observations] == [
        date(2026, 4, 30),
        date(2026, 5, 31),
        date(2026, 6, 30),
    ]
    assert all(item.conditions_version == request().conditions_version for item in fetched.observations)
    assert all(item.source_method == "historical_series" for item in fetched.observations)
    assert {item.cohort_id for item in fetched.observations} == {fetched.raw_sha256}
    assert fetched.raw_sha256 is not None
    assert captured["body"] == request().request_body()
    assert captured["headers"] == {
        "Content-Type": "application/json",
        "X-Naver-Client-Id": "id",
        "X-Naver-Client-Secret": "secret",
    }


def test_missing_credentials_and_http_failures_are_not_converted_to_zero_interest() -> None:
    missing = NaverDataLabInterestCollector("https://fixture.example", client_id=None, client_secret=None)
    limited_transport, _ = fixture_transport(status=429)
    limited = NaverDataLabInterestCollector(
        "https://fixture.example", client_id="id", client_secret="secret", transport=limited_transport
    )

    assert missing.collect(request()).status is CollectionStatus.AUTH_REQUIRED
    assert limited.collect(request()).status is CollectionStatus.RATE_LIMITED
    assert not missing.collect(request()).observations


def test_a_different_lookup_window_is_a_different_normalization_condition() -> None:
    extended = NaverDataLabRequest(
        "로봇청소기",
        "query-v1",
        ("로봇청소기",),
        date(2026, 1, 1),
        date(2026, 6, 30),
        "month",
        device="mo",
    )

    assert extended.conditions_version != request().conditions_version


def test_observations_from_different_responses_are_not_comparable_even_with_same_request() -> None:
    first_transport, _ = fixture_transport(
        payload=response([{"period": "2026-04-01", "ratio": 20.0}])
    )
    second_transport, _ = fixture_transport(
        payload=response([{"period": "2026-05-01", "ratio": 30.0}])
    )
    first = NaverDataLabInterestCollector(
        "https://fixture.example", client_id="id", client_secret="secret", transport=first_transport
    ).collect(request(), retrieved_at=datetime(2026, 7, 1, tzinfo=UTC))
    second = NaverDataLabInterestCollector(
        "https://fixture.example", client_id="id", client_secret="secret", transport=second_transport
    ).collect(request(), retrieved_at=datetime(2026, 7, 1, tzinfo=UTC))

    measurement = derive_attention(first.observations + second.observations)

    assert measurement.growth is None
    assert first.observations[0].cohort_id != second.observations[0].cohort_id


def test_same_period_from_different_response_cohorts_has_a_distinct_observation_id() -> None:
    first_transport, _ = fixture_transport(payload=response([{"period": "2026-04-01", "ratio": 20.0}]))
    second_transport, _ = fixture_transport(payload=response([{"period": "2026-04-01", "ratio": 30.0}]))
    first = NaverDataLabInterestCollector(
        "https://fixture.example", client_id="id", client_secret="secret", transport=first_transport
    ).collect(request())
    second = NaverDataLabInterestCollector(
        "https://fixture.example", client_id="id", client_secret="secret", transport=second_transport
    ).collect(request())

    assert first.observations[0].observation_id != second.observations[0].observation_id


def test_default_transport_rejects_non_official_endpoint_before_sending_credentials() -> None:
    collector = NaverDataLabInterestCollector(
        "http://untrusted.example/v1/datalab/search", client_id="id", client_secret="secret"
    )

    fetched = collector.collect(request())

    assert fetched.status is CollectionStatus.FAILED
    assert fetched.error_category == "endpoint_not_allowed"


def test_mismatched_or_invalid_response_is_failed_without_preserving_untrusted_body() -> None:
    transport, _ = fixture_transport(payload=response([], keywords=["다른 검색어"]))
    collector = NaverDataLabInterestCollector(
        "https://fixture.example", client_id="id", client_secret="secret", transport=transport
    )

    fetched = collector.collect(request())

    assert fetched.status is CollectionStatus.FAILED
    assert fetched.raw_content is None
    assert fetched.error_category == "invalid_response"


def test_partial_calendar_period_is_preserved_and_not_marked_collected() -> None:
    partial_request = NaverDataLabRequest(
        "로봇청소기",
        "query-v1",
        ("로봇청소기",),
        date(2026, 4, 1),
        date(2026, 6, 17),
        "month",
        device="mo",
    )
    transport, _ = fixture_transport(
        payload=response([{"period": "2026-06-01", "ratio": 25.0}], end_date="2026-06-17")
    )
    collector = NaverDataLabInterestCollector(
        "https://fixture.example", client_id="id", client_secret="secret", transport=transport
    )

    fetched = collector.collect(partial_request)

    assert fetched.status is CollectionStatus.PARTIAL
    assert fetched.observations[0].status is CollectionStatus.PARTIAL
    assert fetched.observations[0].period_end == date(2026, 6, 30)


def test_response_conditions_must_match_the_request_before_ratio_is_accepted() -> None:
    transport, _ = fixture_transport(payload=response([], end_date="2026-05-31"))
    collector = NaverDataLabInterestCollector(
        "https://fixture.example", client_id="id", client_secret="secret", transport=transport
    )

    fetched = collector.collect(request())

    assert fetched.status is CollectionStatus.FAILED
    assert fetched.error_category == "invalid_response"


def test_missing_result_fields_are_an_invalid_response_not_an_uncaught_exception() -> None:
    transport, _ = fixture_transport(payload=response([{"period": "2026-04-01"}]))
    collector = NaverDataLabInterestCollector(
        "https://fixture.example", client_id="id", client_secret="secret", transport=transport
    )

    fetched = collector.collect(request())

    assert fetched.status is CollectionStatus.FAILED
    assert fetched.error_category == "invalid_response"


def test_bool_and_non_numeric_ratio_are_rejected_as_invalid_response() -> None:
    for ratio in (True, None):
        transport, _ = fixture_transport(payload=response([{"period": "2026-04-01", "ratio": ratio}]))
        collector = NaverDataLabInterestCollector(
            "https://fixture.example", client_id="id", client_secret="secret", transport=transport
        )

        fetched = collector.collect(request())

        assert fetched.status is CollectionStatus.FAILED
        assert fetched.error_category == "invalid_response"


def test_numeric_string_ratio_is_accepted_for_the_legacy_datalab_response_contract() -> None:
    transport, _ = fixture_transport(payload=response([{"period": "2026-04-01", "ratio": "25.0"}]))
    collector = NaverDataLabInterestCollector(
        "https://fixture.example", client_id="id", client_secret="secret", transport=transport
    )

    fetched = collector.collect(request())

    assert fetched.status is CollectionStatus.COLLECTED
    assert fetched.observations[0].value == 25.0

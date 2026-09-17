"""Naver DataLab search-interest adapter with an injected, fixture-friendly transport."""

from __future__ import annotations

import hashlib
import json
import math
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from palgam_ai.domain.collection.models import CollectionStatus
from palgam_ai.domain.trend.interest import InterestObservation

MAX_RESPONSE_BYTES = 2_000_000
DEFAULT_TIMEOUT_SECONDS = 15.0
NAVER_DATALAB_SEARCH_ENDPOINT = "https://openapi.naver.com/v1/datalab/search"


@dataclass(frozen=True, slots=True)
class NaverDataLabRequest:
    """One immutable query group; its conditions are hashed for comparison safety."""

    query: str
    query_version: str
    keywords: tuple[str, ...]
    start_date: date
    end_date: date
    time_unit: str
    device: str | None = None
    gender: str | None = None
    ages: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.query or not self.query_version or not self.keywords:
            raise ValueError("query, query version, and at least one keyword are required")
        if len(self.keywords) > 20 or len(set(self.keywords)) != len(self.keywords):
            raise ValueError("keywords must be unique and contain at most 20 values")
        if self.end_date < self.start_date or self.time_unit not in {"date", "week", "month"}:
            raise ValueError("date range or time unit is invalid")
        if self.device not in {None, "pc", "mo"} or self.gender not in {None, "m", "f"}:
            raise ValueError("device or gender is invalid")

    @property
    def conditions_version(self) -> str:
        payload = json.dumps(self._conditions(), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return f"naver-datalab:{hashlib.sha256(payload.encode()).hexdigest()[:16]}"

    def request_body(self) -> dict[str, object]:
        payload: dict[str, object] = {
            "startDate": self.start_date.isoformat(),
            "endDate": self.end_date.isoformat(),
            "timeUnit": self.time_unit,
            "keywordGroups": [{"groupName": self.query, "keywords": list(self.keywords)}],
        }
        if self.device:
            payload["device"] = self.device
        if self.gender:
            payload["gender"] = self.gender
        if self.ages:
            payload["ages"] = list(self.ages)
        return payload

    def _conditions(self) -> dict[str, object]:
        return {
            "ages": self.ages,
            "device": self.device,
            "end_date": self.end_date.isoformat(),
            "gender": self.gender,
            "keywords": self.keywords,
            "source": "naver_datalab_search",
            "start_date": self.start_date.isoformat(),
            "time_unit": self.time_unit,
        }


@dataclass(frozen=True, slots=True)
class InterestHttpResponse:
    status: int
    body: bytes


@dataclass(frozen=True, slots=True)
class NaverDataLabFetch:
    status: CollectionStatus
    observations: tuple[InterestObservation, ...]
    raw_content: str | None
    raw_sha256: str | None
    error_category: str | None


class NaverDataLabInterestCollector:
    """Call the explicitly configured DataLab endpoint without exposing credentials."""

    def __init__(
        self,
        endpoint: str,
        *,
        client_id: str | None,
        client_secret: str | None,
        transport: Callable[..., InterestHttpResponse] | None = None,
    ) -> None:
        self._endpoint = endpoint
        self._client_id = client_id
        self._client_secret = client_secret
        self._transport = transport

    def collect(self, request: NaverDataLabRequest, *, retrieved_at: datetime | None = None) -> NaverDataLabFetch:
        if not self._client_id or not self._client_secret:
            return NaverDataLabFetch(CollectionStatus.AUTH_REQUIRED, (), None, None, "credentials_missing")
        if self._transport is None and self._endpoint != NAVER_DATALAB_SEARCH_ENDPOINT:
            return NaverDataLabFetch(CollectionStatus.FAILED, (), None, None, "endpoint_not_allowed")
        body = json.dumps(request.request_body(), ensure_ascii=False, separators=(",", ":")).encode()
        try:
            response = (self._transport or _post)(
                self._endpoint,
                body=body,
                headers={
                    "Content-Type": "application/json",
                    "X-Naver-Client-Id": self._client_id,
                    "X-Naver-Client-Secret": self._client_secret,
                },
                timeout=DEFAULT_TIMEOUT_SECONDS,
                max_bytes=MAX_RESPONSE_BYTES,
            )
        except (OSError, TimeoutError):
            return NaverDataLabFetch(CollectionStatus.FAILED, (), None, None, "network_error")
        if response.status == 429:
            return NaverDataLabFetch(CollectionStatus.RATE_LIMITED, (), None, None, "rate_limited")
        if response.status in {401, 403}:
            return NaverDataLabFetch(CollectionStatus.AUTH_REQUIRED, (), None, None, "authentication_failed")
        if response.status != 200 or len(response.body) > MAX_RESPONSE_BYTES:
            return NaverDataLabFetch(CollectionStatus.FAILED, (), None, None, "response_failed")
        try:
            raw_content = response.body.decode("utf-8")
            payload = json.loads(raw_content)
            observations = _observations(
                request,
                payload,
                retrieved_at or datetime.now(UTC),
                cohort_id=hashlib.sha256(response.body).hexdigest(),
            )
        except (UnicodeDecodeError, json.JSONDecodeError, KeyError, OverflowError, TypeError, ValueError):
            return NaverDataLabFetch(CollectionStatus.FAILED, (), None, None, "invalid_response")
        if not observations:
            status = CollectionStatus.EMPTY
        elif any(item.status is CollectionStatus.PARTIAL for item in observations):
            status = CollectionStatus.PARTIAL
        else:
            status = CollectionStatus.COLLECTED
        return NaverDataLabFetch(
            status,
            observations,
            raw_content,
            hashlib.sha256(response.body).hexdigest(),
            None,
        )


def _observations(
    request: NaverDataLabRequest, payload: object, retrieved_at: datetime, *, cohort_id: str
) -> tuple[InterestObservation, ...]:
    if not isinstance(payload, dict) or not isinstance(payload.get("results"), list) or len(payload["results"]) != 1:
        raise ValueError("expected one DataLab result group")
    result = payload["results"][0]
    if (
        payload.get("startDate") != request.start_date.isoformat()
        or payload.get("endDate") != request.end_date.isoformat()
        or payload.get("timeUnit") != request.time_unit
        or not isinstance(result, dict)
        or result.get("title") != request.query
        or tuple(result.get("keywords", ())) != request.keywords
        or not isinstance(result.get("data"), list)
    ):
        raise ValueError("DataLab result does not match request")
    values: list[InterestObservation] = []
    for item in result["data"]:
        if not isinstance(item, dict):
            raise ValueError("DataLab period is invalid")
        period_start = date.fromisoformat(str(item["period"]))
        raw_ratio = item["ratio"]
        if isinstance(raw_ratio, bool) or not isinstance(raw_ratio, int | float | str):
            raise ValueError("DataLab ratio is not numeric")
        ratio = float(raw_ratio)
        if not math.isfinite(ratio) or ratio < 0:
            raise ValueError("DataLab ratio is invalid")
        period_end = _period_end(period_start, request.time_unit)
        if period_start < request.start_date or period_start > request.end_date:
            raise ValueError("DataLab period is outside request range")
        status = CollectionStatus.COLLECTED if period_end <= request.end_date else CollectionStatus.PARTIAL
        observation_id = hashlib.sha256(
            f"{request.query_version}|{request.conditions_version}|{cohort_id}|{period_start.isoformat()}".encode()
        ).hexdigest()
        values.append(
            InterestObservation(
                observation_id,
                request.query,
                request.query_version,
                request.conditions_version,
                "naver-datalab-ratio-v1",
                period_start,
                period_end,
                ratio,
                status,
                retrieved_at,
                "naver_datalab_search",
                "historical_series",
                cohort_id,
            )
        )
    return tuple(values)


def _period_end(period_start: date, time_unit: str) -> date:
    if time_unit == "date":
        return period_start
    if time_unit == "week":
        return period_start + timedelta(days=6)
    next_month = date(period_start.year + (period_start.month == 12), period_start.month % 12 + 1, 1)
    return next_month - timedelta(days=1)


def _post(
    endpoint: str,
    *,
    body: bytes,
    headers: Mapping[str, str],
    timeout: float,
    max_bytes: int,
) -> InterestHttpResponse:
    request = urllib.request.Request(endpoint, data=body, headers=dict(headers), method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            content = response.read(max_bytes + 1)
            return InterestHttpResponse(response.getcode(), content)
    except urllib.error.HTTPError as error:
        return InterestHttpResponse(error.code, error.read(max_bytes + 1))

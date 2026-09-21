"""Bounded public API collection adapters.

This module intentionally returns normalized observations only.  Persistence and analysis
remain in their respective layers, and fixture transports keep the required CI path offline.
"""

from __future__ import annotations

import json
import math
import os
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from html import unescape
from typing import Any, NamedTuple

from palgam_ai.domain.collection.models import CollectionRequest, CollectionStatus, SourceCollectionResult

SUPPORTED_SOURCES = frozenset(
    {"hn", "arxiv", "apple_app_store", "github", "hugging_face", "youtube", "naver_news", "naver_shopping"}
)
MAX_PAGES = 5
MAX_PAGE_SIZE = 50
NAVER_NEWS_MAX_PAGE_SIZE = 100
MAX_RESPONSE_BYTES = 2_000_000
DEFAULT_TIMEOUT_SECONDS = 15.0
DEFAULT_PACE_SECONDS = 0.10
NAVER_API_HUB_BASE_URL = "https://naverapihub.apigw.ntruss.com/search/v1"
NAVER_KEY_ID_VARIABLES = ("NAVER_API_HUB_KEY_ID", "NAVER_CLIENT_ID")
NAVER_KEY_VARIABLES = ("NAVER_API_HUB_KEY", "NAVER_CLIENT_SECRET")
NAVER_DEVELOPERS_BASE_URL = "https://openapi.naver.com/v1/search"
NAVER_DEVELOPERS_KEY_ID_VARIABLES = ("NAVER_DEVELOPERS_CLIENT_ID",)
NAVER_DEVELOPERS_KEY_VARIABLES = ("NAVER_DEVELOPERS_CLIENT_SECRET",)
NAVER_API_HUB_SOURCES = frozenset({"naver_news"})
NAVER_DEVELOPERS_SOURCES = frozenset({"naver_shopping"})
CREDENTIAL_VARIABLES = (
    "GITHUB_TOKEN",
    "HF_TOKEN",
    "YOUTUBE_API_KEY",
    *NAVER_KEY_ID_VARIABLES,
    *NAVER_KEY_VARIABLES,
    *NAVER_DEVELOPERS_KEY_ID_VARIABLES,
    *NAVER_DEVELOPERS_KEY_VARIABLES,
)


class HttpResponse(NamedTuple):
    status: int
    headers: Mapping[str, str]
    body: bytes


class ResponseTooLargeError(Exception):
    """A response crossed the adapter's explicit byte cap."""


class TransportFailure(Exception):
    """A stable network error category that never exposes a URL or credentials."""

    def __init__(self, kind: str) -> None:
        self.kind = kind
        super().__init__(kind)


class PublicApiCollector:
    """Application-facing source adapter that exposes only a safe run status."""

    def __init__(
        self,
        source_id: str,
        *,
        credentials: Mapping[str, str] | None = None,
        collect: Callable[..., dict[str, object]] | None = None,
    ) -> None:
        if source_id not in SUPPORTED_SOURCES:
            raise ValueError(f"unsupported public API source: {source_id}")
        self.source_id = source_id
        self._credentials = dict(credentials or {})
        self._collect = collect or collect_public_source

    def collect(self, request: CollectionRequest) -> SourceCollectionResult:
        """Call one source while keeping rows and credentials outside the CLI result."""

        outcome = self._collect(self.source_id, request.queries, credentials=self._credentials)
        try:
            status = CollectionStatus(str(outcome["status"]))
        except (KeyError, TypeError, ValueError):
            return SourceCollectionResult(self.source_id, CollectionStatus.FAILED, "source returned invalid status")
        return SourceCollectionResult(self.source_id, status, _safe_detail(self.source_id, status.value))


def configured_public_api_collectors() -> tuple[PublicApiCollector, ...]:
    """Construct all registered public API sources from the current environment only."""

    credentials = {
        key: value
        for key in CREDENTIAL_VARIABLES
        if (value := os.getenv(key))
    }
    return tuple(PublicApiCollector(source_id, credentials=credentials) for source_id in sorted(SUPPORTED_SOURCES))


class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> None:
        return None


def _default_transport(
    url: str,
    *,
    headers: Mapping[str, str] | None = None,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    max_bytes: int = MAX_RESPONSE_BYTES,
) -> HttpResponse:
    request_headers = {
        "Accept": "application/json, application/atom+xml",
        "User-Agent": "palgam-ai/0.1",
        **(headers or {}),
    }
    request = urllib.request.Request(url, headers=request_headers)
    try:
        with urllib.request.build_opener(NoRedirectHandler).open(request, timeout=timeout) as response:
            body = response.read(max_bytes + 1)
            if len(body) > max_bytes:
                raise ResponseTooLargeError
            return HttpResponse(int(getattr(response, "status", response.getcode())), _headers(response.headers), body)
    except urllib.error.HTTPError as error:
        return HttpResponse(error.code, _headers(error.headers), b"")
    except ResponseTooLargeError:
        raise
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        if isinstance(error, TimeoutError) or isinstance(getattr(error, "reason", None), TimeoutError):
            raise TransportFailure("timeout") from None
        raise TransportFailure("network_error") from None


def _headers(value: Any) -> dict[str, str]:
    return {str(key).lower(): str(item) for key, item in getattr(value, "items", lambda: [])()}


def _request(
    transport: Callable[..., HttpResponse], url: str, headers: Mapping[str, str] | None = None
) -> HttpResponse:
    response = transport(
        url,
        headers=dict(headers or {}),
        timeout=DEFAULT_TIMEOUT_SECONDS,
        max_bytes=MAX_RESPONSE_BYTES,
    )
    if len(response.body) > MAX_RESPONSE_BYTES:
        raise ResponseTooLargeError
    return response


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _clean(value: object) -> str | None:
    text = " ".join(str(value).split()) if value is not None else ""
    return text or None


def _number(value: object) -> int | float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(str(value))
    except ValueError:
        return None
    if not math.isfinite(number):
        return None
    return int(number) if number.is_integer() else number


def _canonical_url(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = urllib.parse.urlsplit(value.strip())
    except ValueError:
        return None
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    path = (parsed.path or "/").rstrip("/") or "/"
    return urllib.parse.urlunsplit((parsed.scheme.lower(), parsed.netloc.lower(), path, parsed.query, ""))


def _status_for_http(source: str, status: int, headers: Mapping[str, str]) -> str:
    lower_headers = {str(key).lower(): str(value).lower() for key, value in headers.items()}
    if status in {301, 302, 303, 307, 308}:
        return "access_blocked"
    if status in {400, 401} and source in {"github", "youtube", "hugging_face", "naver_news", "naver_shopping"}:
        return "auth_required"
    is_exhausted_403 = status == 403 and (
        lower_headers.get("retry-after") or lower_headers.get("x-ratelimit-remaining") == "0"
    )
    if status == 429 or is_exhausted_403:
        return "rate_limited"
    if status == 403:
        return "access_blocked"
    if status == 404:
        return "failed"
    return "failed"


def _safe_detail(source: str, status: str) -> str:
    return f"{source} {status.replace('_', ' ')}"


def _base_row(
    source: str,
    query: str,
    query_index: int,
    page: int,
    *,
    title: object,
    url: object,
    excerpt: object = None,
    published_at: object = None,
    role: str,
    metrics: Mapping[str, object] | None = None,
    source_native: Mapping[str, object] | None = None,
) -> dict[str, object]:
    canonical_url = _canonical_url(url)
    return {
        "source": source,
        "source_id": source,
        "title": _clean(title),
        "url": canonical_url or _clean(url),
        "canonical_url": canonical_url,
        "excerpt": _clean(excerpt),
        "published_at": _clean(published_at),
        "role": role,
        "metrics": {key: value for key, value in (metrics or {}).items() if value is not None},
        "source_native": dict(source_native or {}),
        "provenance": {"source": source, "query": query, "query_index": query_index, "page": page},
    }


def _query_run(query: str, query_index: int) -> dict[str, object]:
    return {"query": query, "query_index": query_index, "status": "empty", "row_count": 0, "pages": []}


def _page(
    page: int,
    status: str,
    row_count: int,
    *,
    detail: str | None = None,
    next_page: bool | None = None,
) -> dict[str, object]:
    record: dict[str, object] = {"page": page, "status": status, "row_count": row_count}
    if detail:
        record["detail"] = detail
    if next_page is not None:
        record["next_page"] = next_page
    return record


def _pace(last_request: list[float]) -> None:
    elapsed = time.monotonic() - last_request[0]
    if last_request[0] >= 0 and elapsed < DEFAULT_PACE_SECONDS:
        time.sleep(DEFAULT_PACE_SECONDS - elapsed)
    last_request[0] = time.monotonic()


def _hn(
    query: str,
    query_index: int,
    max_pages: int,
    page_size: int,
    transport: Callable[..., HttpResponse],
    last_request: list[float],
) -> tuple[list[dict[str, object]], dict[str, object], str | None]:
    run = _query_run(query, query_index)
    rows: list[dict[str, object]] = []
    for page in range(max_pages):
        url = "https://hn.algolia.com/api/v1/search?" + urllib.parse.urlencode(
            {"query": query, "page": page, "hitsPerPage": page_size}
        )
        try:
            _pace(last_request)
            response = _request(transport, url)
            if response.status != 200:
                status = _status_for_http("hn", response.status, response.headers)
                detail = _safe_detail("hn", status)
                run["status"] = status
                run["pages"].append(_page(page, status, 0, detail=detail))  # type: ignore[index]
                return rows, run, detail
            payload = json.loads(response.body)
            hits = payload.get("hits") if isinstance(payload, dict) else None
            if not isinstance(hits, list):
                raise ValueError("invalid response")
        except (ResponseTooLargeError, TransportFailure, ValueError, json.JSONDecodeError):
            detail = _safe_detail("hn", "failed")
            run["status"] = "failed"
            run["pages"].append(_page(page, "failed", 0, detail=detail))  # type: ignore[index]
            return rows, run, detail
        for hit in hits:
            if not isinstance(hit, dict):
                continue
            object_id = str(hit.get("objectID", ""))
            event_url = f"https://news.ycombinator.com/item?id={object_id}" if object_id else hit.get("url")
            external_url = hit.get("url") or hit.get("story_url")
            rows.append(
                _base_row(
                    "hn",
                    query,
                    query_index,
                    page,
                    title=hit.get("title") or hit.get("story_title"),
                    url=event_url,
                    excerpt=hit.get("story_text") or hit.get("comment_text"),
                    role="discussion",
                    metrics={
                        "points": _number(hit.get("points")),
                        "comment_count": _number(hit.get("num_comments")),
                    },
                    source_native={"external_story_url": external_url} if external_url else {},
                )
            )
        has_next = page + 1 < min(max_pages, int(payload.get("nbPages", 0)))
        run["pages"].append(_page(page, "collected" if hits else "empty", len(hits), next_page=has_next))  # type: ignore[index]
        run["row_count"] = len(rows)
        if not has_next:
            break
    run["status"] = "collected" if rows else "empty"
    return rows, run, None


def _github(
    query: str,
    query_index: int,
    max_pages: int,
    page_size: int,
    transport: Callable[..., HttpResponse],
    last_request: list[float],
    token: str | None,
) -> tuple[list[dict[str, object]], dict[str, object], str | None]:
    run = _query_run(query, query_index)
    rows: list[dict[str, object]] = []
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    for page in range(1, max_pages + 1):
        url = "https://api.github.com/search/repositories?" + urllib.parse.urlencode(
            {"q": query, "page": page, "per_page": page_size}
        )
        try:
            _pace(last_request)
            response = _request(transport, url, headers)
            if response.status != 200:
                status = _status_for_http("github", response.status, response.headers)
                detail = _safe_detail("github", status)
                run["status"] = status
                run["pages"].append(_page(page - 1, status, 0, detail=detail))  # type: ignore[index]
                return rows, run, detail
            payload = json.loads(response.body)
            items = payload.get("items") if isinstance(payload, dict) else None
            if not isinstance(items, list):
                raise ValueError("invalid response")
        except (ResponseTooLargeError, TransportFailure, ValueError, json.JSONDecodeError):
            detail = _safe_detail("github", "failed")
            run["status"] = "failed"
            run["pages"].append(_page(page - 1, "failed", 0, detail=detail))  # type: ignore[index]
            return rows, run, detail
        for item in items:
            if isinstance(item, dict):
                rows.append(
                    _base_row(
                        "github",
                        query,
                        query_index,
                        page - 1,
                        title=item.get("full_name"),
                        url=item.get("html_url"),
                        excerpt=item.get("description"),
                        published_at=item.get("created_at"),
                        role="open_technology",
                        metrics={
                            "stars": _number(item.get("stargazers_count")),
                            "forks": _number(item.get("forks_count")),
                            "open_issues": _number(item.get("open_issues_count")),
                        },
                        source_native={"language": item.get("language")},
                    )
                )
        has_next = len(items) == page_size
        run["pages"].append(_page(page - 1, "collected" if items else "empty", len(items), next_page=has_next))  # type: ignore[index]
        run["row_count"] = len(rows)
        if not has_next:
            break
    run["status"] = "collected" if rows else "empty"
    return rows, run, None


def _simple_json_source(
    source: str,
    query: str,
    query_index: int,
    transport: Callable[..., HttpResponse],
    last_request: list[float],
    *,
    url: str,
    headers: Mapping[str, str] | None = None,
) -> tuple[object, dict[str, object], str | None]:
    run = _query_run(query, query_index)
    try:
        _pace(last_request)
        response = _request(transport, url, headers)
        if response.status != 200:
            status = _status_for_http(source, response.status, response.headers)
            detail = _safe_detail(source, status)
            run["status"] = status
            run["pages"].append(_page(0, status, 0, detail=detail))  # type: ignore[index]
            return None, run, detail
        return json.loads(response.body), run, None
    except (ResponseTooLargeError, TransportFailure, ValueError, json.JSONDecodeError):
        detail = _safe_detail(source, "failed")
        run["status"] = "failed"
        run["pages"].append(_page(0, "failed", 0, detail=detail))  # type: ignore[index]
        return None, run, detail


def _single_page_rows(
    source: str,
    query: str,
    query_index: int,
    transport: Callable[..., HttpResponse],
    last_request: list[float],
    *,
    url: str,
    headers: Mapping[str, str] | None = None,
) -> tuple[object, dict[str, object], str | None]:
    return _simple_json_source(source, query, query_index, transport, last_request, url=url, headers=headers)


def _arxiv(
    query: str,
    query_index: int,
    page_size: int,
    transport: Callable[..., HttpResponse],
    last_request: list[float],
) -> tuple[list[dict[str, object]], dict[str, object], str | None]:
    run = _query_run(query, query_index)
    url = "https://export.arxiv.org/api/query?" + urllib.parse.urlencode(
        {"search_query": f"all:{query}", "start": 0, "max_results": page_size}
    )
    try:
        _pace(last_request)
        response = _request(transport, url)
    except (ResponseTooLargeError, TransportFailure):
        run["status"] = "failed"
        run["pages"].append(_page(0, "failed", 0, detail=_safe_detail("arxiv", "failed")))  # type: ignore[index]
        return [], run, _safe_detail("arxiv", "failed")
    if response.status != 200:
        # A 429 must stay rate_limited so the caller stops the remaining queries.
        status = _status_for_http("arxiv", response.status, response.headers)
        run["status"] = status
        run["pages"].append(_page(0, status, 0, detail=_safe_detail("arxiv", status)))  # type: ignore[index]
        return [], run, _safe_detail("arxiv", status)
    try:
        root = ET.fromstring(response.body)
    except (ValueError, ET.ParseError):
        run["status"] = "failed"
        run["pages"].append(_page(0, "failed", 0, detail=_safe_detail("arxiv", "failed")))  # type: ignore[index]
        return [], run, _safe_detail("arxiv", "failed")
    namespace = "{http://www.w3.org/2005/Atom}"
    rows: list[dict[str, object]] = []
    for entry in root.findall(f"{namespace}entry"):
        title = entry.findtext(f"{namespace}title")
        article_id = entry.findtext(f"{namespace}id")
        authors = [name.text for name in entry.findall(f"{namespace}author/{namespace}name") if name.text]
        categories = [item.get("term") for item in entry.findall(f"{namespace}category") if item.get("term")]
        rows.append(
            _base_row(
                "arxiv",
                query,
                query_index,
                0,
                title=title,
                url=article_id,
                excerpt=entry.findtext(f"{namespace}summary"),
                published_at=entry.findtext(f"{namespace}published"),
                role="research",
                metrics={"author_count": len(authors), "category_count": len(categories)},
                source_native={"authors": authors, "categories": categories, "arxiv_id": article_id},
            )
        )
    run["status"] = "collected" if rows else "empty"
    run["row_count"] = len(rows)
    run["pages"].append(_page(0, run["status"], len(rows)))  # type: ignore[index]
    return rows, run, None


def _basic_adapter(
    source: str,
    query: str,
    query_index: int,
    max_pages: int,
    page_size: int,
    transport: Callable[..., HttpResponse],
    last_request: list[float],
    credentials: Mapping[str, str],
) -> tuple[list[dict[str, object]], dict[str, object], str | None]:
    if source == "apple_app_store":
        url = "https://itunes.apple.com/search?" + urllib.parse.urlencode(
            {"term": query, "country": "KR", "media": "software", "limit": page_size}
        )
        payload, run, detail = _single_page_rows(source, query, query_index, transport, last_request, url=url)
        items = payload.get("results", []) if isinstance(payload, dict) else []
        rows = [
            _base_row(
                source,
                query,
                query_index,
                0,
                title=item.get("trackName"),
                url=item.get("trackViewUrl"),
                excerpt=item.get("description"),
                published_at=item.get("releaseDate"),
                role="app",
                metrics={
                    "price": _number(item.get("price")),
                    "rating_count": _number(item.get("userRatingCount")),
                },
            )
            for item in items
            if isinstance(item, dict)
        ]
    elif source == "hugging_face":
        url = "https://huggingface.co/api/models?" + urllib.parse.urlencode(
            {"search": query, "limit": page_size, "full": "true"}
        )
        headers = {"Authorization": f"Bearer {credentials['HF_TOKEN']}"} if credentials.get("HF_TOKEN") else None
        payload, run, detail = _single_page_rows(
            source, query, query_index, transport, last_request, url=url, headers=headers
        )
        items = payload if isinstance(payload, list) else []
        rows = [
            _base_row(
                source,
                query,
                query_index,
                0,
                title=item.get("id"),
                url=item.get("url") or f"https://huggingface.co/{item.get('id')}",
                excerpt=item.get("pipeline_tag"),
                published_at=item.get("createdAt"),
                role="open_technology",
                metrics={"downloads": _number(item.get("downloads")), "likes": _number(item.get("likes"))},
            )
            for item in items
            if isinstance(item, dict)
        ]
    elif source == "naver_news":
        return _naver_news(query, query_index, max_pages, page_size, transport, last_request, credentials)
    else:
        headers = _naver_developers_headers(credentials)
        url = f"{NAVER_DEVELOPERS_BASE_URL}/shop.json?" + urllib.parse.urlencode(
            {"query": query, "display": page_size, "start": 1, "sort": "sim"}
        )
        payload, run, detail = _single_page_rows(
            source, query, query_index, transport, last_request, url=url, headers=headers
        )
        items = payload.get("items", []) if isinstance(payload, dict) else []
        rows = [
            _base_row(
                source,
                query,
                query_index,
                0,
                title=str(item.get("title", "")).replace("<b>", "").replace("</b>", ""),
                url=item.get("link"),
                role="marketplace",
                metrics={"price": _number(item.get("lprice"))},
            )
            for item in items
            if isinstance(item, dict)
        ]
    if not rows and run["status"] == "empty":
        run["status"] = "empty"
    elif rows:
        run["status"] = "collected"
        run["row_count"] = len(rows)
    return rows, run, detail


def _naver_credential(credentials: Mapping[str, str], variables: Sequence[str]) -> str | None:
    """Read a NAVER API Hub credential, accepting the legacy variable name."""

    for variable in variables:
        value = credentials.get(variable)
        if value:
            return value
    return None


def _naver_api_hub_headers(credentials: Mapping[str, str]) -> dict[str, str]:
    """Build NAVER API Hub gateway headers shared by every Naver search source.

    The stored credentials are NCP API Hub keys, not legacy Developers keys, so
    `openapi.naver.com` with `X-Naver-Client-*` headers answers 401 in production.
    """

    key_id = _naver_credential(credentials, NAVER_KEY_ID_VARIABLES)
    key = _naver_credential(credentials, NAVER_KEY_VARIABLES)
    if not key_id or not key:
        raise ValueError("NAVER API Hub credentials are not configured")
    return {"X-NCP-APIGW-API-KEY-ID": key_id, "X-NCP-APIGW-API-KEY": key}


def _naver_developers_headers(credentials: Mapping[str, str]) -> dict[str, str]:
    """Build legacy NAVER Developers headers for endpoints API Hub does not expose.

    API Hub answers 404 for the shopping search path, so this host stays in use.
    It keeps a separate credential namespace: sending an API Hub key here is a
    guaranteed 401, so the two schemes must never share variables.
    """

    key_id = _naver_credential(credentials, NAVER_DEVELOPERS_KEY_ID_VARIABLES)
    key = _naver_credential(credentials, NAVER_DEVELOPERS_KEY_VARIABLES)
    if not key_id or not key:
        raise ValueError("NAVER Developers credentials are not configured")
    return {"X-Naver-Client-Id": key_id, "X-Naver-Client-Secret": key}


def _naver_news(
    query: str,
    query_index: int,
    max_pages: int,
    page_size: int,
    transport: Callable[..., HttpResponse],
    last_request: list[float],
    credentials: Mapping[str, str],
) -> tuple[list[dict[str, object]], dict[str, object], str | None]:
    """Collect bounded Naver News pages with publication metadata intact."""

    headers = _naver_api_hub_headers(credentials)
    run = _query_run(query, query_index)
    rows: list[dict[str, object]] = []
    for page in range(max_pages):
        url = f"{NAVER_API_HUB_BASE_URL}/news?" + urllib.parse.urlencode(
            {"query": query, "display": page_size, "start": page * page_size + 1, "sort": "date", "format": "json"}
        )
        payload, page_run, detail = _single_page_rows(
            "naver_news", query, query_index, transport, last_request, url=url, headers=headers
        )
        if page_run["status"] not in {"empty", "collected"}:
            run["status"] = page_run["status"]
            run["pages"].extend(page_run["pages"])  # type: ignore[index]
            return rows, run, detail
        items = payload.get("items", []) if isinstance(payload, dict) else []
        if not isinstance(items, list):
            run["status"] = "failed"
            run["pages"].append(_page(page, "failed", 0, detail=_safe_detail("naver_news", "failed")))  # type: ignore[index]
            return rows, run, _safe_detail("naver_news", "failed")
        rows.extend(
            _base_row(
                "naver_news",
                query,
                query_index,
                page,
                title=unescape(str(item.get("title", "")).replace("<b>", "").replace("</b>", "")),
                url=item.get("originallink") or item.get("link"),
                excerpt=unescape(str(item.get("description", "")).replace("<b>", "").replace("</b>", "")),
                published_at=item.get("pubDate"),
                role="news",
                source_native={"naver_link": item.get("link"), "originallink": item.get("originallink")},
            )
            for item in items
            if isinstance(item, dict)
        )
        has_next = len(items) == page_size and page + 1 < max_pages
        run["pages"].append(_page(page, "collected" if items else "empty", len(items), next_page=has_next))  # type: ignore[index]
        if not has_next:
            break
    run["status"] = "collected" if rows else "empty"
    run["row_count"] = len(rows)
    return rows, run, None


def _youtube(
    query: str,
    query_index: int,
    max_pages: int,
    page_size: int,
    transport: Callable[..., HttpResponse],
    last_request: list[float],
    key: str,
) -> tuple[list[dict[str, object]], dict[str, object], str | None]:
    rows: list[dict[str, object]] = []
    run = _query_run(query, query_index)
    page_token: str | None = None
    for page in range(max_pages):
        parameters: dict[str, str | int] = {
            "part": "snippet",
            "q": query,
            "type": "video",
            "maxResults": page_size,
            "key": key,
        }
        if page_token:
            parameters["pageToken"] = page_token
        search_url = "https://www.googleapis.com/youtube/v3/search?" + urllib.parse.urlencode(parameters)
        payload, search_run, detail = _single_page_rows(
            "youtube", query, query_index, transport, last_request, url=search_url
        )
        search_status = str(search_run["status"])
        if search_status not in {"collected", "empty"}:
            run["status"] = search_status
            run["pages"].append(_page(page, search_status, 0, detail=detail))  # type: ignore[index]
            run["row_count"] = len(rows)
            return rows, run, detail
        items = payload.get("items", []) if isinstance(payload, dict) else []
        videos = [
            item
            for item in items
            if isinstance(item, dict) and isinstance(item.get("id"), dict) and item["id"].get("videoId")
        ]
        for item in videos:
            snippet = item.get("snippet") if isinstance(item.get("snippet"), dict) else {}
            video_id = str(item["id"]["videoId"])
            rows.append(
                _base_row(
                    "youtube",
                    query,
                    query_index,
                    page,
                    title=snippet.get("title"),
                    url=f"https://www.youtube.com/watch?v={video_id}",
                    excerpt=snippet.get("description"),
                    published_at=snippet.get("publishedAt"),
                    role="video",
                    source_native={"video_id": video_id},
                )
            )
        if videos:
            metrics_url = "https://www.googleapis.com/youtube/v3/videos?" + urllib.parse.urlencode(
                {
                    "part": "statistics,contentDetails",
                    "id": ",".join(str(item["id"]["videoId"]) for item in videos),
                    "key": key,
                }
            )
            metrics_payload, metrics_run, metrics_detail = _single_page_rows(
                "youtube", query, query_index, transport, last_request, url=metrics_url
            )
            metrics_status = str(metrics_run["status"])
            if metrics_status not in {"collected", "empty"}:
                # Search rows were collected but their metrics were not. Keep them as
                # partial observations instead of reporting a complete collection.
                run["status"] = metrics_status
                run["pages"].append(_page(page, metrics_status, len(videos), detail=metrics_detail))  # type: ignore[index]
                run["row_count"] = len(rows)
                return rows, run, metrics_detail
            metric_items = metrics_payload.get("items", []) if isinstance(metrics_payload, dict) else []
            metric_map = {str(item.get("id")): item for item in metric_items if isinstance(item, dict)}
            for row in rows[-len(videos) :]:
                native = row["source_native"]
                video_id = str(native["video_id"]) if isinstance(native, dict) else ""
                metric = metric_map.get(video_id)
                if not metric:
                    continue
                statistics = metric.get("statistics") if isinstance(metric.get("statistics"), dict) else {}
                content = metric.get("contentDetails") if isinstance(metric.get("contentDetails"), dict) else {}
                row["metrics"] = {
                    "view_count": _number(statistics.get("viewCount")),
                    "like_count": _number(statistics.get("likeCount")),
                    "comment_count": _number(statistics.get("commentCount")),
                }
                if isinstance(native, dict) and content.get("duration"):
                    native["duration"] = content["duration"]
        next_token = payload.get("nextPageToken") if isinstance(payload, dict) else None
        has_next = isinstance(next_token, str) and bool(next_token) and page + 1 < max_pages
        run["pages"].append(_page(page, "collected" if videos else "empty", len(videos), next_page=has_next))  # type: ignore[index]
        if not has_next:
            break
        page_token = next_token
    run["row_count"] = len(rows)
    run["status"] = "collected" if rows else "empty"
    return rows, run, None


def _redact(value: object, secrets: Sequence[str]) -> object:
    if isinstance(value, str):
        for secret in secrets:
            value = value.replace(secret, "[REDACTED]")
        return value
    if isinstance(value, list):
        return [_redact(item, secrets) for item in value]
    if isinstance(value, dict):
        return {key: _redact(item, secrets) for key, item in value.items()}
    return value


def collect_public_source(
    source_id: str,
    queries: tuple[str, ...],
    *,
    max_pages: int = 1,
    page_size: int = 30,
    credentials: Mapping[str, str] | None = None,
    transport: Callable[..., HttpResponse] | None = None,
) -> dict[str, object]:
    """Collect a bounded source result without persistence or analysis semantics."""

    if source_id not in SUPPORTED_SOURCES:
        raise ValueError(f"unsupported public source: {source_id}")
    if not queries or any(not isinstance(query, str) for query in queries):
        raise ValueError("queries must contain strings")
    if isinstance(max_pages, bool) or not isinstance(max_pages, int) or not 1 <= max_pages <= MAX_PAGES:
        raise ValueError(f"max_pages must be an integer between 1 and {MAX_PAGES}")
    max_page_size = NAVER_NEWS_MAX_PAGE_SIZE if source_id == "naver_news" else MAX_PAGE_SIZE
    if isinstance(page_size, bool) or not isinstance(page_size, int) or not 1 <= page_size <= max_page_size:
        raise ValueError(f"page_size must be an integer between 1 and {max_page_size}")
    credentials = credentials or {}
    cleaned_queries = tuple(query.strip() for query in queries if query.strip())
    result: dict[str, object] = {
        "source": source_id,
        "status": "empty",
        "rows": [],
        "query_runs": [],
        "collected_at": _utc_now(),
        "detail": "no rows returned",
    }
    if not cleaned_queries:
        return result
    if source_id == "youtube" and not credentials.get("YOUTUBE_API_KEY"):
        runs = [_query_run(query, index) for index, query in enumerate(cleaned_queries)]
        for run in runs:
            run["status"] = "auth_required"
            run["pages"].append(  # type: ignore[index]
                _page(0, "auth_required", 0, detail="YouTube API key is not configured")
            )
        result.update(status="auth_required", query_runs=runs, detail="YouTube API key is not configured")
        return result
    if source_id in NAVER_API_HUB_SOURCES and (
        not _naver_credential(credentials, NAVER_KEY_ID_VARIABLES)
        or not _naver_credential(credentials, NAVER_KEY_VARIABLES)
    ):
        result.update(status="auth_required", detail="NAVER API Hub credentials are not configured")
        return result
    if source_id in NAVER_DEVELOPERS_SOURCES and (
        not _naver_credential(credentials, NAVER_DEVELOPERS_KEY_ID_VARIABLES)
        or not _naver_credential(credentials, NAVER_DEVELOPERS_KEY_VARIABLES)
    ):
        result.update(status="auth_required", detail="NAVER Developers credentials are not configured")
        return result
    sender = transport or _default_transport
    token = credentials.get("GITHUB_TOKEN") if source_id == "github" else None
    secrets = [token] if token else []
    rows: list[dict[str, object]] = []
    runs: list[dict[str, object]] = []
    last_request = [-1.0]
    stopped = False
    for index, query in enumerate(cleaned_queries):
        if stopped:
            run = _query_run(query, index)
            run["status"] = "rate_limited"
            run["pages"].append(  # type: ignore[index]
                _page(0, "rate_limited", 0, detail=f"{source_id} rate limit stopped remaining queries")
            )
            runs.append(run)
            continue
        if source_id == "github":
            source_rows, run, _detail = _github(query, index, max_pages, page_size, sender, last_request, token)
        elif source_id == "hn":
            source_rows, run, _detail = _hn(query, index, max_pages, page_size, sender, last_request)
        elif source_id == "arxiv":
            source_rows, run, _detail = _arxiv(query, index, page_size, sender, last_request)
        elif source_id == "youtube":
            source_rows, run, _detail = _youtube(
                query, index, max_pages, page_size, sender, last_request, credentials["YOUTUBE_API_KEY"]
            )
        else:
            source_rows, run, _detail = _basic_adapter(
                source_id, query, index, max_pages, page_size, sender, last_request, credentials
            )
        rows.extend(source_rows)
        runs.append(run)
        stopped = run["status"] == "rate_limited"
    statuses = {str(run["status"]) for run in runs}
    result["rows"] = rows
    result["query_runs"] = runs
    if rows and statuses != {"collected"}:
        result["status"] = "partial"
    elif rows:
        result["status"] = "collected"
    elif "rate_limited" in statuses:
        result["status"] = "rate_limited"
    elif "auth_required" in statuses:
        result["status"] = "auth_required"
    elif "failed" in statuses:
        result["status"] = "failed"
    else:
        result["status"] = "empty"
    result["detail"] = "rows collected" if rows else f"{source_id} collection did not return rows"
    return _redact(result, secrets)  # type: ignore[return-value]

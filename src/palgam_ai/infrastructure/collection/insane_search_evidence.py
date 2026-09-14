"""Engine-only collection for candidate queries and approved original evidence URLs."""

from __future__ import annotations

import hashlib
import ipaddress
import re
import socket
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from html import unescape
from urllib.parse import unquote, urlencode, urlsplit, urlunsplit

from palgam_ai.domain.collection.models import CollectionStatus
from palgam_ai.infrastructure.collection.insane_search_result import InsaneSearchResult, stop_reason, untrusted_text

NAVER_SEARCH_HOST = "search.naver.com"
BLOCKED_ORIGINAL_HOSTS = frozenset(
    {
        "search.naver.com",
        "ader.naver.com",
        "policy.naver.com",
        "help.naver.com",
        "nid.naver.com",
        "keep.naver.com",
        "map.naver.com",
        "dict.naver.com",
        "shopping.naver.com",
        "pstatic.net",
        "navercorp.com",
    }
)
ENCODED_URL_RE = re.compile(r"""https?(?:%3A|:)(?:%2F%2F|//)[^"'<>\s\\]+""", re.IGNORECASE)
IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png", ".gif", ".svg", ".webp")
STATIC_SUFFIXES = IMAGE_SUFFIXES + (".css", ".js", ".ico", ".xml", ".woff", ".woff2", ".mp4", ".m3u8")
NAVER_PUBLISHER_HOSTS = frozenset({"blog.naver.com", "cafe.naver.com", "smartstore.naver.com", "kin.naver.com"})
ENGINE_MAX_ATTEMPTS = 12


@dataclass(frozen=True, slots=True)
class EvidenceFetch:
    """One engine outcome; callers persist text without treating it as a score."""

    requested_url: str
    status: CollectionStatus
    text: str | None
    content_sha256: str | None
    engine_stop_reason: str | None
    error_category: str | None = None


class InsaneSearchEvidenceCollector:
    """Use the same bounded engine route for query and original-page evidence collection."""

    def __init__(
        self,
        fetch: Callable[..., InsaneSearchResult],
        *,
        resolve: Callable[[str], Sequence[str]] | None = None,
    ) -> None:
        self._fetch = fetch
        self._resolve = resolve or _resolve_public_addresses

    def collect_search(self, query: str) -> EvidenceFetch:
        """Collect a fixed Naver search URL; its text remains discovery-only."""

        normalized_query = " ".join(query.split())
        if not normalized_query:
            raise ValueError("query must not be blank")
        url = "https://search.naver.com/search.naver?" + urlencode({"query": normalized_query})
        return self._collect(url)

    def collect_original(self, url: str) -> EvidenceFetch:
        """Collect one independently linked public original through the engine only."""

        normalized = _admit_original_url(url, self._resolve)
        if normalized is None:
            return EvidenceFetch(url, CollectionStatus.ACCESS_BLOCKED, None, None, None, "url_rejected")
        return self._collect(normalized)

    def _collect(self, url: str) -> EvidenceFetch:
        try:
            result = self._fetch(
                url,
                timeout=20,
                max_attempts=ENGINE_MAX_ATTEMPTS,
                enable_playwright=True,
            )
            text = untrusted_text(result)
        except Exception:
            return EvidenceFetch(url, CollectionStatus.FAILED, None, None, None, "engine_failed")
        reason = stop_reason(result)
        if not result.ok:
            status = _status_from_stop_reason(reason)
            return EvidenceFetch(url, status, text, _digest(text), reason, status.value)
        return EvidenceFetch(url, CollectionStatus.COLLECTED, text, _digest(text), reason)


def extract_original_url_candidates(text: str) -> tuple[str, ...]:
    """Decode URL-shaped search-result fields without fetching or trusting their content."""

    found: list[str] = []
    for raw_url in ENCODED_URL_RE.findall(text):
        decoded = unescape(raw_url)
        for _ in range(3):
            decoded = unquote(decoded)
        try:
            parsed = urlsplit(decoded)
        except ValueError:
            continue
        host = (parsed.hostname or "").casefold().rstrip(".")
        if parsed.scheme != "https" or not host or len(parsed.path.strip("/")) < 8:
            continue
        if any(host == blocked or host.endswith(f".{blocked}") for blocked in BLOCKED_ORIGINAL_HOSTS):
            continue
        if host.endswith("naver.com") and not any(
            host == publisher or host.endswith(f".{publisher}") for publisher in NAVER_PUBLISHER_HOSTS
        ):
            continue
        if parsed.path.casefold().endswith(STATIC_SUFFIXES):
            continue
        clean = urlunsplit(("https", parsed.netloc, parsed.path or "/", parsed.query, ""))
        if clean not in found:
            found.append(clean)
    return tuple(found)


def _admit_original_url(url: str, resolve: Callable[[str], Sequence[str]]) -> str | None:
    """Reject credentials, non-HTTPS, search surfaces, nonstandard ports, and nonpublic DNS."""

    try:
        parsed = urlsplit(url)
    except ValueError:
        return None
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.port not in {None, 443}
    ):
        return None
    host = parsed.hostname.casefold().rstrip(".")
    if any(host == blocked or host.endswith(f".{blocked}") for blocked in BLOCKED_ORIGINAL_HOSTS):
        return None
    try:
        addresses = resolve(host)
    except (OSError, ValueError):
        return None
    if not addresses or not all(ipaddress.ip_address(address).is_global for address in addresses):
        return None
    return urlunsplit(("https", parsed.netloc, parsed.path or "/", parsed.query, ""))


def _resolve_public_addresses(host: str) -> tuple[str, ...]:
    return tuple(sorted({item[4][0] for item in socket.getaddrinfo(host, None)}))


def _status_from_stop_reason(stop_reason: str) -> CollectionStatus:
    lowered = stop_reason.casefold()
    if "auth" in lowered:
        return CollectionStatus.AUTH_REQUIRED
    if "rate" in lowered or "429" in lowered:
        return CollectionStatus.RATE_LIMITED
    if "block" in lowered or "access" in lowered:
        return CollectionStatus.ACCESS_BLOCKED
    return CollectionStatus.FAILED


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()

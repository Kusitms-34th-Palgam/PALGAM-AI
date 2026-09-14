"""Public Instagram topic-page adapter used only for candidate discovery."""

from __future__ import annotations

import hashlib
import html
import re
import urllib.parse
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from html.parser import HTMLParser

from palgam_ai.domain.collection.frontier import TopicObservation
from palgam_ai.domain.collection.models import CollectionStatus
from palgam_ai.infrastructure.collection.insane_search_result import InsaneSearchResult, stop_reason, untrusted_text

INSTAGRAM_TOPIC_HOSTS = frozenset({"instagram.com", "www.instagram.com"})
POST_RE = re.compile(r"/(?:reel|p)/([A-Za-z0-9_-]{5,})(?=$|[/?#)\s\"'<>])", re.IGNORECASE)
MARKDOWN_LINK_RE = re.compile(r"\]\(\s*(?:<(?P<angle>[^>]+)>|(?P<bare>[^)\s]+))\s*\)", re.IGNORECASE)
LEVEL_ONE_RE = re.compile(r"^\s*#\s+(\S.*?)(?:\s+#+)?\s*$")
HEADING_RE = re.compile(r"^\s*#{1,6}(?:\s+|$)")
MORE_RE = re.compile(r"(?:…|\.\.\.)\s*(?:더\s*보기|more|read\s*more)\s*$", re.IGNORECASE)
ENGINE_MAX_ATTEMPTS = 12


@dataclass(frozen=True, slots=True)
class TopicPageFetch:
    """A parsed observation plus raw text for a runtime checkpoint, never a log."""

    observation: TopicObservation
    raw_content: str | None


def canonical_slug(value: object) -> str | None:
    """Normalize one path segment without accepting a path, query, or fragment."""

    if not isinstance(value, str):
        return None
    slug = urllib.parse.unquote(html.unescape(value)).strip().strip("/").casefold()
    if not slug or any(character in slug for character in ("/", "\\", "?", "#")):
        return None
    return slug


def topic_url(slug: str) -> str:
    """Build the only URL shape the adapter is allowed to request."""

    return "https://www.instagram.com/popular/" + urllib.parse.quote(slug, safe="-._~!$&'()*+,;=:@") + "/"


def _hrefs(text: str) -> Iterable[str]:
    for match in MARKDOWN_LINK_RE.finditer(text):
        yield match.group("angle") or match.group("bare")

    found: list[str] = []

    class HrefParser(HTMLParser):
        def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
            if tag.casefold() != "a":
                return
            for key, value in attrs:
                if key.casefold() == "href" and value:
                    found.append(value)

    try:
        parser = HrefParser(convert_charrefs=True)
        parser.feed(text)
        parser.close()
    except Exception:
        pass
    yield from found


def _slug_from_topic_pill(href: str) -> str | None:
    parsed = urllib.parse.urlsplit(html.unescape(href.strip()).strip("<>"))
    # A protocol-relative link such as //evil.example/popular/x carries a host but no scheme,
    # so every explicit host is checked regardless of whether a scheme is present.
    if parsed.hostname and parsed.hostname.casefold().rstrip(".") not in INSTAGRAM_TOPIC_HOSTS:
        return None
    parts = parsed.path.split("/")
    if len(parts) < 3 or parts[1].casefold() != "popular":
        return None
    parameters = {key.casefold(): value for key, value in urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)}
    if parameters.get("utm_source", "").casefold() != "topic_pill":
        return None
    return canonical_slug(parts[2])


def extract_adjacent_topics(text: str) -> tuple[str, ...]:
    """Return only platform-observed topic-pill links, preserving first-seen order."""

    result: list[str] = []
    for href in _hrefs(text):
        slug = _slug_from_topic_pill(href)
        if slug and slug not in result:
            result.append(slug)
    return tuple(result)


def extract_post_codes(text: str) -> tuple[str, ...]:
    return tuple(dict.fromkeys(POST_RE.findall(text)))


def extract_title_and_summary(text: str) -> tuple[str | None, str | None]:
    """Extract visible markdown-like title and following prose, never infer facts."""

    lines = text.splitlines()
    for index, line in enumerate(lines):
        match = LEVEL_ONE_RE.match(line)
        if not match:
            continue
        title = match.group(1).strip() or None
        body: list[str] = []
        for following in lines[index + 1 :]:
            if HEADING_RE.match(following):
                break
            if following.strip():
                body.append(following.strip())
        summary = MORE_RE.sub("", " ".join(body)).strip() or None
        return title, summary
    return None, None


class InsaneSearchTopicPageCollector:
    """Adapt the existing engine's untrusted markdown output to frontier observations."""

    def __init__(self, fetch: Callable[..., InsaneSearchResult]) -> None:
        self._fetch = fetch

    def collect(self, slug: str, depth: int) -> TopicObservation:
        return self.fetch(slug, depth).observation

    def fetch(self, slug: str, depth: int) -> TopicPageFetch:
        url = topic_url(slug)
        try:
            result = self._fetch(
                url,
                timeout=20,
                max_attempts=ENGINE_MAX_ATTEMPTS,
                enable_playwright=False,
            )
            content = untrusted_text(result)
        except Exception:
            return TopicPageFetch(_failed(slug, depth, url, "engine_failed"), None)
        if not result.ok:
            return TopicPageFetch(_engine_failure(slug, depth, url, stop_reason(result)), content)
        title, summary = extract_title_and_summary(content)
        adjacent = extract_adjacent_topics(content)
        if _looks_like_changed_surface(content, title, summary, adjacent):
            return TopicPageFetch(_failed(slug, depth, url, "source_changed"), content)
        return TopicPageFetch(_collected_observation(slug, depth, url, content, title, summary, adjacent), content)


def _blocked(slug: str, depth: int, url: str) -> TopicObservation:
    return TopicObservation(
        slug=slug,
        depth=depth,
        requested_url=url,
        status=CollectionStatus.ACCESS_BLOCKED,
        error_category="access_blocked",
    )


def _engine_failure(slug: str, depth: int, url: str, stop_reason: str) -> TopicObservation:
    lowered = stop_reason.casefold()
    if "auth" in lowered:
        return TopicObservation(slug, depth, url, CollectionStatus.AUTH_REQUIRED, error_category="auth_required")
    if "rate" in lowered or "429" in lowered:
        return TopicObservation(slug, depth, url, CollectionStatus.RATE_LIMITED, error_category="rate_limited")
    if "block" in lowered or "access" in lowered:
        return _blocked(slug, depth, url)
    return _failed(slug, depth, url, "engine_failed")


def _failed(slug: str, depth: int, url: str, error_category: str) -> TopicObservation:
    return TopicObservation(
        slug=slug,
        depth=depth,
        requested_url=url,
        status=CollectionStatus.FAILED,
        error_category=error_category,
    )


def _collected_observation(
    slug: str,
    depth: int,
    url: str,
    content: str,
    title: str | None,
    summary: str | None,
    adjacent: tuple[str, ...],
) -> TopicObservation:
    return TopicObservation(
        slug=slug,
        depth=depth,
        requested_url=url,
        status=CollectionStatus.COLLECTED,
        title=title,
        display_summary=summary,
        post_codes=extract_post_codes(content),
        adjacent_slugs=adjacent,
        content_sha256=hashlib.sha256(content.encode()).hexdigest(),
    )


def _looks_like_changed_surface(
    content: str, title: str | None, summary: str | None, adjacent: tuple[str, ...]
) -> bool:
    """Fail safely only when the response has none of the expected topic-page signals."""

    # A bare "instagram" mention also appears on login and block pages, so only a
    # topic-specific marker counts as evidence that a topic page was really served.
    has_topic_marker = "/popular/" in content.casefold()
    return not has_topic_marker and title is None and summary is None and not adjacent

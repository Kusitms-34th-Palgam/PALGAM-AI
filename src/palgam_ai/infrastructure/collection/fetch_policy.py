"""URL admission rules for collection adapters before network access occurs."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from urllib.parse import urlsplit


class UrlRejection(StrEnum):
    INVALID_URL = "invalid_url"
    HTTPS_REQUIRED = "https_required"
    NOT_ALLOWLISTED = "not_allowlisted"


@dataclass(frozen=True, slots=True)
class FetchPolicy:
    """Allow only explicitly declared public API hosts."""

    allowed_hosts: frozenset[str]
    allow_subdomains: bool = False
    https_only: bool = True


@dataclass(frozen=True, slots=True)
class UrlValidation:
    allowed: bool
    reason: UrlRejection | None = None


def validate_url(url: str, policy: FetchPolicy) -> UrlValidation:
    """Validate syntax, credentials, transport, and host before a request is sent."""

    try:
        parsed = urlsplit(url)
    except ValueError:
        return UrlValidation(False, UrlRejection.INVALID_URL)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
        return UrlValidation(False, UrlRejection.INVALID_URL)
    if policy.https_only and parsed.scheme != "https":
        return UrlValidation(False, UrlRejection.HTTPS_REQUIRED)
    host = parsed.hostname.casefold().rstrip(".")
    allowed_hosts = {allowed_host.casefold().rstrip(".") for allowed_host in policy.allowed_hosts}
    is_allowed = host in allowed_hosts or (
        policy.allow_subdomains and any(host.endswith(f".{allowed_host}") for allowed_host in allowed_hosts)
    )
    return UrlValidation(True) if is_allowed else UrlValidation(False, UrlRejection.NOT_ALLOWLISTED)

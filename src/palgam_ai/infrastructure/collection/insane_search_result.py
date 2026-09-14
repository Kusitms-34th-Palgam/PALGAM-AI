"""Compatibility boundary for supported insane-search result representations."""

from __future__ import annotations

from typing import Protocol


class InsaneSearchResult(Protocol):
    """Both engine revisions expose a success flag; body fields differ."""

    ok: bool


MAX_UNTRUSTED_TEXT_BYTES = 2_000_000


def untrusted_text(result: InsaneSearchResult) -> str:
    """Read an engine response without assigning any trust to its contents."""

    legacy = getattr(result, "to_untrusted_text", None)
    text = legacy() if callable(legacy) else getattr(result, "content", None)
    if not isinstance(text, str):
        raise TypeError("insane-search result did not contain text")
    if len(text.encode("utf-8")) > MAX_UNTRUSTED_TEXT_BYTES:
        raise ValueError("insane-search result exceeded response size limit")
    return text


def stop_reason(result: InsaneSearchResult) -> str:
    """Normalize old ``stop_reason`` and current ``verdict`` failure metadata."""

    legacy = getattr(result, "stop_reason", None)
    if isinstance(legacy, str) and legacy:
        return legacy
    if result.ok:
        return "success"
    verdict = getattr(result, "verdict", None)
    return verdict if isinstance(verdict, str) and verdict else "engine_failed"

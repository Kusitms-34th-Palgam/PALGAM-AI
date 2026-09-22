"""Fail-closed extraction of candidate-bound structured product evidence."""

from __future__ import annotations

import hashlib
import html
import json
import math
import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

EXTRACTION_VERSION = "structured-product-evidence-v1"
MAX_INPUT_BYTES = 2_000_000
MAX_JSON_DEPTH = 24
MAX_OBJECTS = 2_000
MAX_CONTEXTS_PER_DOCUMENT = 24
MAX_EXCERPT_CHARS = 1_200
_PRODUCT_KEYS = frozenset({"name", "productname", "title", "sku", "model", "modelnumber", "mpn", "gtin"})
_COUNT_KEYS = ("reviewcount", "ratingcount", "totalreviewcount", "numberofreviews")
_RATING_KEYS = ("ratingvalue", "averagerating", "rating")
_AVAILABILITY_KEYS = ("availability", "instock", "availabilitystatus", "offers", "price", "saleprice")
_REVIEW_BODY_KEYS = ("reviewbody", "body", "text", "comment", "content", "reviewtext")
_REVIEW_MARKERS = frozenset({"review", "reviews", "reviewbody", "reviewrating", "verifiedpurchase"})
_SPEC_KEYS = frozenset(
    {
        "additionalproperty",
        "battery",
        "capacity",
        "color",
        "dimensions",
        "features",
        "material",
        "specifications",
        "weight",
    }
)
_SPEC_EXCLUDED = (
    _PRODUCT_KEYS
    | set(_COUNT_KEYS)
    | set(_RATING_KEYS)
    | set(_AVAILABILITY_KEYS)
    | set(_REVIEW_BODY_KEYS)
    | _REVIEW_MARKERS
)
_SCRIPT_JSON_RE = re.compile(
    r"<script[^>]+(?:type=[\"']application/(?:ld\+json|json)[\"']|id=[\"']__NEXT_DATA__[\"'])[^>]*>(.*?)</script>",
    re.I | re.S,
)


@dataclass(frozen=True, slots=True)
class StructuredEvidence:
    axis: str
    excerpt: str
    provenance: dict[str, Any]


def extract_structured_evidence(
    text: str, entity: dict[str, Any], *, source_url: str, document_sha256: str
) -> tuple[StructuredEvidence, ...]:
    """Extract only records locally bound to the candidate's complete identity."""
    encoded = text.encode("utf-8")
    if len(encoded) > MAX_INPUT_BYTES:
        return ()
    aliases = _identity_aliases(entity)
    if not aliases:
        return ()
    records: list[StructuredEvidence] = []
    seen: set[tuple[str, str]] = set()
    matches_by_identity: dict[str, tuple[int, str, dict[str, Any]]] = {}
    for payload_index, payload in enumerate(_json_payloads(text)):
        objects = list(_objects(payload))
        if len(objects) > MAX_OBJECTS:
            continue
        matches = [
            (path, obj)
            for path, obj in objects
            if _is_product(obj) and _matches_product(obj, aliases) and not _is_collection_item_path(path)
        ]
        for path, obj in matches:
            matches_by_identity.setdefault(_object_identity(obj), (payload_index, path, obj))
    # A structured Attention fact is attributable only when the document contains
    # one exact candidate product object.  Multiple matching variants are ambiguous.
    if len(matches_by_identity) != 1:
        return ()
    payload_index, path, obj = next(iter(matches_by_identity.values()))
    base = _product_fields(obj)
    identity = _identity_text(base)
    if not identity:
        return ()
    provenance = {
        "original_url": source_url,
        "original_document_sha256": document_sha256,
        "json_path": f"payload[{payload_index}]{path}",
        "object_identity": _object_identity(obj),
        "extraction_version": EXTRACTION_VERSION,
        "source_fields": base,
    }
    _append_product_contexts(records, seen, identity, obj, provenance)
    _append_reviews(records, seen, identity, obj, provenance)
    return tuple(sorted(records, key=lambda item: (item.axis, item.excerpt, _canonical(item.provenance))))


def _json_payloads(text: str) -> Iterator[Any]:
    candidates = [html.unescape(match.group(1).strip()) for match in _SCRIPT_JSON_RE.finditer(text)]
    if _is_json_container(text.strip()):
        candidates.append(text.strip())
    else:
        # Hydration payloads are often bare JSON assigned into a script; bounded balanced scans cover them.
        candidates.extend(_balanced_json_fragments(text))
    seen: set[str] = set()
    for candidate in candidates:
        if len(candidate) > MAX_INPUT_BYTES or candidate in seen:
            continue
        seen.add(candidate)
        yield from _decode_json(candidate)


def _is_json_container(value: str) -> bool:
    try:
        return isinstance(json.loads(value), dict | list)
    except json.JSONDecodeError:
        return False


def _decode_json(value: str) -> Iterator[Any]:
    for _ in range(2):
        try:
            decoded = json.loads(value)
        except (json.JSONDecodeError, TypeError):
            return
        if isinstance(decoded, str):
            value = decoded
            continue
        if isinstance(decoded, dict | list):
            yield decoded
        return


def _balanced_json_fragments(text: str) -> Iterator[str]:
    starts = 0
    while starts < len(text):
        match = re.search(r"[\[{]", text[starts:])
        if not match:
            return
        start = starts + match.start()
        depth, quote, escaped = 0, False, False
        for end in range(start, min(len(text), start + MAX_INPUT_BYTES)):
            char = text[end]
            if quote:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == '"':
                    quote = False
                continue
            if char == '"':
                quote = True
            elif char in "[{":
                depth += 1
                if depth > MAX_JSON_DEPTH:
                    return
            elif char in "]}":
                depth -= 1
                if depth == 0:
                    yield text[start : end + 1]
                    break
        starts = start + 1


def _objects(value: Any, path: str = "", depth: int = 0) -> Iterator[tuple[str, dict[str, Any]]]:
    if depth > MAX_JSON_DEPTH:
        return
    if isinstance(value, dict):
        yield path, value
        for key, child in value.items():
            yield from _objects(child, f"{path}.{key}", depth + 1)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from _objects(child, f"{path}[{index}]", depth + 1)


def _identity_aliases(entity: dict[str, Any]) -> list[list[str]]:
    groups = entity.get("identity_alias_groups") or entity.get("identity_groups") or []
    identifiers = [
        str(entity[key]) for key in ("model", "model_number", "sku", "mpn", "product_or_model") if entity.get(key)
    ]
    return [list(map(str, group)) for group in groups if isinstance(group, list) and group] + (
        [identifiers] if identifiers else []
    )


def _matches_product(obj: dict[str, Any], aliases: list[list[str]]) -> bool:
    window = _canonical(_product_fields(obj)).casefold()
    return all(any(_contains(window, alias) for alias in group) for group in aliases)


def _contains(text: str, alias: str) -> bool:
    value = alias.casefold().strip()
    if not value:
        return False
    return bool(re.search(rf"(?<![0-9a-z]){re.escape(value)}(?![0-9a-z])", text)) if value.isascii() else value in text


def _is_product(obj: dict[str, Any]) -> bool:
    keys = {str(key).casefold() for key in obj}
    return bool(keys & _PRODUCT_KEYS) and (
        bool(keys & set(_COUNT_KEYS + _RATING_KEYS + _AVAILABILITY_KEYS)) or "@type" in keys
    )


def _is_collection_item_path(path: str) -> bool:
    """A product-card collection is not a product-detail object."""

    return bool(re.search(r"\.(?:carousel|recommendations?|products?)\[", path, re.I))


def _product_fields(obj: dict[str, Any]) -> dict[str, Any]:
    return {
        str(key): value
        for key, value in obj.items()
        if str(key).casefold() in _PRODUCT_KEYS | set(_COUNT_KEYS) | set(_RATING_KEYS) | set(_AVAILABILITY_KEYS)
        or str(key).casefold() in {"aggregaterating", "additionalproperty", "specifications", "features"}
    }


def _identity_text(fields: dict[str, Any]) -> str:
    return " ".join(
        str(fields[key])
        for key in sorted(fields)
        if key.casefold() in _PRODUCT_KEYS and str(fields[key]).strip()
    )


def _append_product_contexts(
    out: list[StructuredEvidence],
    seen: set[tuple[str, str]],
    identity: str,
    obj: dict[str, Any],
    provenance: dict[str, Any],
) -> None:
    rating = _number(_first(obj, _RATING_KEYS) or _first_dict(obj.get("aggregateRating"), _RATING_KEYS))
    count = _number(_first(obj, _COUNT_KEYS) or _first_dict(obj.get("aggregateRating"), _COUNT_KEYS))
    if count is not None and count > 0:
        fields = {"product": identity, "review_count": count}
        if rating is not None and rating > 0:
            fields["rating"] = rating
        _append(out, seen, "Attention", fields, provenance)
    if _first(obj, _AVAILABILITY_KEYS) is not None:
        _append(
            out, seen, "Product", {"product": identity, "availability": _first(obj, _AVAILABILITY_KEYS)}, provenance
        )
    specs = {
        str(key): value
        for key, value in obj.items()
        if str(key).casefold() in _SPEC_KEYS and isinstance(value, str | int | float | bool)
    }
    if specs:
        _append(out, seen, "Technology", {"product": identity, "specifications": specs}, provenance)


def _append_reviews(
    out: list[StructuredEvidence],
    seen: set[tuple[str, str]],
    identity: str,
    obj: dict[str, Any],
    provenance: dict[str, Any],
) -> None:
    for path, review in _objects(obj):
        if review is obj or not ({str(key).casefold() for key in review} & _REVIEW_MARKERS):
            continue
        body = _first(review, _REVIEW_BODY_KEYS)
        if not isinstance(body, str) or not body.strip():
            continue
        fields = {"product": identity, "review_body": body.strip()[:MAX_EXCERPT_CHARS]}
        for key in (
            "reviewId",
            "id",
            "datePublished",
            "date",
            "rating",
            "reviewRating",
            "verifiedPurchase",
            "verified_purchase",
        ):
            if key in review:
                fields[key] = review[key]
        review_provenance = {**provenance, "json_path": provenance["json_path"] + path, "source_fields": fields}
        _append(out, seen, "Pain", fields, review_provenance)
        _append(out, seen, "Commitment", fields, review_provenance)


def _append(
    out: list[StructuredEvidence],
    seen: set[tuple[str, str]],
    axis: str,
    fields: dict[str, Any],
    provenance: dict[str, Any],
) -> None:
    excerpt = _canonical(fields)[:MAX_EXCERPT_CHARS]
    key = axis, hashlib.sha256(excerpt.encode()).hexdigest()
    if key not in seen and len(out) < MAX_CONTEXTS_PER_DOCUMENT:
        seen.add(key)
        out.append(StructuredEvidence(axis, excerpt, {**provenance, "source_fields": fields}))


def _first(obj: dict[str, Any], keys: tuple[str, ...]) -> Any:
    lowered = {str(key).casefold(): value for key, value in obj.items()}
    return next((lowered[key] for key in keys if key in lowered), None)


def _first_dict(value: Any, keys: tuple[str, ...]) -> Any:
    return _first(value, keys) if isinstance(value, dict) else None


def _number(value: Any) -> float | None:
    try:
        number = float(str(value).replace(",", ""))
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _object_identity(obj: dict[str, Any]) -> str:
    return hashlib.sha256(_canonical(obj).encode()).hexdigest()[:24]


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)

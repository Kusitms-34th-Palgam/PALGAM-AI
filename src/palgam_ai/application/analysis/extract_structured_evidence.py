"""Fail-closed extraction of candidate-bound structured product evidence."""

from __future__ import annotations

import hashlib
import html
import json
import math
import re
from collections.abc import Iterator
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Any

EXTRACTION_VERSION = "structured-product-evidence-v2"
MAX_INPUT_BYTES = 2_000_000
# A retailer or brand product page routinely exceeds the single-payload bound, so the
# document bound is separate.  Parsing stays bounded by the payload, depth, object, and
# per-document context caps below.
MAX_DOCUMENT_BYTES = 8_000_000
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
    if len(encoded) > MAX_DOCUMENT_BYTES:
        return ()
    aliases = _identity_aliases(entity)
    if not aliases:
        return ()
    records: list[StructuredEvidence] = []
    seen: set[tuple[str, str]] = set()
    matches: list[tuple[int, str, dict[str, Any]]] = []
    for payload_index, payload in enumerate(_json_payloads(text)):
        # Visit product-shaped branches before generic descendants.  A retailer
        # hydration payload may contain a large navigation tree ahead of its PDP.
        for path, obj in _prioritized_objects(payload, aliases):
            if not (_is_product(obj) and _matches_product(obj, aliases) and not _is_collection_item_path(path)):
                continue
            matches.append((payload_index, path, obj))
    for path, fields in _microdata_products(text, aliases):
        obj = {key: value for key, value in fields.items()}
        matches.append((-1, path, obj))
    matches = [match for match in matches if not _is_accessory_identity(_identity_text(_product_fields(match[2])))]
    selected = _select_product_record(matches)
    if selected is None:
        return ()
    identity = _identity_text(_product_fields(selected[2]))
    if not identity:
        return ()
    # One product-detail page repeats the same record across hydration events, and each
    # copy may carry a different slice (rating, offer, specs, reviews).  Every copy is
    # already bound to this one verified identity, so read facts from all of them.
    for payload_index, path, obj in _same_identity_records(matches, identity):
        provenance = {
            "original_url": source_url,
            "original_document_sha256": document_sha256,
            "json_path": f"payload[{payload_index}]{path}",
            "object_identity": _object_identity(obj),
            "extraction_version": EXTRACTION_VERSION,
            "source_fields": _product_fields(obj),
        }
        _append_product_contexts(records, seen, identity, obj, provenance)
        _append_reviews(records, seen, identity, obj, provenance)
    records = _dedupe_attention_facts(records)
    return tuple(sorted(records, key=lambda item: (item.axis, item.excerpt, _canonical(item.provenance))))


def _dedupe_attention_facts(records: list[StructuredEvidence]) -> list[StructuredEvidence]:
    """Keep one Attention record per measured count, preferring the rated copy."""

    best: dict[Any, StructuredEvidence] = {}
    rest: list[StructuredEvidence] = []
    for record in records:
        if record.axis != "Attention":
            rest.append(record)
            continue
        fields = record.provenance["source_fields"]
        key = fields.get("review_count")
        current = best.get(key)
        if current is None or ("rating" in fields and "rating" not in current.provenance["source_fields"]):
            best[key] = record
    return rest + list(best.values())


def _same_identity_records(
    matches: list[tuple[int, str, dict[str, Any]]], identity: str
) -> list[tuple[int, str, dict[str, Any]]]:
    """Return each distinct copy of the one verified candidate product record.

    Every match already carries the candidate's complete identity aliases and passed
    the conflicting-identity check, so differing name renderings (short name versus
    name with model and SKU) are the same product detail page, not another product.
    """

    deduped: dict[str, tuple[int, str, dict[str, Any]]] = {}
    for match in matches:
        deduped.setdefault(_object_identity(match[2]), match)
    return sorted(deduped.values(), key=lambda match: (match[0], match[1]))


def _select_product_record(
    matches: list[tuple[int, str, dict[str, Any]]],
) -> tuple[int, str, dict[str, Any]] | None:
    """Choose one repeated PDP record, but reject conflicting product identities."""

    if not matches:
        return None
    rated = [
        match
        for match in matches
        if any(count is not None and count > 0 for _, _, count in _rating_facts(match[2]))
    ]
    if rated:
        count_signatures = {
            tuple(sorted(count for _, _, count in _rating_facts(match[2]) if count and count > 0)) for match in rated
        }
        ratings = {
            rating for match in rated for _, rating, count in _rating_facts(match[2]) if count and count > 0 and rating
        }
        if len(count_signatures) != 1 or len(ratings) > 1:
            return None
        return max(
            rated,
            key=lambda match: (
                any(rating is not None and rating > 0 for _, rating, _ in _rating_facts(match[2])),
                len(_canonical(match[2])),
                -match[0],
                match[1],
            ),
        )
    grouped: dict[str, list[tuple[int, str, dict[str, Any]]]] = {}
    for match in matches:
        identity = _identity_text(_product_fields(match[2])).casefold()
        if identity:
            grouped.setdefault(identity, []).append(match)
    if len(grouped) != 1:
        return None
    candidates = next(iter(grouped.values()))
    return max(
        candidates,
        key=lambda match: (
            any(count is not None and count > 0 for _, _, count in _rating_facts(match[2])),
            bool(_appendable_reviews(match[2])),
            len(_canonical(match[2])),
            -match[0],
            match[1],
        ),
    )


def _appendable_reviews(obj: dict[str, Any]) -> bool:
    return any(
        review is not obj
        and bool({str(key).casefold() for key in review} & _REVIEW_MARKERS)
        and isinstance(_first(review, _REVIEW_BODY_KEYS), str)
        for _, review in _objects(obj)
    )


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


def _prioritized_objects(value: Any, aliases: list[list[str]]) -> Iterator[tuple[str, dict[str, Any]]]:
    """Bound traversal while visiting exact product-shaped objects first."""
    visited = 0

    def walk(current: Any, path: str = "", depth: int = 0) -> Iterator[tuple[str, dict[str, Any]]]:
        nonlocal visited
        if depth > MAX_JSON_DEPTH or visited >= MAX_OBJECTS:
            return
        if isinstance(current, dict):
            visited += 1
            yield path, current
            children = list(current.items())
            children.sort(
                key=lambda item: not (
                    isinstance(item[1], dict) and _is_product(item[1]) and _matches_product(item[1], aliases)
                )
            )
            for key, child in children:
                yield from walk(child, f"{path}.{key}", depth + 1)
        elif isinstance(current, list):
            for index, child in enumerate(current):
                yield from walk(child, f"{path}[{index}]", depth + 1)

    yield from walk(value)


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
    if not value.isascii():
        return value in text
    tokens = re.findall(r"[0-9a-z]+", value)
    if not tokens:
        return False
    # A catalog renders the same name with different separators ("TruePet" and
    # "True Pet"), so a token may also match the separator-free rendering.  A short
    # token is checked only on word boundaries to avoid accidental substrings.
    collapsed = re.sub(r"[^0-9a-z]+", "", text)
    return all(
        re.search(rf"(?<![0-9a-z]){re.escape(token)}(?![0-9a-z])", text)
        or (len(token) >= 5 and token in collapsed)
        for token in tokens
    )


def _is_product(obj: dict[str, Any]) -> bool:
    keys = {str(key).casefold() for key in obj}
    type_value = str(obj.get("@type", "")).casefold()
    if type_value and "product" not in type_value:
        return False
    if keys & {"reviewedproduct", "reviewbody", "reviewtext", "usernickname", "duration", "contenturl"}:
        return False
    return bool(keys & _PRODUCT_KEYS) and (
        bool(keys & set(_COUNT_KEYS + _RATING_KEYS + _AVAILABILITY_KEYS))
        or "@type" in keys
        or any(
            isinstance(value, dict) and _number(_first(value, _COUNT_KEYS)) is not None
            for value in obj.values()
        )
    )


# A listing that sells parts *for* a product is not that product.  These markers are
# generic commerce vocabulary, never a site or candidate name.
_ACCESSORY_MARKERS = (
    "replacement",
    "spare part",
    "spare parts",
    "accessory",
    "accessories",
    "compatible with",
    "compatible for",
    "fits ",
    "부품",
    "액세서리",
    "호환",
    "적합",
)


def _is_accessory_identity(identity: str) -> bool:
    folded = identity.casefold()
    return any(marker in folded for marker in _ACCESSORY_MARKERS)


def _is_collection_item_path(path: str) -> bool:
    """A product-card collection is not a product-detail object."""

    return bool(re.search(r"\.(?:carousel|recommendations?|products?)\[", path, re.I))


@dataclass(slots=True)
class _MicrodataScope:
    path: str
    product: bool
    fields: dict[str, str]
    tag: str


class _MicrodataParser(HTMLParser):
    """Read microdata only while inside an explicitly typed Product scope."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.scopes: list[_MicrodataScope] = []
        self.products: list[_MicrodataScope] = []
        self.index = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {key.casefold(): value or "" for key, value in attrs}
        itemtype = attributes.get("itemtype", "").casefold()
        starts_scope = "itemscope" in attributes
        if starts_scope:
            self.index += 1
            scope = _MicrodataScope(
                path=f"microdata[{self.index}]", product="product" in itemtype.split("/"), fields={}, tag=tag,
            )
            self.scopes.append(scope)
            if scope.product:
                self.products.append(scope)
        prop = attributes.get("itemprop", "").casefold()
        product_scope = next((scope for scope in reversed(self.scopes) if scope.product), None)
        if prop and product_scope:
            value = attributes.get("content") or attributes.get("value") or attributes.get("href")
            if value:
                product_scope.fields[prop] = value

    def handle_endtag(self, tag: str) -> None:
        for index in range(len(self.scopes) - 1, -1, -1):
            if self.scopes[index].tag == tag:
                del self.scopes[index:]
                return


def _microdata_products(text: str, aliases: list[list[str]]) -> Iterator[tuple[str, dict[str, Any]]]:
    if "itemprop" not in text.casefold() or "itemscope" not in text.casefold():
        return
    parser = _MicrodataParser()
    try:
        parser.feed(text)
        parser.close()
    except (AssertionError, ValueError):
        return
    for scope in parser.products:
        fields = scope.fields
        name = fields.get("name")
        count = fields.get("ratingcount") or fields.get("reviewcount")
        if not name or count is None:
            continue
        obj = {
            "@type": "Product",
            "name": name,
            "aggregateRating": {
                "ratingCount": count,
                "ratingValue": fields.get("ratingvalue", ""),
            },
        }
        if _matches_product(obj, aliases):
            yield scope.path, obj


def _product_fields(obj: dict[str, Any]) -> dict[str, Any]:
    return {
        str(key): value
        for key, value in obj.items()
        if str(key).casefold() in _PRODUCT_KEYS | set(_COUNT_KEYS) | set(_RATING_KEYS) | set(_AVAILABILITY_KEYS)
        or str(key).casefold() in {"aggregaterating", "additionalproperty", "specifications", "features"}
    }


def _identity_text(fields: dict[str, Any]) -> str:
    return " ".join(
        _identity_value(fields[key])
        for key in sorted(fields)
        if key.casefold() in _PRODUCT_KEYS and str(fields[key]).strip()
    )


def _identity_value(value: Any) -> str:
    if isinstance(value, dict):
        return " ".join(
            str(nested)
            for key, nested in value.items()
            if str(key).casefold() in _PRODUCT_KEYS | {"short", "displayname"}
            and isinstance(nested, str | int | float)
        )
    return str(value)


def _append_product_contexts(
    out: list[StructuredEvidence],
    seen: set[tuple[str, str]],
    identity: str,
    obj: dict[str, Any],
    provenance: dict[str, Any],
) -> None:
    for metric_path, rating, count in _rating_facts(obj):
        if count is None or count <= 0:
            continue
        fields = {"product": identity, "review_count": count}
        if rating is not None and rating > 0:
            fields["rating"] = rating
        _append(out, seen, "Attention", fields, {**provenance, "json_path": provenance["json_path"] + metric_path})
    availability = _first(obj, _AVAILABILITY_KEYS)
    if _is_concrete(availability):
        _append(out, seen, "Product", {"product": identity, "availability": availability}, provenance)
    specs = {
        str(key): value
        for key, value in obj.items()
        if str(key).casefold() in _SPEC_KEYS and isinstance(value, str | int | float | bool) and _is_concrete(value)
    }
    if specs:
        _append(out, seen, "Technology", {"product": identity, "specifications": specs}, provenance)


def _is_concrete(value: Any) -> bool:
    """A structured fact must carry a real value, not an empty or null placeholder."""

    if isinstance(value, bool):
        return True
    if isinstance(value, int | float):
        return math.isfinite(float(value))
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, dict):
        return any(_is_concrete(nested) for key, nested in value.items() if not str(key).startswith("__"))
    if isinstance(value, list | tuple):
        return any(_is_concrete(item) for item in value)
    return False


def _rating_facts(obj: dict[str, Any]) -> Iterator[tuple[str, float | None, float | None]]:
    """Yield locally paired count/rating values below one candidate Product object."""
    for path, nested in _objects(obj):
        terminal = path.rsplit(".", maxsplit=1)[-1].casefold()
        ancestors = {segment.casefold() for segment in re.findall(r"\.([^.\[]+)", path)}
        if (
            (nested is not obj and _is_product(nested))
            or _is_collection_item_path(path)
            or (nested is not obj and terminal not in {"aggregaterating", "reviewinfo"})
            or bool(ancestors & {"carousel", "recommendation", "recommendations", "products"})
        ):
            continue
        count = _number(_first(nested, _COUNT_KEYS))
        if count is None:
            continue
        yield path, _number(_first(nested, _RATING_KEYS)), count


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

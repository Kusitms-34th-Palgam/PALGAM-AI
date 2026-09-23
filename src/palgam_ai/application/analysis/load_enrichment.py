"""Candidate-bound, reviewed enrichment for the existing BE Block contract."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from palgam_ai.infrastructure.persistence.atomic_file import publish_text_exclusive

TEXT_FIELDS = ("overall_summary", "customer_task", "product_gap", "competitor_activity")
# Closed list from PALGAM-BE Flyway V1__create_erd_schema.sql (mega_trend seed).
MEGA_CODES = frozenset(
    {
        "SINGLE_PERSON",
        "PET",
        "WELLNESS",
        "AGING",
        "SMALL_SPACE",
        "SUSTAINABILITY",
        "SMART_HOME",
        "PREMIUM_CARE",
    }
)


def digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def keywords(identity: Mapping[str, Any], *, terms: list[str] | None = None) -> list[str]:
    """Only copy candidate identity, aliases and explicitly verified seed terms."""
    values = [
        identity.get("title"),
        identity.get("category"),
        *(identity.get("category_terms") or []),
        *(identity.get("feature_terms") or []),
        *(terms or []),
    ]
    for group in identity.get("identity_alias_groups", []):
        values.extend(group)
    result = list(dict.fromkeys(value.strip() for value in values if isinstance(value, str) and value.strip()))
    if not result:
        raise ValueError("loadable candidate requires grounded keywords")
    return result


def trends(
    identity: Mapping[str, Any], taxonomy: str = "", *, pet_evidence: bool = False
) -> list[dict[str, str | int]]:
    """Assign at most two trends from candidate category, identity and reviewed capability taxonomy.

    A pet mention in a generic catalogue is not evidence of a pet-category product.
    """
    category = str(identity.get("category") or "").casefold()
    title = str(identity.get("title") or "").casefold()
    capability = taxonomy.casefold()
    selected: list[tuple[str, str]] = []
    pet_category = "반려" in category and ("pet" in title or "pet-" in capability)
    if pet_category or "pet-" in capability or pet_evidence:
        selected.append(("PET", "pet product identity, reviewed pet capability, or candidate-bound pet use evidence"))
    if any(token in capability for token in ("smart-home", "robot-vacuum", "automation")) or any(
        token in category for token in ("smart_home",)
    ):
        selected.append(("SMART_HOME", "reviewed automation capability or smart-home category"))
    if "health" in category or "health-" in capability:
        selected.append(("WELLNESS", "health category or reviewed health capability"))
    if "aging" in capability or "돌봄" in title or "care-alert" in capability:
        selected.append(("AGING", "reviewed aging capability or seed identity"))
    if "portable" in capability or "small-space" in capability or "소형" in title:
        selected.append(("SMALL_SPACE", "reviewed portable capability or seed identity"))
    if "가상 창문" in title or "projector/ambient" in capability:
        selected.append(("WELLNESS", "ambient virtual-window seed or reviewed capability"))
    if any(token in capability for token in ("garment-care", "coffee/", "floor-care/", "vacuum/")):
        selected.append(("PREMIUM_CARE", "reviewed care capability"))
    result = []
    for code, reason in selected:
        if code not in MEGA_CODES:
            raise ValueError(f"unknown BE mega trend: {code}")
        if code not in {item["code"] for item in result} and len(result) < 2:
            result.append({"code": code, "display_order": len(result) + 1, "rationale": reason})
    return result


def validate_texts(row: Mapping[str, Any], sources: Mapping[str, Any]) -> None:
    """Require field-level source bindings to stored, hashed, candidate-bound excerpts."""
    candidate = row["candidate_id"]
    if not isinstance(sources, Mapping) or not sources:
        raise ValueError(f"{candidate}: no provenance-bound sources")
    for key, source in sources.items():
        if (
            not isinstance(source, Mapping)
            or source.get("candidate_id") != candidate
            or not isinstance(source.get("quote"), str)
            or not source["quote"].strip()
            or not isinstance(source.get("url"), str)
            or not source["url"].strip()
            or source.get("sha256") != digest(source["quote"])
        ):
            raise ValueError(f"{candidate}: invalid source {key}")
    for field in TEXT_FIELDS:
        item = row.get(field)
        if not isinstance(item, Mapping) or not isinstance(item.get("text"), str) or not item["text"].strip():
            raise ValueError(f"{candidate}: missing {field}")
        citations = item.get("sources")
        if not isinstance(citations, list) or not citations or any(key not in sources for key in citations):
            raise ValueError(f"{candidate}: {field} lacks stored provenance")


def validate_enrichment(payload: Mapping[str, Any], candidate_id: str) -> Mapping[str, Any]:
    if payload.get("schema") != "palgam_ai.block_load_enrichment.v1":
        raise ValueError("invalid enrichment schema")
    row = payload.get("rows", {}).get(candidate_id)
    if not isinstance(row, Mapping) or row.get("candidate_id") != candidate_id:
        raise ValueError(f"{candidate_id}: enrichment missing")
    validate_texts(row, row.get("sources"))
    if not isinstance(row.get("keywords"), list) or not row["keywords"]:
        raise ValueError(f"{candidate_id}: keywords missing")
    allowed = keywords(row["identity"], terms=row.get("verified_terms"))
    if any(term not in allowed for term in row["keywords"]) or len(set(row["keywords"])) != len(row["keywords"]):
        raise ValueError(f"{candidate_id}: ungrounded keywords")
    if row.get("pet_evidence") and not any(
        ("pet hair" in source["quote"].casefold() or "반려동물 털" in source["quote"])
        and "spot" in source["url"].casefold()
        for source in row["sources"].values()
    ):
        raise ValueError(f"{candidate_id}: pet mapping lacks candidate-bound use evidence")
    expected = trends(row["identity"], row.get("taxonomy") or "", pet_evidence=row.get("pet_evidence", False))
    if row.get("trends") != expected:
        raise ValueError(f"{candidate_id}: unknown or ungrounded mega trend")
    return row


def publish_enrichment(path: Path, rows: list[dict[str, Any]]) -> None:
    if len({row["candidate_id"] for row in rows}) != len(rows):
        raise ValueError("duplicate candidate")
    payload = {"schema": "palgam_ai.block_load_enrichment.v1", "rows": {row["candidate_id"]: row for row in rows}}
    for candidate_id in payload["rows"]:
        validate_enrichment(payload, candidate_id)
    if not publish_text_exclusive(path, json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"):
        raise FileExistsError(path)


def read_enrichment(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))

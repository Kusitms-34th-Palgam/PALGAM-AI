# ruff: noqa: E501
"""Generate deterministic, offline V10+V11 block-detail load SQL.

The input is deliberately preassembled: a reviewed detail bundle supplies all V9
parent/child fields, the V10 artifact supplies market research, reviewed LG
artifacts supply provenance, and a separate mapping supplies only existing BE
block ids.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections.abc import Mapping
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from palgam_ai.application.analysis.build_block_market_v10_load import validate_load_input
from palgam_ai.application.analysis.load_enrichment import TEXT_FIELDS, validate_enrichment
from palgam_ai.domain.analysis.lg_opportunity import InternalCheckStatus, InternalCheckType


class LoadBundleValidationError(ValueError):
    """Raised when a load cannot satisfy the BE V9/V10/V11 contract."""


PARENT_FIELDS = (
    "formula_version",
    "dataset_version",
    "status",
    "status_reason",
    "overall_score",
    "overall_summary",
    "customer_evidence_score",
    "market_score",
    "market_size_relative_score",
    "recent_growth_relative_score",
    "forecast_growth_relative_score",
    "fit_score",
    "competition_gap_score",
    "lg_opportunity_score",
    "technology_fit_score",
    "customer_channel_fit_score",
    "portfolio_fit_score",
    "market_name",
    "market_scope",
    "current_size_year",
    "current_size_value",
    "current_size_unit",
    "historical_cagr",
    "historical_cagr_note",
    "recent_growth",
    "recent_growth_period",
    "forecast_cagr",
    "market_source_name",
    "market_source_url",
    "judgment",
    "business",
    "customer_task",
    "product_gap",
    "competitor_activity",
    "channels",
    "related_products",
    "related_technologies",
    "internal_checks",
    "analyzed_at",
)
V10_FIELDS = (
    "market_taxonomy",
    "market_mapping_level",
    "market_mapping_rationale",
    "market_scope_type",
    "market_research_status",
    "market_research_status_reason",
    "market_geography",
    "market_currency",
    "market_base_year",
    "market_context_missing_reason",
    "previous_size_year",
    "previous_size_value",
    "previous_size_unit",
    "previous_size_missing_reason",
    "current_size_missing_reason",
    "recent_growth_missing_reason",
    "forecast_cagr_missing_reason",
    "historical_cagr_period_years",
)


def _canonical(value: Any) -> str:
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    except ValueError as error:
        raise LoadBundleValidationError("canonical JSON values must be finite") from error


def _hash(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode()).hexdigest()


def _q(value: Any) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, float) and not math.isfinite(value):
        raise LoadBundleValidationError("SQL values must be finite")
    if isinstance(value, int | float):
        return str(value)
    return "'" + str(value).replace("'", "''") + "'"


def _json(value: Any) -> str:
    return _q(_canonical(value)) + "::jsonb"


def _read(path: Path) -> Mapping[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise LoadBundleValidationError(f"{path}: expected JSON object")
    return value


def _block_id(value: Any, candidate_id: str) -> str:
    if isinstance(value, int) and not isinstance(value, bool) and value > 0:
        return str(value)
    if isinstance(value, str) and value.isdigit() and int(value) > 0 and str(int(value)) == value:
        return value
    raise LoadBundleValidationError(f"{candidate_id}: explicit positive canonical numeric block_id mapping is required")


def _mapping(mapping: Mapping[str, Any], candidate_id: str) -> dict[str, Any]:
    row = mapping.get(candidate_id)
    if not isinstance(row, Mapping):
        raise LoadBundleValidationError(
            f"{candidate_id}: explicit positive canonical numeric block_id mapping is required"
        )
    companies = row.get("companies")
    if not isinstance(companies, Mapping):
        raise LoadBundleValidationError(f"{candidate_id}: configured LG/competitor company mapping is required")
    return {**row, "block_id": _block_id(row.get("block_id"), candidate_id)}


def _v10_parent(row: Mapping[str, Any]) -> dict[str, Any]:
    values = row["values"]
    missing = values["missing_reasons"]
    citations = row["citations"]
    first = citations[0] if citations else {}
    return {
        "market_taxonomy": row["market_taxonomy"],
        "market_mapping_level": row["mapping_level"],
        "market_mapping_rationale": row["mapping_rationale"],
        "market_scope_type": row["scope_type"],
        "market_research_status": row["research_status"],
        "market_research_status_reason": row["research_reason"],
        "market_geography": row["geography"],
        "market_currency": row["currency"],
        "market_base_year": values["current_year"],
        "market_context_missing_reason": None,
        "previous_size_year": values["previous_year"],
        "previous_size_value": values["previous_size"],
        "previous_size_unit": row["unit"],
        "previous_size_missing_reason": missing.get("PREVIOUS_SIZE"),
        "current_size_missing_reason": missing.get("CURRENT_SIZE"),
        "recent_growth_missing_reason": missing.get("RECENT_GROWTH"),
        "forecast_cagr_missing_reason": missing.get("FORECAST_CAGR"),
        "historical_cagr_period_years": values.get("historical_cagr_period_years"),
        "market_source_name": first.get("publisher"),
        "market_source_url": first.get("source_url"),
        "current_size_year": values["current_year"],
        "current_size_value": values["current_size"],
        "current_size_unit": row["unit"],
        "historical_cagr": values["historical_cagr"],
        "historical_cagr_note": missing.get("HISTORICAL_CAGR"),
        "recent_growth": values["recent_growth"],
        "recent_growth_period": values.get("recent_growth_period"),
        "forecast_cagr": values["forecast_cagr"],
        "market_score": row["market_score"],
    }


def _observation_id(candidate_id: str, item: Mapping[str, Any], role: str, slot: int | None) -> str:
    identity = {
        "candidate_id": candidate_id,
        "company_key": item["company_key"],
        "name": item["name"],
        "kind": item["kind"],
        "url": item["url"],
        "retrieved_at": item["retrieved_at"],
        "document_sha256": item.get("document_sha256"),
        "review_version": item["review_version"],
        "review_source_role": item.get("source_role"),
        "role": role,
        "slot": slot,
    }
    return "lgobs-" + _hash(identity)[:48]


def normalize_lg_reviews(payload: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    """Return canonical reviewed records from a review batch or legacy load rows.

    Canonical input is ``{"reviews": [<lg_opportunity_review.v1>, ...]}``.
    Legacy ``rows`` remains accepted only as a documented load projection.
    """
    if payload.get("schema") == "palgam_ai.lg_opportunity_review.v1":
        reviews = [payload]
        label = "LG review"
    elif isinstance(payload.get("reviews"), list):
        reviews = payload["reviews"]
        label = "LG reviews"
    elif isinstance(payload.get("rows"), list):
        reviews = []
        for row in payload["rows"]:
            if not isinstance(row, Mapping):
                raise LoadBundleValidationError("LG rows must contain objects")
            reviews.append(
                {
                    "candidate_id": row.get("candidate_id"),
                    "observations": row.get("observations"),
                    "opportunity": {
                        "gapStatus": row.get("gap_status"),
                        "competitorGap": row.get("competition_gap_score"),
                        "publicOpportunityScore": row.get("lg_opportunity_score"),
                    },
                    "internal_checks": row.get("internal_checks", []),
                }
            )
        label = "LG rows"
    else:
        raise LoadBundleValidationError("LG input requires canonical nonempty reviews")
    return _candidate_rows(reviews, label)


def combine_lg_reviews(payloads: list[Mapping[str, Any]]) -> dict[str, Any]:
    """Combine individual reviewed files and/or review batches into canonical input."""
    reviews: list[Mapping[str, Any]] = []
    for payload in payloads:
        reviews.extend(normalize_lg_reviews(payload).values())
    _candidate_rows(reviews, "combined LG reviews")
    return {"schema": "palgam_ai.lg_opportunity_review_load.v1", "reviews": reviews}


def _candidate_rows(rows: Any, label: str) -> dict[str, Mapping[str, Any]]:
    if not isinstance(rows, list) or not rows:
        raise LoadBundleValidationError(f"{label} rows must be a nonempty list")
    result: dict[str, Mapping[str, Any]] = {}
    for row in rows:
        if not isinstance(row, Mapping) or not isinstance(row.get("candidate_id"), str) or not row["candidate_id"]:
            raise LoadBundleValidationError(f"{label} rows require candidate_id")
        candidate_id = row["candidate_id"]
        if candidate_id in result:
            raise LoadBundleValidationError(f"{label} candidate IDs must be unique")
        result[candidate_id] = row
    return result


def _scored_observations(candidate_id: str, gap: str, observations: list[dict[str, Any]]) -> None:
    if gap == "UNKNOWN":
        return
    lg_items = [item for item in observations if item["source_role"] == "LG"]
    competitors = [item for item in observations if item["source_role"] == "COMPETITOR"]
    if not lg_items or any(item["status"] != "CONFIRMED" for item in observations):
        raise LoadBundleValidationError(f"{candidate_id}: scored gap states require only CONFIRMED provenance")
    slots = [item["competitor_slot"] for item in competitors]
    if sorted(slots) != [1, 2, 3, 4]:
        raise LoadBundleValidationError(
            f"{candidate_id}: scored gap states require exactly competitor slots 1 through 4"
        )
    if gap == "PROVISIONAL_GAP":
        if any(item["capability_match"] is not False for item in lg_items) or any(
            item["capability_match"] is not True for item in competitors
        ):
            raise LoadBundleValidationError(f"{candidate_id}: PROVISIONAL_GAP requires LG false and competitors true")
        return


def _validate_parent(candidate_id: str, parent: Mapping[str, Any]) -> None:
    scores = (parent["customer_evidence_score"], parent["market_score"], parent["lg_opportunity_score"])
    overall = parent["overall_score"]
    if any(
        value is not None
        and (isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value))
        for value in (*scores, overall)
    ):
        raise LoadBundleValidationError(f"{candidate_id}: scores must be finite numbers or null")
    if overall is not None:
        if parent["status"] != "READY" or any(value is None for value in scores):
            raise LoadBundleValidationError(f"{candidate_id}: overall requires READY and E5, M, O")
        expected = (sum(Decimal(str(value)) for value in scores) / Decimal(3)).quantize(Decimal("0.01"), ROUND_HALF_UP)
        if Decimal(str(overall)) != expected:
            raise LoadBundleValidationError(f"{candidate_id}: overall must equal rounded mean(E5, M, O)")
    elif parent["status"] == "READY":
        raise LoadBundleValidationError(f"{candidate_id}: READY requires E5, M, O, and overall")


def assemble_bundle(
    detail: Mapping[str, Any], v10: Mapping[str, Any], lg: Mapping[str, Any], mapping: Mapping[str, Any]
) -> list[dict[str, Any]]:
    """Validate explicit artifacts and return semantic rows in stable order."""
    validate_load_input(v10)
    if detail.get("schema") != "palgam_ai.block_detail_load_bundle.v1":
        raise LoadBundleValidationError("unexpected detail bundle schema")
    detail_rows = _candidate_rows(detail.get("rows"), "detail")
    v10_rows = _candidate_rows(v10.get("rows"), "V10")
    lg_rows = normalize_lg_reviews(lg)
    mapping_ids = set(mapping)
    candidate_ids = set(detail_rows)
    if candidate_ids != set(v10_rows) or candidate_ids != set(lg_rows) or candidate_ids != mapping_ids:
        raise LoadBundleValidationError("detail, V10, LG, and mapping candidate sets must agree exactly")
    output = []
    for candidate_id, detail_row in detail_rows.items():
        configured = _mapping(mapping, candidate_id)
        if _block_id(v10_rows[candidate_id].get("block_id"), candidate_id) != configured["block_id"]:
            raise LoadBundleValidationError(f"{candidate_id}: V10 block_id must match explicit mapping")
        parent = detail_row.get("parent")
        if not isinstance(parent, Mapping):
            raise LoadBundleValidationError(f"{candidate_id}: parent is required")
        absent = [field for field in PARENT_FIELDS if field not in parent]
        if absent:
            raise LoadBundleValidationError(f"{candidate_id}: parent fields missing: {', '.join(absent)}")
        merged = dict(parent)
        merged.update(_v10_parent(v10_rows[candidate_id]))
        lg_row = lg_rows[candidate_id]
        opportunity = lg_row.get("opportunity")
        if not isinstance(opportunity, Mapping):
            raise LoadBundleValidationError(f"{candidate_id}: reviewed opportunity is required")
        gap = opportunity.get("gapStatus")
        if gap not in {"UNKNOWN", "PROVISIONAL_GAP", "CONFIRMED"}:
            raise LoadBundleValidationError(f"{candidate_id}: invalid reviewed opportunity gapStatus")
        reviewed_scores = {
            "competition_gap_score": opportunity.get("competitorGap"),
            "lg_opportunity_score": opportunity.get("publicOpportunityScore"),
        }
        if gap == "UNKNOWN":
            if any(value is not None for value in reviewed_scores.values()):
                raise LoadBundleValidationError(f"{candidate_id}: UNKNOWN reviewed opportunity scores must be null")
        elif any(
            isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value)
            for value in reviewed_scores.values()
        ):
            raise LoadBundleValidationError(f"{candidate_id}: reviewed opportunity scores must be finite numbers")
        for field, value in reviewed_scores.items():
            supplied = parent[field]
            if supplied is not None and supplied != value:
                raise LoadBundleValidationError(f"{candidate_id}: detail {field} disagrees with reviewed opportunity")
        merged["gap_status"] = gap
        merged.update(reviewed_scores)
        observations = []
        raw_observations = lg_row.get("observations")
        if not isinstance(raw_observations, list):
            raise LoadBundleValidationError(f"{candidate_id}: observations must be a list")
        companies: set[str] = set()
        for item in raw_observations:
            if not isinstance(item, Mapping):
                raise LoadBundleValidationError(f"{candidate_id}: observation must be an object")
            company_key = item.get("company_key")
            if not isinstance(company_key, str) or not company_key or company_key in companies:
                raise LoadBundleValidationError(f"{candidate_id}: observation companies must be unique")
            companies.add(company_key)
            config = configured["companies"].get(company_key)
            if not isinstance(config, Mapping) or config.get("role") not in {"LG", "COMPETITOR"}:
                raise LoadBundleValidationError(f"{candidate_id}: no explicit BE role mapping for {company_key!r}")
            role, slot = config["role"], config.get("slot")
            if role == "LG" and slot is not None or role == "COMPETITOR" and slot not in {1, 2, 3, 4}:
                raise LoadBundleValidationError(f"{candidate_id}: invalid configured slot for {company_key!r}")
            status = item.get("status")
            if status not in {"CONFIRMED", "UNKNOWN"} or (
                status == "UNKNOWN" and item.get("capability_match") is not None
            ):
                raise LoadBundleValidationError(f"{candidate_id}: invalid reviewed observation status")
            if status == "CONFIRMED" and (
                not isinstance(item.get("capability_match"), bool) or not item.get("document_sha256")
            ):
                raise LoadBundleValidationError(f"{candidate_id}: CONFIRMED provenance is incomplete")
            if item.get("kind") not in {"product", "technology", "PRODUCT", "TECHNOLOGY"}:
                raise LoadBundleValidationError(f"{candidate_id}: observation kind must be product or technology")
            required = ("capability_taxonomy", "name", "url", "retrieved_at", "review_version")
            if any(not isinstance(item.get(field), str) or not item[field].strip() for field in required):
                raise LoadBundleValidationError(f"{candidate_id}: observation provenance is structurally incomplete")
            observations.append(
                {
                    **item,
                    "company": config.get("display_name", company_key),
                    "kind": str(item["kind"]).upper(),
                    "review_source_role": item.get("source_role"),
                    "source_role": role,
                    "competitor_slot": slot,
                    "observation_id": _observation_id(candidate_id, item, role, slot),
                }
            )
        checks = lg_row.get("internal_checks", opportunity.get("internalChecks", []))
        if not isinstance(checks, list):
            raise LoadBundleValidationError(f"{candidate_id}: internal_checks must be a list")
        check_types: set[str] = set()
        for check in checks:
            if not isinstance(check, Mapping) or set(check) != {"type", "status", "note"}:
                raise LoadBundleValidationError(f"{candidate_id}: internal checks require exactly type, status, note")
            if check["type"] not in InternalCheckType or check["status"] not in InternalCheckStatus:
                raise LoadBundleValidationError(f"{candidate_id}: invalid internal check type or status")
            if check["type"] in check_types:
                raise LoadBundleValidationError(f"{candidate_id}: internal check types must be unique")
            check_types.add(check["type"])
            if check["note"] is not None and (not isinstance(check["note"], str) or not check["note"].strip()):
                raise LoadBundleValidationError(f"{candidate_id}: internal check note must be nonempty or null")
        _scored_observations(candidate_id, gap, observations)
        _validate_parent(candidate_id, merged)
        customer_evidence = detail_row.get("customer_evidence", [])
        if not isinstance(customer_evidence, list):
            raise LoadBundleValidationError(f"{candidate_id}: customer evidence must be a list")
        for item in customer_evidence:
            if not isinstance(item, Mapping) or any(
                not isinstance(item.get(field), str) or not item[field].strip()
                for field in ("source_type", "source_role", "channel", "canonical_key")
            ):
                raise LoadBundleValidationError(f"{candidate_id}: customer evidence requires V11 classification")
        output.append(
            {
                "candidate_id": candidate_id,
                "block_id": configured["block_id"],
                "parent": merged,
                "citations": v10_rows[candidate_id]["citations"],
                "observations": sorted(observations, key=lambda x: x["observation_id"]),
                "internal_checks": sorted(checks, key=lambda x: x["type"]),
                "customer_axes": detail_row.get("customer_axes", []),
                "customer_evidence": customer_evidence,
                "market_series": detail_row.get("market_series", []),
            }
        )
    return sorted(output, key=lambda row: (int(row["block_id"]), row["candidate_id"]))


def _insert_values(fields: tuple[str, ...], values: Mapping[str, Any]) -> str:
    return ", ".join(
        _json(values[field])
        if field in {"channels", "related_products", "related_technologies", "internal_checks"}
        else _q(values[field])
        for field in fields
    )


def render_sql(rows: list[dict[str, Any]], rollback: bool = False) -> str:
    """Render byte-stable SQL with a no-mutation exact replay branch."""
    for row in rows:
        for field in TEXT_FIELDS:
            if not isinstance(row["parent"].get(field), str) or not row["parent"][field].strip():
                raise LoadBundleValidationError(f"{row['candidate_id']}: {field} must be nonempty")
    lines = [
        "-- Generated deterministic V10+V11 load; execute only against migrated PALGAM-BE.",
        "BEGIN;",
        "DO $$ BEGIN IF to_regclass('block_lg_opportunity_observation') IS NULL OR to_regprocedure('verify_block_detail_snapshot_input_bundle(bigint,character,character)') IS NULL THEN RAISE EXCEPTION 'PALGAM-BE V11 contract is required'; END IF; END $$;",
    ]
    fields = PARENT_FIELDS + V10_FIELDS + ("gap_status", "input_bundle_sha256", "canonical_content_sha256")
    for row in rows:
        semantic_input = {key: value for key, value in row.items() if key != "block_id"}
        input_hash = _hash(semantic_input)
        content_hash = _hash(
            {
                "parent": row["parent"],
                "citations": row["citations"],
                "observations": row["observations"],
                "internal_checks": row["internal_checks"],
                "customer_axes": row["customer_axes"],
                "customer_evidence": row["customer_evidence"],
                "market_series": row["market_series"],
            }
        )
        parent = {**row["parent"], "input_bundle_sha256": input_hash, "canonical_content_sha256": content_hash}
        bid = row["block_id"]
        counts = (
            len(row["citations"]),
            len(row["observations"]),
            len(row["internal_checks"]),
            len(row["customer_axes"]),
            len(row["customer_evidence"]),
            len(row["market_series"]),
        )
        lines += [
            f"-- candidate {row['candidate_id']}",
            "DO $$ DECLARE existing_id bigint; snapshot_id bigint; BEGIN",
            f"  IF NOT EXISTS (SELECT 1 FROM block WHERE id = {bid}) THEN RAISE EXCEPTION 'mapped block % does not exist', {bid}; END IF;",
            f"  SELECT verify_block_detail_snapshot_input_bundle({bid}, '{input_hash}', '{content_hash}') INTO existing_id;",
            # A new append and an exact replay both reject an accidental loss of
            # text that a prior version retained.
            f"  IF EXISTS (SELECT 1 FROM block_detail_snapshot previous WHERE previous.block_id = {bid} AND ("
            + " OR ".join(
                f"(nullif(btrim(previous.{field}), '') IS NOT NULL AND nullif(btrim({_q(parent[field])}), '') IS NULL)"
                for field in TEXT_FIELDS
            )
            + f")) THEN RAISE EXCEPTION 'detail text regression for block %', {bid}; END IF;",
            "  IF existing_id IS NOT NULL THEN",
            # ``snapshot_id`` is also a local variable in this block, so every replayed
            # column must be table-qualified or PostgreSQL cannot resolve the reference.
            f"    IF (SELECT canonical_content_sha256 FROM block_detail_snapshot WHERE block_detail_snapshot.id = existing_id) <> '{content_hash}' OR (SELECT count(*) FROM block_market_citation WHERE block_market_citation.snapshot_id = existing_id) <> {counts[0]} OR (SELECT count(*) FROM block_lg_opportunity_observation WHERE block_lg_opportunity_observation.snapshot_id = existing_id) <> {counts[1]} OR (SELECT count(*) FROM block_lg_opportunity_internal_check WHERE block_lg_opportunity_internal_check.snapshot_id = existing_id) <> {counts[2]} OR (SELECT count(*) FROM block_customer_evidence_axis WHERE block_customer_evidence_axis.snapshot_id = existing_id) <> {counts[3]} OR (SELECT count(*) FROM block_customer_evidence WHERE block_customer_evidence.snapshot_id = existing_id) <> {counts[4]} OR (SELECT count(*) FROM block_market_series WHERE block_market_series.snapshot_id = existing_id) <> {counts[5]} THEN RAISE EXCEPTION 'exact replay content mismatch for block %', {bid}; END IF;",
            "    RETURN; END IF;",
            f"  INSERT INTO block_detail_snapshot (block_id, version, {', '.join(fields)}, created_at, updated_at) VALUES ({bid}, (SELECT coalesce(max(version), 0) + 1 FROM block_detail_snapshot WHERE block_id = {bid}), {_insert_values(fields, parent)}, now(), now()) RETURNING id INTO snapshot_id;",
        ]
        for index, citation in enumerate(sorted(row["citations"], key=lambda x: (x["metric"], x["source_url"])), 1):
            lines.append(
                f"  INSERT INTO block_market_citation (snapshot_id, display_order, cited_for, source_name, source_url, citation, captured_at) VALUES (snapshot_id, {index}, {_q(citation['metric'])}, {_q(citation['publisher'])}, {_q(citation['source_url'])}, {_q(citation['quote'])}, {_q(citation['retrieved_at'])}::timestamptz);"
            )
        for item in row["observations"]:
            observation_values = ", ".join(
                _q(item.get(key)) if key != "retrieved_at" else _q(item[key]) + "::timestamptz"
                for key in (
                    "observation_id",
                    "capability_taxonomy",
                    "company",
                    "kind",
                    "name",
                    "status",
                    "capability_match",
                    "url",
                    "retrieved_at",
                    "document_sha256",
                    "review_version",
                    "quote",
                    "source_role",
                    "competitor_slot",
                )
            )
            lines.append(
                "  INSERT INTO block_lg_opportunity_observation (snapshot_id, observation_id, "
                "capability_taxonomy, company, subject_kind, name, observation_status, capability_match, "
                "url, retrieved_at, document_sha256, review_version, quote, source_role, competitor_slot) "
                f"VALUES (snapshot_id, {observation_values});"
            )
        for check in row["internal_checks"]:
            lines.append(
                f"  INSERT INTO block_lg_opportunity_internal_check (snapshot_id, check_type, check_status, note) VALUES (snapshot_id, {_q(check['type'])}, {_q(check['status'])}, {_q(check.get('note'))});"
            )
        for index, item in enumerate(row["customer_axes"], 1):
            lines.append(
                f"  INSERT INTO block_customer_evidence_axis (snapshot_id, display_order, name, score, reason, tone) VALUES (snapshot_id, {index}, {_q(item['name'])}, {_q(item['score'])}, {_q(item['reason'])}, {_q(item['tone'])});"
            )
        for index, item in enumerate(row["customer_evidence"], 1):
            lines.append(
                "  INSERT INTO block_customer_evidence (snapshot_id, display_order, title, evidence_date, "
                "summary, url, source_type, source_role, channel, canonical_key, duplicate_of_canonical_key) "
                f"VALUES (snapshot_id, {index}, {_q(item['title'])}, {_q(item.get('date'))}::date, "
                f"{_q(item['summary'])}, {_q(item['url'])}, {_q(item['source_type'])}, {_q(item['source_role'])}, "
                f"{_q(item['channel'])}, {_q(item['canonical_key'])}, {_q(item.get('duplicate_of_canonical_key'))});"
            )
        for index, item in enumerate(row["market_series"], 1):
            lines.append(
                f"  INSERT INTO block_market_series (snapshot_id, display_order, series_year, value, unit) VALUES (snapshot_id, {index}, {_q(item['year'])}, {_q(item['value'])}, {_q(item['unit'])});"
            )
        lines.append("END $$;")
    lines += [
        "SELECT assert_block_detail_snapshot_complete();",
        "SELECT assert_block_customer_evidence_classification_complete();",
        "SELECT assert_block_market_research_complete();",
        "SELECT assert_block_lg_opportunity_provenance_complete();",
        "ROLLBACK;" if rollback else "COMMIT;",
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("detail", type=Path)
    parser.add_argument("v10", type=Path)
    parser.add_argument("lg", type=Path)
    parser.add_argument("mapping", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--rollback", action="store_true")
    parser.add_argument("--enrichment", type=Path, required=True)
    args = parser.parse_args()
    enrichment = _read(args.enrichment)
    rows = assemble_bundle(_read(args.detail), _read(args.v10), _read(args.lg), _read(args.mapping))
    if set(enrichment.get("rows", {})) != {row["candidate_id"] for row in rows}:
        raise LoadBundleValidationError("enrichment candidate sets must agree exactly")
    for row in rows:
        enriched = validate_enrichment(enrichment, row["candidate_id"])
        for field in TEXT_FIELDS:
            if row["parent"][field] != enriched[field]["text"]:
                raise LoadBundleValidationError(f"{row['candidate_id']}: {field} differs from immutable artifact")
        row["enrichment_sha256"] = _hash(enriched)
    args.output.write_text(
        render_sql(rows, args.rollback),
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

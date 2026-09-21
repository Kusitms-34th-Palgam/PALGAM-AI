# ruff: noqa: E501
"""Generate deterministic, offline V10+V11 block-detail load SQL.

The input is deliberately preassembled: a reviewed detail bundle supplies all V9
parent/child fields, the V10 artifact supplies market research, LG review rows
supply provenance, and a separate mapping supplies only existing BE block ids.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from palgam_ai.application.analysis.build_block_market_v10_load import validate_load_input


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
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _hash(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode()).hexdigest()


def _q(value: Any) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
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


def _mapping(mapping: Mapping[str, Any], candidate_id: str) -> Mapping[str, Any]:
    row = mapping.get(candidate_id)
    if not isinstance(row, Mapping) or not isinstance(row.get("block_id"), str) or not row["block_id"].isdigit():
        raise LoadBundleValidationError(f"{candidate_id}: explicit numeric block_id mapping is required")
    companies = row.get("companies")
    if not isinstance(companies, Mapping):
        raise LoadBundleValidationError(f"{candidate_id}: configured LG/competitor company mapping is required")
    return row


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
        "historical_cagr_period_years": None,
        "market_source_name": first.get("publisher"),
        "market_source_url": first.get("source_url"),
        "current_size_year": values["current_year"],
        "current_size_value": values["current_size"],
        "current_size_unit": row["unit"],
        "historical_cagr": values["historical_cagr"],
        "historical_cagr_note": missing.get("HISTORICAL_CAGR"),
        "recent_growth": values["recent_growth"],
        "forecast_cagr": values["forecast_cagr"],
        "market_score": row["market_score"],
    }


def _observation_id(candidate_id: str, item: Mapping[str, Any], role: str, slot: int | None) -> str:
    identity = {
        "candidate_id": candidate_id,
        "company": item["company"],
        "name": item["name"],
        "kind": item["kind"],
        "url": item["url"],
        "retrieved_at": item["retrieved_at"],
        "document_sha256": item.get("document_sha256"),
        "review_version": item["review_version"],
        "role": role,
        "slot": slot,
    }
    return "lgobs-" + _hash(identity)[:48]


def assemble_bundle(
    detail: Mapping[str, Any], v10: Mapping[str, Any], lg: Mapping[str, Any], mapping: Mapping[str, Any]
) -> list[dict[str, Any]]:
    """Validate explicit artifacts and return semantic rows in stable order."""
    validate_load_input(v10)
    if detail.get("schema") != "palgam_ai.block_detail_load_bundle.v1":
        raise LoadBundleValidationError("unexpected detail bundle schema")
    v10_rows = {str(row["candidate_id"]): row for row in v10["rows"]}
    lg_rows = {str(row["candidate_id"]): row for row in lg.get("rows", []) if isinstance(row, Mapping)}
    output = []
    for detail_row in detail.get("rows", []):
        if not isinstance(detail_row, Mapping) or not isinstance(detail_row.get("candidate_id"), str):
            raise LoadBundleValidationError("detail rows require candidate_id")
        candidate_id = detail_row["candidate_id"]
        if candidate_id not in v10_rows or candidate_id not in lg_rows:
            raise LoadBundleValidationError(f"{candidate_id}: V10 and reviewed LG inputs are required")
        configured = _mapping(mapping, candidate_id)
        parent = detail_row.get("parent")
        if not isinstance(parent, Mapping):
            raise LoadBundleValidationError(f"{candidate_id}: parent is required")
        absent = [field for field in PARENT_FIELDS if field not in parent]
        if absent:
            raise LoadBundleValidationError(f"{candidate_id}: parent fields missing: {', '.join(absent)}")
        merged = dict(parent)
        merged.update(_v10_parent(v10_rows[candidate_id]))
        lg_row = lg_rows[candidate_id]
        gap = lg_row.get("gap_status")
        if gap not in {"UNKNOWN", "PROVISIONAL_GAP", "CONFIRMED"}:
            raise LoadBundleValidationError(f"{candidate_id}: invalid gap_status")
        merged["gap_status"] = gap
        expected = {"UNKNOWN": (None, None), "PROVISIONAL_GAP": (100, 100)}.get(gap)
        if expected and (merged["competition_gap_score"], merged["lg_opportunity_score"]) != expected:
            raise LoadBundleValidationError(f"{candidate_id}: gap status does not match V11 score truth table")
        observations = []
        for item in lg_row.get("observations", []):
            if not isinstance(item, Mapping):
                raise LoadBundleValidationError(f"{candidate_id}: observation must be an object")
            company = item.get("company")
            config = configured["companies"].get(company)
            if not isinstance(config, Mapping) or config.get("role") not in {"LG", "COMPETITOR"}:
                raise LoadBundleValidationError(f"{candidate_id}: no explicit BE role mapping for {company!r}")
            role, slot = config["role"], config.get("slot")
            if role == "LG" and slot is not None or role == "COMPETITOR" and slot not in {1, 2, 3, 4}:
                raise LoadBundleValidationError(f"{candidate_id}: invalid configured slot for {company!r}")
            status = item.get("status")
            if status not in {"CONFIRMED", "UNKNOWN"} or (
                status == "UNKNOWN" and item.get("capability_match") is not None
            ):
                raise LoadBundleValidationError(f"{candidate_id}: invalid reviewed observation status")
            if status == "CONFIRMED" and (
                not isinstance(item.get("capability_match"), bool)
                or not item.get("quote")
                or not item.get("document_sha256")
            ):
                raise LoadBundleValidationError(f"{candidate_id}: CONFIRMED provenance is incomplete")
            observations.append(
                {
                    **item,
                    "source_role": role,
                    "competitor_slot": slot,
                    "observation_id": _observation_id(candidate_id, item, role, slot),
                }
            )
        checks = lg_row.get("internal_checks", [])
        if len({check.get("type") for check in checks if isinstance(check, Mapping)}) != len(checks):
            raise LoadBundleValidationError(f"{candidate_id}: internal check types must be unique")
        output.append(
            {
                "candidate_id": candidate_id,
                "block_id": configured["block_id"],
                "parent": merged,
                "citations": v10_rows[candidate_id]["citations"],
                "observations": sorted(observations, key=lambda x: x["observation_id"]),
                "internal_checks": sorted(checks, key=lambda x: x["type"]),
                "customer_axes": detail_row.get("customer_axes", []),
                "customer_evidence": detail_row.get("customer_evidence", []),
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
            "  IF existing_id IS NOT NULL THEN",
            f"    IF (SELECT canonical_content_sha256 FROM block_detail_snapshot WHERE id = existing_id) <> '{content_hash}' OR (SELECT count(*) FROM block_market_citation WHERE snapshot_id = existing_id) <> {counts[0]} OR (SELECT count(*) FROM block_lg_opportunity_observation WHERE snapshot_id = existing_id) <> {counts[1]} OR (SELECT count(*) FROM block_lg_opportunity_internal_check WHERE snapshot_id = existing_id) <> {counts[2]} OR (SELECT count(*) FROM block_customer_evidence_axis WHERE snapshot_id = existing_id) <> {counts[3]} OR (SELECT count(*) FROM block_customer_evidence WHERE snapshot_id = existing_id) <> {counts[4]} OR (SELECT count(*) FROM block_market_series WHERE snapshot_id = existing_id) <> {counts[5]} THEN RAISE EXCEPTION 'exact replay content mismatch for block %', {bid}; END IF;",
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
                f"  INSERT INTO block_customer_evidence (snapshot_id, display_order, title, evidence_date, summary, url) VALUES (snapshot_id, {index}, {_q(item['title'])}, {_q(item.get('date'))}::date, {_q(item['summary'])}, {_q(item['url'])});"
            )
        for index, item in enumerate(row["market_series"], 1):
            lines.append(
                f"  INSERT INTO block_market_series (snapshot_id, display_order, series_year, value, unit) VALUES (snapshot_id, {index}, {_q(item['year'])}, {_q(item['value'])}, {_q(item['unit'])});"
            )
        lines.append("END $$;")
    lines += [
        "SELECT assert_block_detail_snapshot_complete();",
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
    args = parser.parse_args()
    args.output.write_text(
        render_sql(
            assemble_bundle(_read(args.detail), _read(args.v10), _read(args.lg), _read(args.mapping)), args.rollback
        ),
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

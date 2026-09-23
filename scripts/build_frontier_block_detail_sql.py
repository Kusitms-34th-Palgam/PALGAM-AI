# ruff: noqa: E501
"""Generate new-Block V10+V11 detail load SQL for the reviewed frontier cohort.

This is a one-shot load generator for the 2026-09-21 frontier cohort. It creates
new block rows keyed by external_key (= candidate id), then appends one V10+V11
block_detail_snapshot per candidate with its customer-evidence, market, and
LG-opportunity children.

Deliberate boundaries:

- It never re-collects sources, re-scores M or O, or fills a missing value.
- E5 uses the stored provisional (non-null mean) score when the strict five-axis
  mean is incomplete, and keeps customer_evidence_score NULL when no axis was
  assessed. Missing is never replaced with 0 or 50.
- market_size_relative_score / recent_growth_relative_score /
  forecast_growth_relative_score carry the matching absolute-rubric components
  because BE V9 ck_block_detail_snapshot_market_inputs still requires all three
  whenever market_score is present. They are stored absolute-v2 components, not a
  new relative ranking.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from palgam_ai.application.analysis.load_enrichment import (
    TEXT_FIELDS,
    digest,
    read_enrichment,
    validate_enrichment,
)

AXES = ("Pain", "Attention", "Product", "Technology", "Commitment")
AXIS_LABELS = {
    "Pain": "\ubb38\uc81c \uacbd\ud5d8",
    "Attention": "\uad00\uc2ec \uc2e0\ud638",
    "Product": "\uc81c\ud488 \ub4f1\uc7a5",
    "Technology": "\ud574\uacb0 \uac00\ub2a5\uc131",
    "Commitment": "\uad6c\ub9e4\u00b7\uc0ac\uc6a9 \ud589\ub3d9",
}
DATASET_VERSION = "frontier-2026-09-22-absolute-v2-provisional-e5-partial-overall-v1"
COMPANY_NAMES = {
    "lg": "LG",
    "samsung-electronics": "Samsung Electronics",
    "google": "Google",
    "apple": "Apple",
    "amazon": "Amazon",
    "roku": "Roku",
    "roborock": "Roborock",
    "ecovacs": "ECOVACS",
    "dyson": "Dyson",
    "sharkninja": "SharkNinja",
    "miele": "Miele",
    "dreame": "Dreame",
    "karcher": "K\u00e4rcher",
    "instant-brands": "Instant Brands",
    "philips": "Philips",
    "ikea": "IKEA",
    "xiaomi": "Xiaomi",
}


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _q(value: Any) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return repr(value)
    return "'" + str(value).replace("'", "''") + "'"


def _round2(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _sha(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _excerpt(content: str, limit: int = 400) -> str:
    marker = "[BEGIN UNTRUSTED WEB CONTENT]"
    body = content.split(marker, 1)[1] if marker in content else content
    body = " ".join(line.strip() for line in body.splitlines() if line.strip())
    return body[:limit].strip()


def _business_division(category: str | None) -> str:
    text = category or ""
    if "\uc8fc\ubc29" in text or "\uc870\ub9ac" in text:
        return "KITCHEN_SOLUTION"
    return "LIVING_SOLUTION"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worktree", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--enrichment", type=Path, required=True)
    args = parser.parse_args()
    root = args.worktree

    evidence = _load(
        root
        / "data/2026-09-22/emo-e5-policy-provisional-replay-20260922-05"
        / "attention-signal-v2/issue-31-customer-evidence-immutable.json"
    )
    observations = _load(
        root / "data/2026-09-20/frontier-product-evidence-20260920-02/frontier-market-observations-v3.json"
    )["observations"]
    scores = _load(
        root / "data/2026-09-20/frontier-product-evidence-20260920-02/frontier-market-provisional-scores-v3.json"
    )["scores"]
    reviews = _load(root / "data/2026-09-21/lg-opportunity-frontier-evidence-20260921-01/reviewed-01.json")["reviews"]
    o_v2 = _load(root / "docs/research/lg-opportunity-o-v2-2026-09-21/results.json")["reviews"]
    entities = _load(root / "data/2026-09-20/frontier-product-evidence-20260920-02/entities.json")["entities"]
    pages = _load(root / "data/2026-09-21/lg-opportunity-frontier-evidence-20260921-01/merged-01.json")["pages"]

    ev = {row["candidate_id"]: row for row in evidence["seeds"]}
    obs = {row["candidate_id"]: row for row in observations}
    sc = {row["candidate_id"]: row for row in scores}
    lg = {row["candidate_id"]: row for row in reviews}
    enrichment = read_enrichment(args.enrichment)
    if set(enrichment.get("rows", {})) != set(lg):
        raise ValueError("enrichment must cover exactly the reviewed candidates")
    o2 = {row["candidate_id"]: row for row in o_v2}
    ent = {row["id"]: row for row in entities}
    page_by_key = {(row["candidate_id"], row["url"]): row for row in pages}

    lines: list[str] = [
        "-- Generated V10+V11 detail load for new frontier Blocks.",
        "-- Execute only against a PALGAM-BE database with Flyway V10+V11 applied.",
        "BEGIN;",
        "DO $$ BEGIN",
        "  IF to_regclass('block_lg_opportunity_observation') IS NULL THEN",
        "    RAISE EXCEPTION 'PALGAM-BE V11 contract is required';",
        "  END IF;",
        "END $$;",
    ]

    for candidate_id in sorted(lg):
        enriched = validate_enrichment(enrichment, candidate_id)
        review = lg[candidate_id]
        opportunity = review["opportunity"]
        entity = ent.get(candidate_id, {})
        title = entity.get("title") or candidate_id
        category = entity.get("category")
        evidence_row = ev.get(candidate_id, {})
        score_row = sc.get(candidate_id, {})
        market_row = obs.get(candidate_id)
        v2 = o2.get(candidate_id, {})

        axis_values = [(evidence_row.get("axes") or {}).get(axis, {}).get("score") for axis in AXES]
        strict = None if any(value is None for value in axis_values) else _round2(sum(axis_values) / 5)
        provisional = evidence_row.get("provisional_customer_evidence_score") or {}
        e5 = strict if strict is not None else provisional.get("score")
        market = score_row.get("market_score")
        opportunity_score = v2.get("publicOpportunityScore")
        gap_status = opportunity.get("gapStatus")
        # Overall is the mean of measured E5, M, and O components. Missing
        # components are excluded, never replaced with zero.
        measured_components = [value for value in (e5, market, opportunity_score) if value is not None]
        ready = len(measured_components) == 3 and gap_status is not None
        overall = _round2(sum(measured_components) / len(measured_components)) if measured_components else None
        components = score_row.get("components") or {}

        lines.append("-- candidate " + candidate_id)
        keyword_json = json.dumps(enriched["keywords"], ensure_ascii=False, sort_keys=True)
        lines.append(
            "INSERT INTO block (external_key, title, summary, business_division, relation_type, "
            "keywords, created_at, updated_at) VALUES ("
            + _q(candidate_id)
            + ", "
            + _q(title)
            + ", NULL, "
            + _q(_business_division(category))
            + ", NULL, "
            + _q(keyword_json)
            + "::jsonb, now(), now()) "
            "ON CONFLICT (external_key) WHERE external_key IS NOT NULL DO UPDATE SET "
            "title = EXCLUDED.title, business_division = EXCLUDED.business_division, keywords = EXCLUDED.keywords, "
            "updated_at = now();"
        )
        for trend in enriched["trends"]:
            lines.append(
                "INSERT INTO block_mega_trend (block_id, mega_trend_id, display_order) "
                "SELECT b.id, m.id, " + str(trend["display_order"]) + " FROM block b "
                "JOIN mega_trend m ON m.code = "
                + _q(trend["code"])
                + " WHERE b.external_key = "
                + _q(candidate_id)
                + " ON CONFLICT (block_id, mega_trend_id) DO NOTHING;"
            )
        lines.append("DO $$ DECLARE")
        lines.append("  v_block_id bigint; snapshot_id bigint; v_existing bigint;")
        lines.append("BEGIN")
        lines.append("  SELECT id INTO v_block_id FROM block WHERE external_key = " + _q(candidate_id) + ";")
        for field in TEXT_FIELDS:
            if not enriched[field]["text"].strip():
                raise ValueError(f"{candidate_id}: empty {field}")
        lines.append(
            "  IF EXISTS (SELECT 1 FROM block_detail_snapshot previous WHERE previous.block_id = v_block_id AND ("
            + " OR ".join(
                "(nullif(btrim(previous."
                + field
                + "), '') IS NOT NULL AND nullif(btrim("
                + _q(enriched[field]["text"])
                + "), '') IS NULL)"
                for field in TEXT_FIELDS
            )
            + ")) THEN RAISE EXCEPTION 'detail text regression for block %', v_block_id; END IF;"
        )
        parent = {
            "formula_version": "v11",
            "dataset_version": DATASET_VERSION,
            "status": "READY" if ready else ("PARTIAL" if overall is not None else "NOT_COMPARABLE"),
            "status_reason": None
            if ready
            else (
                "\uce21\uc815\ub41c E5, \uc2dc\uc7a5\uc131 M, LG \uae30\ud68c\ub3c4 O\ub9cc \ud3c9\uade0\ud55c \uc7a0\uc815 Overall\uc774\ub2e4."
                if overall is not None
                else "E5, \uc2dc\uc7a5\uc131 M, LG \uae30\ud68c\ub3c4 O\uac00 \ubaa8\ub450 \uc5c6\uc5b4 Overall\uc744 \uc0b0\ucd9c\ud558\uc9c0 \uc54a\uc558\ub2e4."
            ),
            "overall_score": overall,
            "overall_summary": enriched["overall_summary"]["text"],
            "customer_task": enriched["customer_task"]["text"],
            "product_gap": enriched["product_gap"]["text"],
            "competitor_activity": enriched["competitor_activity"]["text"],
            "customer_evidence_score": e5,
            "market_score": market,
            "market_size_relative_score": components.get("market_size_score"),
            "recent_growth_relative_score": components.get("recent_growth_score"),
            "forecast_growth_relative_score": components.get("forecast_growth_score"),
            "fit_score": None,
            "competition_gap_score": v2.get("competitorGap"),
            "lg_opportunity_score": opportunity_score,
            "technology_fit_score": opportunity.get("technologyFit"),
            "customer_channel_fit_score": opportunity.get("customerChannelFit"),
            "portfolio_fit_score": opportunity.get("portfolioFit"),
            "market_name": (market_row or score_row or {}).get("market_taxonomy"),
            "market_scope": (market_row or {}).get("geography"),
            "current_size_year": (market_row or {}).get("base_year"),
            "current_size_value": (market_row or {}).get("market_size"),
            "current_size_unit": (market_row or {}).get("unit"),
            "historical_cagr": (market_row or {}).get("historical_cagr"),
            "historical_cagr_note": "3\uac1c\ub144 \uc774\uc0c1 \uae30\uac04\uc774 \ud655\uc778\ub418\uc9c0 \uc54a\uc558\ub2e4."
            if (market_row or {}).get("historical_cagr") is None
            else None,
            "recent_growth": None,
            "recent_growth_period": None,
            "forecast_cagr": (market_row or {}).get("forecast_cagr"),
            "market_source_name": (market_row or {}).get("publisher"),
            "market_source_url": (market_row or {}).get("source_url"),
            "judgment": opportunity.get("judgment"),
            "channels": [],
            "related_products": opportunity.get("relatedProducts") or [],
            "related_technologies": opportunity.get("relatedTechnologies") or [],
            "internal_checks": {},
            "analyzed_at": review.get("analyzed_at") or "2026-09-21T00:00:00+00:00",
        }
        # V11 columns are always written so gap provenance is never silently skipped.
        merged: dict[str, Any] = {
            "gap_status": gap_status,
            "input_bundle_sha256": None,
            "canonical_content_sha256": None,
        }
        if market_row:
            merged.update(
                {
                    "market_taxonomy": market_row.get("market_taxonomy"),
                    "market_mapping_level": (score_row.get("mapping_level") or "").upper() or None,
                    "market_mapping_rationale": market_row.get("limitations"),
                    "market_scope_type": "ADJACENT" if market_row.get("mapping_level") == "adjacent" else "DIRECT",
                    "market_research_status": "COMPLETE"
                    if score_row.get("score_status") == "provisional_automated"
                    else "PARTIAL",
                    "market_research_status_reason": score_row.get("reason"),
                    "market_geography": market_row.get("geography"),
                    "market_currency": market_row.get("currency"),
                    "market_base_year": market_row.get("base_year"),
                    "market_context_missing_reason": None,
                    "previous_size_year": market_row.get("previous_year"),
                    "previous_size_value": market_row.get("previous_market_size"),
                    # ck_block_detail_snapshot_previous_size requires year/value/unit to be
                    # all present or all absent.
                    "previous_size_unit": market_row.get("unit")
                    if market_row.get("previous_market_size") is not None
                    else None,
                    "previous_size_missing_reason": None
                    if market_row.get("previous_market_size") is not None
                    else "\uc218\uc9d1 \uc6d0\ubb38\uc5d0 \uc774\uc804 \uc2dc\uc7a5 \uaddc\ubaa8\uac00 \uc5c6\uc5c8\ub2e4.",
                    "current_size_missing_reason": None
                    if market_row.get("market_size") is not None
                    else "\uc218\uc9d1 \uc6d0\ubb38\uc5d0 \ud604\uc7ac \uc2dc\uc7a5 \uad00\ubaa8\uac00 \uc5c6\uc5c8\ub2e4.",
                    "recent_growth_missing_reason": "\uc774\uc804\u00b7\ud604\uc7ac \uad00\ucd95 \uac04\uaca9\uc774 3\ub144\uc744 \ub118\uc5b4 \ucd5c\uadfc \uc131\uc7a5\ub960\ub85c \uc4f0\uc9c0 \uc54a\uc558\ub2e4.",
                    "forecast_cagr_missing_reason": None
                    if market_row.get("forecast_cagr") is not None
                    else "\uc218\uc9d1 \uc6d0\ubb38\uc5d0 \uc804\ub9dd CAGR\uc774 \uc5c6\uc5c8\ub2e4.",
                    "historical_cagr_period_years": None,
                }
            )
        else:
            merged.update(
                {
                    "market_taxonomy": score_row.get("market_taxonomy"),
                    "market_mapping_level": (score_row.get("mapping_level") or "").upper() or None,
                    "market_mapping_rationale": score_row.get("reason"),
                    "market_scope_type": "UNRESOLVED",
                    "market_research_status": "FAILED",
                    "market_research_status_reason": score_row.get("reason")
                    or "\uc2dc\uc7a5 \uad00\uce21\uc744 \uc815\uaddc\ud654\ud558\uc9c0 \ubabb\ud588\ub2e4.",
                    "market_geography": None,
                    "market_currency": None,
                    "market_base_year": None,
                    "market_context_missing_reason": "\uc2e0\ub8b0 \uac00\ub2a5\ud55c \uc2dc\uc7a5 \ubb38\ub9e5\uc744 \uc218\uc9d1\ud558\uc9c0 \ubabb\ud588\ub2e4.",
                    "previous_size_year": None,
                    "previous_size_value": None,
                    "previous_size_unit": None,
                    "previous_size_missing_reason": "\uc218\uc9d1\ub41c \uc2dc\uc7a5 \uad00\uce21\uc774 \uc5c6\uc5c8\ub2e4.",
                    "current_size_missing_reason": "\uc218\uc9d1\ub41c \uc2dc\uc7a5 \uad00\uce21\uc774 \uc5c6\uc5c8\ub2e4.",
                    "recent_growth_missing_reason": "\uc218\uc9d1\ub41c \uc2dc\uc7a5 \uad00\uce21\uc774 \uc5c6\uc5c8\ub2e4.",
                    "forecast_cagr_missing_reason": "\uc218\uc9d1\ub41c \uc2dc\uc7a5 \uad00\uce21\uc774 \uc5c6\uc5c8\ub2e4.",
                    "historical_cagr_period_years": None,
                }
            )

        fields = list(parent) + list(merged)
        values = {**parent, **merged}
        bundle_hash = digest({"enrichment": enriched, "values": values, "evidence": evidence_row,
                              "review": review, "market": market_row, "score": score_row})
        values["input_bundle_sha256"] = bundle_hash
        values["canonical_content_sha256"] = bundle_hash
        lines.append(
            "  SELECT id INTO v_existing FROM block_detail_snapshot WHERE block_id = v_block_id "
            "AND dataset_version = " + _q(DATASET_VERSION) + " LIMIT 1;"
        )
        lines.append(
            "  IF v_existing IS NOT NULL THEN "
            "IF (SELECT input_bundle_sha256 FROM block_detail_snapshot WHERE id = v_existing) "
            "IS DISTINCT FROM " + _q(bundle_hash) + " THEN "
            "RAISE EXCEPTION 'dataset replay content mismatch for block %', v_block_id; "
            "END IF; RETURN; END IF;"
        )
        rendered: list[str] = []
        for field in fields:
            value = values[field]
            if field in {
                "channels",
                "related_products",
                "related_technologies",
                "internal_checks",
            }:
                rendered.append(_q(json.dumps(value, ensure_ascii=False)) + "::jsonb")
            else:
                rendered.append(_q(value))
        lines.append(
            "  INSERT INTO block_detail_snapshot (block_id, version, "
            + ", ".join(fields)
            + ", created_at, updated_at) VALUES (v_block_id, "
            "(SELECT coalesce(max(version), 0) + 1 FROM block_detail_snapshot WHERE block_id = v_block_id), "
            + ", ".join(rendered)
            + ", now(), now()) RETURNING id INTO snapshot_id;"
        )

        for order, axis in enumerate(AXES, 1):
            detail = (evidence_row.get("axes") or {}).get(axis) or {}
            groups = len(detail.get("independent_source_groups") or [])
            count = detail.get("evidence_count") or 0
            if count == 0:
                reason = "\ud6c4\ubcf4 \uacb0\uc18d \uadfc\uac70\ub97c \ud655\uc778\ud558\uc9c0 \ubabb\ud588\ub2e4."
            elif groups <= 1:
                reason = f"\uc81c3\uc790 \ub3c5\ub9bd \ucd9c\ucc98 {groups}\uacf3\uc5d0\uc11c \ud655\uc778 / \ud310\ub3c5 {count}\uac74"
            else:
                reason = f"\uc81c3\uc790 \ub3c5\ub9bd \ucd9c\ucc98 {groups}\uacf3\uc5d0\uc11c \ubc18\ubcf5 \ud655\uc778 / \ud310\ub3c5 {count}\uac74"
            tone = "caution" if detail.get("status") == "MIXED" else "positive"
            lines.append(
                "  INSERT INTO block_customer_evidence_axis (snapshot_id, display_order, name, "
                "score, reason, tone) VALUES (snapshot_id, "
                + str(order)
                + ", "
                + _q(AXIS_LABELS[axis])
                + ", "
                + _q(detail.get("score"))
                + ", "
                + _q(reason)
                + ", "
                + _q(tone)
                + ");"
            )

        seen_urls: set[str] = set()
        order = 0
        for judgement in evidence_row.get("verified_judgments") or []:
            url = judgement.get("source_url")
            if judgement.get("axis") != "Product" or not url or url in seen_urls:
                continue
            seen_urls.add(url)
            order += 1
            quote = (judgement.get("quote") or "").replace("\n", " ").strip()[:400]
            lines.append(
                "  INSERT INTO block_customer_evidence (snapshot_id, display_order, title, "
                "evidence_date, summary, url) VALUES (snapshot_id, "
                + str(order)
                + ", "
                + _q((judgement.get("source_group") or url)[:500])
                + ", NULL, "
                + _q(quote)
                + ", "
                + _q(url)
                + ");"
            )

        if market_row:
            series: list[tuple[int, float, str]] = []
            if market_row.get("previous_market_size") is not None:
                series.append(
                    (
                        market_row["previous_year"],
                        market_row["previous_market_size"],
                        "USD_BILLION",
                    )
                )
            if market_row.get("market_size") is not None:
                series.append((market_row["base_year"], market_row["market_size"], "USD_BILLION"))
            for index, (year, value, unit) in enumerate(sorted(series, key=lambda item: item[0]), 1):
                lines.append(
                    "  INSERT INTO block_market_series (snapshot_id, display_order, series_year, "
                    "value, unit) VALUES (snapshot_id, "
                    + str(index)
                    + ", "
                    + str(year)
                    + ", "
                    + _q(value)
                    + ", "
                    + _q(unit)
                    + ");"
                )

            definition_quote = market_row.get("definition_quote")
            value_quote = market_row.get("value_quote") or definition_quote
            citations: list[tuple[str, str]] = [("SCOPE_MAPPING", definition_quote)]
            for field, metric in (
                ("previous_market_size", "PREVIOUS_SIZE"),
                ("market_size", "CURRENT_SIZE"),
                ("forecast_cagr", "FORECAST_CAGR"),
                ("historical_cagr", "HISTORICAL_CAGR"),
            ):
                if market_row.get(field) is not None:
                    citations.append((metric, value_quote))
            if market_row.get("previous_market_size") is not None and market_row.get("market_size") is not None:
                citations.append(
                    (
                        "RECENT_GROWTH",
                        "PREVIOUS_SIZE\uc640 CURRENT_SIZE\uc5d0\uc11c \uc0b0\ucd9c\ud55c \uac12\uc774\ub2e4. historical CAGR\uc774 \uc544\ub2c8\ub2e4.",
                    )
                )
            for index, (metric, citation) in enumerate(citations, 1):
                lines.append(
                    "  INSERT INTO block_market_citation (snapshot_id, display_order, cited_for, "
                    "source_name, source_url, citation, captured_at) VALUES (snapshot_id, "
                    + str(index)
                    + ", "
                    + _q(metric)
                    + ", "
                    + _q(market_row.get("publisher"))
                    + ", "
                    + _q(market_row.get("source_url"))
                    + ", "
                    + _q(citation)
                    + ", "
                    + _q(market_row.get("retrieved_at"))
                    + "::timestamptz);"
                )

        competitor_slot = 0
        for item in review["observations"]:
            company_key = item["company_key"]
            role = "LG" if company_key == "lg" else "COMPETITOR"
            slot = None
            if role == "COMPETITOR":
                competitor_slot += 1
                slot = competitor_slot
            page = page_by_key.get((candidate_id, item["url"])) or {}
            quote = _excerpt(page.get("content") or "")
            identity = (
                candidate_id
                + "|"
                + company_key
                + "|"
                + item["name"]
                + "|"
                + item["url"]
                + "|"
                + item["retrieved_at"]
                + "|"
                + str(item.get("document_sha256"))
                + "|"
                + role
                + "|"
                + str(slot)
            )
            observation_id = "lgobs-" + _sha(identity)[:48]
            lines.append(
                "  INSERT INTO block_lg_opportunity_observation (snapshot_id, observation_id, "
                "capability_taxonomy, company, subject_kind, name, observation_status, "
                "capability_match, url, retrieved_at, document_sha256, review_version, quote, "
                "source_role, competitor_slot) VALUES (snapshot_id, "
                + _q(observation_id)
                + ", "
                + _q(item["capability_taxonomy"])
                + ", "
                + _q(COMPANY_NAMES.get(company_key, company_key))
                + ", "
                + _q(item["kind"].upper())
                + ", "
                + _q(item["name"])
                + ", "
                + _q(item["status"])
                + ", "
                + _q(item.get("capability_match"))
                + ", "
                + _q(item["url"])
                + ", "
                + _q(item["retrieved_at"])
                + "::timestamptz, "
                + _q(item.get("document_sha256"))
                + ", "
                + _q(item["review_version"])
                + ", "
                + _q(quote)
                + ", "
                + _q(role)
                + ", "
                + _q(slot)
                + ");"
            )

        for check in opportunity.get("internalChecks") or []:
            lines.append(
                "  INSERT INTO block_lg_opportunity_internal_check (snapshot_id, check_type, "
                "check_status, note) VALUES (snapshot_id, "
                + _q(check["type"])
                + ", "
                + _q(check["status"])
                + ", "
                + _q(check.get("note"))
                + ");"
            )

        lines.append("END $$;")

    lines += [
        "SELECT assert_block_customer_evidence_classification_complete();",
        "SELECT assert_block_detail_snapshot_complete();",
        "SELECT assert_block_market_research_complete();",
        "SELECT assert_block_lg_opportunity_provenance_complete();",
        "COMMIT;",
    ]
    args.output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("wrote " + str(args.output))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

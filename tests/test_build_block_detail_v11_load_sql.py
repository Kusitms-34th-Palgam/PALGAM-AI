from __future__ import annotations

import copy

import pytest

from palgam_ai.application.analysis.build_block_detail_v11_load_sql import (
    LoadBundleValidationError,
    assemble_bundle,
    combine_lg_reviews,
    render_sql,
)
from palgam_ai.application.analysis.build_block_market_v10_load import MarketLoadValidationError


def v10() -> dict:
    return {
        "schema": "palgam_ai.block_market_v10_load_input.v1",
        "rows": [
            {
                "block_id": "101",
                "candidate_id": "candidate",
                "market_taxonomy": "Robots",
                "mapping_level": "DIRECT",
                "mapping_rationale": "Direct product market.",
                "scope_type": "DIRECT",
                "research_status": "COMPLETE",
                "research_reason": "Complete.",
                "geography": "Global",
                "currency": "USD",
                "unit": "USD_BILLION",
                "market_score": None,
                "score_status": "provisional_automated",
                "values": {
                    "previous_size": 1,
                    "previous_year": 2024,
                    "current_size": 2,
                    "current_year": 2025,
                    "recent_growth": 100,
                    "historical_cagr": None,
                    "forecast_cagr": 10,
                    "missing_reasons": {"HISTORICAL_CAGR": "No three year period."},
                },
                "citations": [
                    {
                        "metric": metric,
                        "publisher": "Publisher",
                        "source_url": f"https://example.test/{metric}",
                        "retrieved_at": "2026-09-21T00:00:00+00:00",
                        "quote": "Reviewed source quote.",
                    }
                    for metric in ("SCOPE_MAPPING", "PREVIOUS_SIZE", "CURRENT_SIZE", "RECENT_GROWTH", "FORECAST_CAGR")
                ],
            }
        ],
    }


def detail() -> dict:
    parent = {
        key: None
        for key in (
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
        )
    }
    parent.update(
        {
            "formula_version": "v11",
            "dataset_version": "fixture",
            "status": "PARTIAL",
            "channels": [],
            "related_products": [],
            "related_technologies": [],
            "internal_checks": {},
            "analyzed_at": "2026-09-21T00:00:00+00:00",
            "overall_summary": "Reviewed evidence summary.",
            "customer_task": "Reviewed customer task.",
            "product_gap": "Provisional gap under review.",
            "competitor_activity": "Reviewed competitor activity.",
        }
    )
    return {
        "schema": "palgam_ai.block_detail_load_bundle.v1",
        "rows": [
            {
                "candidate_id": "candidate",
                "parent": parent,
                "customer_axes": [],
                "customer_evidence": [],
                "market_series": [],
            }
        ],
    }


def lg(status: str = "UNKNOWN") -> dict:
    item = {
        "company_key": "lg",
        "capability_taxonomy": "robotics",
        "kind": "PRODUCT",
        "name": "LG item",
        "status": status,
        "capability_match": None,
        "url": "https://example.test/lg",
        "retrieved_at": "2026-09-21T00:00:00+00:00",
        "document_sha256": None,
        "review_version": "r1",
        "quote": None,
    }
    return {
        "reviews": [
            {
                "candidate_id": "candidate",
                "expected_competitor_keys": [],
                "scopeStatus": "IN_SCOPE",
                "observations": [item],
                "opportunity": {"gapStatus": "UNKNOWN", "competitorGap": None, "publicOpportunityScore": None},
                "internal_checks": [],
            }
        ]
    }


def mapping() -> dict:
    return {"candidate": {"block_id": "101", "companies": {"lg": {"role": "LG"}}}}


def assembled() -> list[dict]:
    return assemble_bundle(detail(), v10(), lg(), mapping())


def test_sql_is_stable_and_contains_required_control_flow() -> None:
    rows = assembled()
    sql = render_sql(rows)
    assert sql == render_sql(copy.deepcopy(rows))
    assert "verify_block_detail_snapshot_input_bundle" in sql
    assert "coalesce(max(version), 0) + 1" in sql
    assert "exact replay content mismatch" in sql
    assert (
        sql.index("assert_block_detail_snapshot_complete")
        < sql.index("assert_block_market_research_complete")
        < sql.index("assert_block_lg_opportunity_provenance_complete")
        < sql.index("COMMIT;")
    )
    assert "ON CONFLICT" not in sql and "UPDATE " not in sql and "CREATE " not in sql and "ALTER " not in sql


def test_customer_evidence_requires_v11_classification_before_rendering() -> None:
    draft = detail()
    draft["rows"][0]["customer_evidence"] = [
        {
            "title": "Source",
            "summary": "Reviewed excerpt",
            "url": "https://example.test/source",
        }
    ]
    with pytest.raises(LoadBundleValidationError, match="V11 classification"):
        assemble_bundle(draft, v10(), lg(), mapping())

    draft["rows"][0]["customer_evidence"][0].update(
        {
            "source_type": "BLOG_REVIEW",
            "source_role": "THIRD_PARTY",
            "channel": "web_article",
            "canonical_key": "source-1",
        }
    )
    sql = render_sql(assemble_bundle(draft, v10(), lg(), mapping()))
    assert "source_type, source_role, channel, canonical_key" in sql
    assert "assert_block_customer_evidence_classification_complete()" in sql


def test_unknown_preserves_null_and_missing_mapping_fails() -> None:
    row = assembled()[0]
    assert row["parent"]["competition_gap_score"] is None
    assert row["parent"]["lg_opportunity_score"] is None
    broken = mapping()
    del broken["candidate"]
    with pytest.raises(LoadBundleValidationError, match="sets must agree"):
        assemble_bundle(detail(), v10(), lg(), broken)


def test_canonical_review_shape_uses_company_key_and_reviewed_opportunity() -> None:
    reviewed = lg()
    reviewed["reviews"][0]["observations"][0]["source_role"] = "official_product"
    configured = mapping()
    configured["candidate"]["companies"]["lg"]["display_name"] = "LG Electronics"
    row = assemble_bundle(detail(), v10(), reviewed, configured)[0]
    assert row["observations"][0]["company"] == "LG Electronics"
    assert row["observations"][0]["company_key"] == "lg"
    assert row["observations"][0]["review_source_role"] == "official_product"
    assert combine_lg_reviews([reviewed])["reviews"] == reviewed["reviews"]


def test_individual_review_artifact_can_be_combined() -> None:
    reviewed = lg()["reviews"][0]
    reviewed["schema"] = "palgam_ai.lg_opportunity_review.v1"

    assert combine_lg_reviews([reviewed])["reviews"] == [reviewed]


def test_reviewed_opportunity_rejects_detail_mismatch() -> None:
    reviewed = lg()
    candidate = detail()
    candidate["rows"][0]["parent"]["competition_gap_score"] = 1
    with pytest.raises(LoadBundleValidationError, match="disagrees"):
        assemble_bundle(candidate, v10(), reviewed, mapping())


def test_observation_identity_includes_retrieval_time() -> None:
    first = assembled()[0]["observations"][0]["observation_id"]
    later = lg()
    later["reviews"][0]["observations"][0]["retrieved_at"] = "2026-09-22T00:00:00+00:00"
    assert first != assemble_bundle(detail(), v10(), later, mapping())[0]["observations"][0]["observation_id"]


def test_rollback_and_invalid_v10_are_rejected() -> None:
    assert render_sql(assembled(), rollback=True).endswith("ROLLBACK;\n")
    broken = v10()
    broken["schema"] = "wrong"
    with pytest.raises(MarketLoadValidationError):
        assemble_bundle(detail(), broken, lg(), mapping())


@pytest.mark.parametrize("block_id", [101, "101"])
def test_mapping_accepts_positive_int_or_canonical_digit_string(block_id: int | str) -> None:
    configured = mapping()
    configured["candidate"]["block_id"] = block_id
    assert assemble_bundle(detail(), v10(), lg(), configured)[0]["block_id"] == "101"


@pytest.mark.parametrize("block_id", [True, 0, -1, "01", "0", "-1"])
def test_mapping_rejects_noncanonical_block_ids(block_id: object) -> None:
    configured = mapping()
    configured["candidate"]["block_id"] = block_id
    with pytest.raises(LoadBundleValidationError, match="canonical"):
        assemble_bundle(detail(), v10(), lg(), configured)


def test_rejects_candidate_set_duplicates_and_v10_block_mismatch() -> None:
    duplicate = detail()
    duplicate["rows"].append(copy.deepcopy(duplicate["rows"][0]))
    with pytest.raises(LoadBundleValidationError, match="unique"):
        assemble_bundle(duplicate, v10(), lg(), mapping())
    extra = lg()
    extra["reviews"].append({**copy.deepcopy(extra["reviews"][0]), "candidate_id": "extra"})
    with pytest.raises(LoadBundleValidationError, match="sets must agree"):
        assemble_bundle(detail(), v10(), extra, mapping())
    mismatched = v10()
    mismatched["rows"][0]["block_id"] = 102
    with pytest.raises(LoadBundleValidationError, match="must match"):
        assemble_bundle(detail(), mismatched, lg(), mapping())


def test_normalizes_ai_kind_and_rejects_duplicate_companies_and_checks() -> None:
    reviewed = lg()
    reviewed["reviews"][0]["observations"][0]["kind"] = "product"
    assert assemble_bundle(detail(), v10(), reviewed, mapping())[0]["observations"][0]["kind"] == "PRODUCT"
    reviewed["reviews"][0]["observations"].append(copy.deepcopy(reviewed["reviews"][0]["observations"][0]))
    with pytest.raises(LoadBundleValidationError, match="companies must be unique"):
        assemble_bundle(detail(), v10(), reviewed, mapping())
    reviewed = lg()
    reviewed["reviews"][0]["internal_checks"] = [{"type": "TARGET_CUSTOMER", "status": "HOLD", "note": None}]
    assert assemble_bundle(detail(), v10(), reviewed, mapping())
    reviewed["reviews"][0]["internal_checks"][0]["status"] = "BAD"
    with pytest.raises(LoadBundleValidationError, match="invalid internal"):
        assemble_bundle(detail(), v10(), reviewed, mapping())


def test_scored_gap_semantics_and_parent_arithmetic_are_enforced() -> None:
    reviewed = lg()
    reviewed["reviews"][0]["opportunity"].update(
        {"gapStatus": "PROVISIONAL_GAP", "competitorGap": 100, "publicOpportunityScore": 100}
    )
    reviewed["reviews"][0]["observations"][0].update(
        {"status": "CONFIRMED", "capability_match": False, "quote": "Evidence.", "document_sha256": "a" * 64}
    )
    configured = mapping()
    for slot in range(1, 5):
        company = f"competitor-{slot}"
        configured["candidate"]["companies"][company] = {"role": "COMPETITOR", "slot": slot}
        reviewed["reviews"][0]["observations"].append(
            {
                **copy.deepcopy(reviewed["reviews"][0]["observations"][0]),
                "company_key": company,
                "capability_match": True,
            }
        )
    candidate = detail()
    candidate["rows"][0]["parent"].update({"competition_gap_score": 100, "lg_opportunity_score": 100})
    assert assemble_bundle(candidate, v10(), reviewed, configured)
    reviewed["reviews"][0]["observations"][-1]["company_key"] = "competitor-3"
    with pytest.raises(LoadBundleValidationError, match="unique|slots"):
        assemble_bundle(candidate, v10(), reviewed, configured)

    reviewed["reviews"][0]["observations"][-1]["company_key"] = "competitor-4"
    reviewed["reviews"][0]["opportunity"].update(
        {"gapStatus": "CONFIRMED", "competitorGap": 0, "publicOpportunityScore": 100}
    )
    candidate["rows"][0]["parent"].update({"competition_gap_score": 0, "lg_opportunity_score": 100})
    assert assemble_bundle(candidate, v10(), reviewed, configured)
    candidate["rows"][0]["parent"]["lg_opportunity_score"] = 75
    with pytest.raises(LoadBundleValidationError, match="disagrees"):
        assemble_bundle(candidate, v10(), reviewed, configured)

    ready = detail()
    ready["rows"][0]["parent"].update(
        {
            "status": "READY",
            "customer_evidence_score": 10,
            "market_score": 20,
            "lg_opportunity_score": 30,
            "overall_score": 20,
        }
    )
    with pytest.raises(LoadBundleValidationError, match="disagrees"):
        assemble_bundle(ready, v10(), lg(), mapping())


def test_sql_rejects_nonfinite_values_and_checks_exact_v11_signature() -> None:
    with pytest.raises(LoadBundleValidationError, match="finite"):
        render_sql([{**assembled()[0], "parent": {**assembled()[0]["parent"], "market_score": float("nan")}}])
    assert "verify_block_detail_snapshot_input_bundle(bigint,character,character)" in render_sql(assembled())


def test_sql_rejects_empty_detail_text_before_rendering() -> None:
    row = assembled()[0]
    row["parent"]["customer_task"] = ""
    with pytest.raises(LoadBundleValidationError, match="customer_task must be nonempty"):
        render_sql([row])

    for field in ("overall_summary", "product_gap", "competitor_activity"):
        row = assembled()[0]
        row["parent"][field] = None
        with pytest.raises(LoadBundleValidationError, match=f"{field} must be nonempty"):
            render_sql([row])

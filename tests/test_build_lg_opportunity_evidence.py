from __future__ import annotations

from palgam_ai.application.analysis.build_lg_opportunity_evidence import build_lg_opportunity_evidence
from palgam_ai.domain.analysis.lg_opportunity import LgOpportunityScopeStatus

COMPARATORS = ("roborock", "dreame", "ecovacs", "dyson")


def observation(
    company_key: str,
    *,
    status: str = "CONFIRMED",
    capability_match: bool = True,
    kind: str = "product",
) -> dict:
    return {
        "candidate_id": "robot-vacuum-arm",
        "capability_taxonomy": "robot-vacuum/manipulator",
        "company_key": company_key,
        "kind": kind,
        "name": f"{company_key} {kind}",
        "status": status,
        "capability_match": capability_match if status == "CONFIRMED" else None,
        "url": f"https://example.test/{company_key}/{kind}",
        "retrieved_at": "2026-09-21T00:00:00+00:00",
        "document_sha256": "a" * 64,
        "review_version": "lg-opportunity-v1",
        "quote": "The source directly documents the capability.",
    }


def test_complete_competitor_set_and_no_lg_match_is_provisional_gap() -> None:
    result = build_lg_opportunity_evidence(
        "robot-vacuum-arm",
        [observation("lg", capability_match=False), *(observation(company) for company in COMPARATORS)],
        expected_competitor_keys=COMPARATORS,
    )

    assert result["competitorGap"] == 100.0
    assert result["gapStatus"] == "PROVISIONAL_GAP"
    assert result["technologyFit"] is None
    assert result["lgAdjacency"] == 50.0
    assert result["evidenceCoverage"] == 100.0
    assert result["publicOpportunityScore"] == 100.0
    assert result["competitorCapabilityCoverage"] == 100.0
    assert result["executionReadiness"] == "HOLD"
    assert result["customerChannelFit"] is None
    assert result["relatedProducts"][0] == {
        "name": "lg product",
        "status": "CONFIRMED",
        "url": "https://example.test/lg/product",
    }


def test_incomplete_comparator_missing_lg_observation_or_lg_failure_keeps_gap_unknown() -> None:
    incomplete = build_lg_opportunity_evidence(
        "robot-vacuum-arm", [observation("roborock")], expected_competitor_keys=COMPARATORS
    )
    missing_lg = build_lg_opportunity_evidence(
        "robot-vacuum-arm", [observation(company) for company in COMPARATORS], expected_competitor_keys=COMPARATORS
    )
    lg_failed = build_lg_opportunity_evidence(
        "robot-vacuum-arm",
        [
            observation("lg", status="UNKNOWN"),
            *(observation(company) for company in COMPARATORS),
        ],
        expected_competitor_keys=COMPARATORS,
    )

    assert incomplete["competitorGap"] is None
    assert incomplete["gapStatus"] == "UNKNOWN"
    assert missing_lg["competitorGap"] is None
    assert missing_lg["gapStatus"] == "UNKNOWN"
    assert lg_failed["competitorGap"] is None
    assert lg_failed["gapStatus"] == "UNKNOWN"


def test_lg_confirmed_capability_has_no_gap_but_keeps_internal_hold() -> None:
    result = build_lg_opportunity_evidence(
        "robot-vacuum-arm",
        [
            observation("lg", kind="technology"),
            *(observation(company) for company in COMPARATORS),
        ],
        expected_competitor_keys=COMPARATORS,
    )

    assert result["technologyFit"] == 100.0
    assert result["competitorGap"] == 0.0
    assert result["publicOpportunityScore"] == 0.0
    assert result["competitorCapabilityCoverage"] == 100.0
    assert result["customerChannelFit"] is None
    assert {item["type"] for item in result["internalChecks"]} == {
        "TARGET_CUSTOMER",
        "SALES_CHANNEL",
        "COST_STRUCTURE",
        "DEVELOPMENT_EFFORT",
        "STRATEGIC_PRIORITY",
    }
    assert all(item["status"] == "HOLD" and item["note"] is None for item in result["internalChecks"])


def test_partial_competitor_feature_match_does_not_create_a_provisional_gap() -> None:
    result = build_lg_opportunity_evidence(
        "robot-vacuum-arm",
        [
            observation("lg", capability_match=False),
            observation("roborock", capability_match=True),
            *(observation(company, capability_match=False) for company in ("dreame", "ecovacs", "dyson")),
        ],
        expected_competitor_keys=COMPARATORS,
    )

    assert result["gapStatus"] == "CONFIRMED"
    assert result["competitorGap"] == 0.0
    assert result["publicOpportunityScore"] == 25.0
    assert result["competitorCapabilityCoverage"] == 25.0


def test_provenance_and_match_verdict_are_required() -> None:
    invalid = observation("lg")
    del invalid["document_sha256"]

    try:
        build_lg_opportunity_evidence(
            "robot-vacuum-arm", [invalid], expected_competitor_keys=COMPARATORS
        )
    except ValueError as error:
        assert "document_sha256" in str(error)
    else:
        raise AssertionError("missing provenance must fail")


def test_unknown_collection_failure_allows_missing_document_hash() -> None:
    failed = observation("lg", status="UNKNOWN")
    failed["document_sha256"] = None

    result = build_lg_opportunity_evidence(
        "robot-vacuum-arm", [failed], expected_competitor_keys=COMPARATORS
    )

    assert result["gapStatus"] == "UNKNOWN"


def test_out_of_scope_seed_is_visible_without_manufacturing_a_gap() -> None:
    result = build_lg_opportunity_evidence(
        "robot-vacuum-arm",
        [],
        expected_competitor_keys=COMPARATORS,
        scope_status=LgOpportunityScopeStatus.OUT_OF_SCOPE,
    )

    assert result["scopeStatus"] == "OUT_OF_SCOPE"
    assert result["gapStatus"] == "OUT_OF_SCOPE"
    assert result["competitorGap"] is None
    assert result["publicOpportunityScore"] is None
    assert result["evidenceCoverage"] is None
    assert result["internalChecks"] == [
        {
            "type": "STRATEGIC_PRIORITY",
            "status": "NOT_APPLICABLE",
            "note": "LG 공개 사업 영역 밖의 시드",
        }
    ]

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from palgam_ai.application.analysis.build_block_detail import (
    AxisInput,
    BlockDetailInput,
    EvidenceLinkInput,
    LgOpportunityInput,
    MarketInput,
    block_detail_input_from_mapping,
    build_block_detail,
)
from palgam_ai.domain.analysis.lg_opportunity import InternalCheck, InternalCheckStatus, InternalCheckType


def neakasa_input(
    *,
    competitor_gap: float | None = 100.0,
    gap_status: str = "PROVISIONAL_GAP",
    public_opportunity_score: float | None = 100.0,
) -> BlockDetailInput:
    return BlockDetailInput(
        block_id="neakasa-vacuum-steamer",
        name="흡착 고정식 의류 스티머",
        business_type="제품·기능",
        keywords=("의류 스티머", "진공 흡착", "주름 제거"),
        summary="흡착 효용과 LG 의류관리 접점은 확인됐지만 독립 판매자료와 반복시험은 부족합니다.",
        customer_axes=(
            AxisInput("문제 경험", 58.33, "옷감을 손으로 잡아야 하는 불편을 확인했습니다.", "positive"),
            AxisInput("관심 신호", 0.0, "반복 관심도 시계열이 부족합니다.", "missing"),
            AxisInput("제품 등장", 50.0, "유사 기능 제품 4개를 확인했습니다.", "positive"),
            AxisInput("해결 가능성", 50.0, "직물 3종에서 흡착 작동이 관찰됐습니다.", "positive"),
            AxisInput("구매·사용 행동", 33.33, "독립 거래 검증은 아직 없습니다.", "caution"),
        ),
        channels=("제품 사용 리뷰 1건", "구매자 후기 1건", "제조사 자료 1건"),
        evidence=(
            EvidenceLinkInput(
                "Neakasa Magic 1 직접 사용시험",
                "2026-01-23",
                "면·폴리에스터·실크에서 흡착 기능을 사용했습니다.",
                "https://www.purewow.com/home/neakasa-magic-1-vacuum-steamer-review",
            ),
        ),
        market=MarketInput(
            "글로벌 의류 스티머 시장",
            "인접 시장",
            2026,
            3.69,
            2025,
            3.45,
            None,
            "동일 범위의 과거 실적 부족",
            7.01,
            50.0,
            50.0,
            50.0,
            "Fortune Business Insights",
            "https://www.fortunebusinessinsights.com/garment-steamer-market-114892",
            50.0,
            "provisional_automated",
        ),
        lg=LgOpportunityInput(
            50.0,
            50.0,
            75.0,
            competitor_gap,
            "추가 검토 필요",
            "LG Home Appliance·의류관리",
            "스팀을 통한 의류관리와 주름 완화",
            "흡착 고정 기능 잠정 공백",
            "유사 기능 제품 4개 확인",
            (
                {
                    "name": "LG Styler",
                    "url": "https://www.lg.com/us/washers-dryers/lg-sc5mar4g-styler-steam-closet",
                },
            ),
            (
                {
                    "name": "고압 핸디 스팀",
                    "status": "확인",
                    "url": "https://www.lg.com/us/newsroom/home-appliance/lg-styler-introduces-new-era-in-clothing-care-management-at-ces-2024",
                },
                {"name": "의류 흡착 고정", "status": "미확인", "url": None},
            ),
            (
                InternalCheck(InternalCheckType.TARGET_CUSTOMER, InternalCheckStatus.HOLD),
                InternalCheck(InternalCheckType.SALES_CHANNEL, InternalCheckStatus.HOLD),
                InternalCheck(InternalCheckType.COST_STRUCTURE, InternalCheckStatus.HOLD),
                InternalCheck(InternalCheckType.DEVELOPMENT_EFFORT, InternalCheckStatus.HOLD),
            ),
            gap_status,
            public_opportunity_score,
        ),
    )


def test_builds_the_fixed_prototype_scores_and_market_values() -> None:
    result = build_block_detail(neakasa_input())

    assert result["customerEvidence"]["score"] == 38.33
    assert result["market"]["score"] == 50.0
    assert result["market"]["scoreStatus"] == "provisional_automated"
    assert result["market"]["recentGrowth"] == 6.96
    assert result["market"]["historicalCagr"] is None
    assert result["lgOpportunity"]["score"] == 100.0
    assert result["lgOpportunity"]["competitorGap"] == 100.0
    assert result["lgOpportunity"]["gapStatus"] == "PROVISIONAL_GAP"
    assert result["overall"]["score"] == 62.78
    assert result["overall"]["metric"] == "제품 종합 잠정평가"


def test_missing_competitor_gap_does_not_become_zero_or_a_false_overall() -> None:
    result = build_block_detail(
        neakasa_input(competitor_gap=None, gap_status="UNKNOWN", public_opportunity_score=None)
    )

    assert result["lgOpportunity"]["score"] is None
    assert result["lgOpportunity"]["competitorGap"] is None
    assert result["lgOpportunity"]["gapStatus"] == "UNKNOWN"
    assert result["overall"]["score"] is None
    assert result["overall"]["status"] == "평가 중"


def test_out_of_scope_lg_opportunity_is_not_relabelled_as_unknown() -> None:
    data = neakasa_input(competitor_gap=None, gap_status="OUT_OF_SCOPE", public_opportunity_score=None)
    data = replace(data, lg=replace(data.lg, scope_status="OUT_OF_SCOPE"))

    result = build_block_detail(data)

    assert result["lgOpportunity"]["scopeStatus"] == "OUT_OF_SCOPE"
    assert result["lgOpportunity"]["gapStatus"] == "OUT_OF_SCOPE"
    assert result["lgOpportunity"]["score"] is None


def test_public_opportunity_score_survives_internal_execution_hold() -> None:
    data = neakasa_input()
    data = replace(
        data,
        lg=replace(
            data.lg,
            public_opportunity_score=100.0,
            evidence_coverage=100.0,
            score_status="PROVISIONAL_GAP",
        ),
    )

    result = build_block_detail(data)

    assert result["lgOpportunity"]["score"] == 100.0
    assert result["lgOpportunity"]["publicOpportunityScore"] == 100.0
    assert result["lgOpportunity"]["evidenceCoverage"] == 100.0
    assert result["lgOpportunity"]["executionReadiness"] == "HOLD"


def test_legacy_fit_and_gap_values_do_not_synthesize_a_public_o_score() -> None:
    result = build_block_detail(neakasa_input(public_opportunity_score=None))

    assert result["lgOpportunity"]["score"] is None
    assert result["overall"]["score"] is None


def test_response_contains_only_the_prototype_sections() -> None:
    result = build_block_detail(neakasa_input())

    assert tuple(result) == (
        "id",
        "name",
        "businessType",
        "keywords",
        "overall",
        "customerEvidence",
        "market",
        "lgOpportunity",
    )
    assert "formulaVersion" not in result["overall"]
    assert "researchRunId" not in result


def test_reviewed_json_fixture_builds_the_same_response() -> None:
    fixture = Path("docs/research/block-detail-prototype-2026-09-18/input.json")
    payload = json.loads(fixture.read_text(encoding="utf-8"))

    result = build_block_detail(block_detail_input_from_mapping(payload))

    assert result["overall"]["score"] is None
    assert result["market"]["source"]["name"] == "Fortune Business Insights"


def test_lg_gap_status_and_related_object_fields_survive_mapping() -> None:
    fixture = Path("docs/research/block-detail-prototype-2026-09-18/input.json")
    payload = json.loads(fixture.read_text(encoding="utf-8"))
    payload["lgOpportunity"]["gapStatus"] = "PROVISIONAL_GAP"
    payload["lgOpportunity"]["competitorGap"] = 100.0
    payload["lgOpportunity"]["relatedProducts"][0]["status"] = "CONFIRMED"

    result = build_block_detail(block_detail_input_from_mapping(payload))

    assert result["lgOpportunity"]["gapStatus"] == "PROVISIONAL_GAP"
    assert result["lgOpportunity"]["relatedProducts"][0] == {
        "name": "LG Styler",
        "status": "CONFIRMED",
        "url": "https://www.lg.com/us/washers-dryers/lg-sc5mar4g-styler-steam-closet",
    }
    assert result["lgOpportunity"]["internalChecks"][0] == {
        "type": "TARGET_CUSTOMER",
        "status": "HOLD",
        "note": None,
    }


def test_internal_checks_reject_legacy_strings_and_unknown_enum_values() -> None:
    fixture = Path("docs/research/block-detail-prototype-2026-09-18/input.json")
    payload = json.loads(fixture.read_text(encoding="utf-8"))
    payload["lgOpportunity"]["internalChecks"] = ["예상 원가"]

    try:
        block_detail_input_from_mapping(payload)
    except ValueError as error:
        assert "internal check" in str(error)
    else:
        raise AssertionError("legacy internal-check strings must be rejected")

    payload["lgOpportunity"]["internalChecks"] = [
        {"type": "NOT_A_TYPE", "status": "HOLD", "note": None}
    ]
    try:
        block_detail_input_from_mapping(payload)
    except ValueError as error:
        assert "type or status" in str(error)
    else:
        raise AssertionError("unknown enum values must be rejected")


def test_partial_input_keeps_cards_but_does_not_invent_scores() -> None:
    complete = neakasa_input()
    partial = BlockDetailInput(
        block_id=complete.block_id,
        name=complete.name,
        business_type=complete.business_type,
        keywords=complete.keywords,
        summary=complete.summary,
        customer_axes=complete.customer_axes[:-1]
        + (AxisInput("구매·사용 행동", None, "판정 가능한 근거가 없습니다.", "missing"),),
        channels=complete.channels,
        evidence=complete.evidence,
        market=MarketInput(
            "세부 시장 미확정",
            "미확인",
            None,
            None,
            None,
            None,
            None,
            "동일 범위 시장 자료 부족",
            None,
            None,
            None,
            None,
            None,
            None,
        ),
        lg=LgOpportunityInput(
            None,
            None,
            None,
            None,
            "추가 조사 필요",
            complete.lg.business,
            complete.lg.customer_task,
            "미확인",
            "미확인",
            (),
            (),
            complete.lg.internal_checks,
            "UNKNOWN",
        ),
    )

    result = build_block_detail(partial)

    assert result["customerEvidence"]["score"] is None
    assert result["market"]["score"] is None
    assert result["market"]["scoreStatus"] == "partial"
    assert result["market"]["series"] == []
    assert result["lgOpportunity"]["score"] is None
    assert result["overall"] == {
        "score": None,
        "status": "평가 중",
        "metric": "제품 종합 잠정평가",
        "summary": complete.summary,
    }

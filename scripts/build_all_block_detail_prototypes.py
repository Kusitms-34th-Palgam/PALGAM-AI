"""Build prototype detail responses for every saved seed without inventing missing data."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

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

AXIS_LABELS = {
    "Pain": "문제 경험",
    "Attention": "관심 신호",
    "Product": "제품 등장",
    "Technology": "해결 가능성",
    "Commitment": "구매·사용 행동",
}


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _representative_evidence(judgments: list[dict[str, Any]]) -> tuple[EvidenceLinkInput, ...]:
    seen: set[str] = set()
    result: list[EvidenceLinkInput] = []
    for row in judgments:
        url = str(row["url"])
        if url in seen:
            continue
        seen.add(url)
        result.append(
            EvidenceLinkInput(
                title=f"{AXIS_LABELS[row['axis']]} 대표 근거",
                date=None,
                summary=str(row["quote"])[:180],
                url=url,
            )
        )
        if len(result) == 2:
            break
    return tuple(result)


def _base_input(
    seed: dict[str, Any], assessment: dict[str, Any], judgments: list[dict[str, Any]]
) -> BlockDetailInput:
    axes = tuple(
        AxisInput(
            name=AXIS_LABELS[axis],
            score=assessment["axes"][axis]["score_value"],
            reason=assessment["axes"][axis]["rationale"],
            tone=(
                "missing"
                if assessment["axes"][axis]["score_value"] is None
                else "caution"
                if assessment["axes"][axis]["status"] == "MIXED"
                else "positive"
            ),
        )
        for axis in AXIS_LABELS
    )
    judged = [row for row in judgments if row["entity"] == seed["id"]]
    hosts = sorted({row["source_group"] for row in judged})
    return BlockDetailInput(
        block_id=seed["id"],
        name=seed["title"],
        business_type="제품·기능" if assessment["identity_level"] == "product" else "카테고리 기회",
        keywords=tuple(value for value in (seed.get("keyword"), seed.get("category")) if value),
        summary=(
            "고객 근거 일부는 확인됐지만 시장성과 LG 기회도 입력이 완결되지 않아 추가 조사가 필요합니다."
        ),
        customer_axes=axes,
        channels=tuple(f"{host} 근거" for host in hosts[:3]),
        evidence=_representative_evidence(judged),
        market=MarketInput(
            name="세부 시장 미확정",
            scope="미확인",
            current_year=None,
            current_size_usd_billion=None,
            previous_year=None,
            previous_size_usd_billion=None,
            historical_cagr=None,
            historical_cagr_note="동일 범위의 시장규모·과거 실적 시계열 부족",
            forecast_cagr=None,
            size_score=None,
            recent_growth_score=None,
            forecast_growth_score=None,
            source_name=None,
            source_url=None,
        ),
        lg=LgOpportunityInput(
            technology_fit=None,
            customer_channel_fit=None,
            portfolio_fit=None,
            competitor_gap=None,
            judgment="추가 조사 필요",
            business=seed.get("division") or "미분류",
            customer_task=seed.get("keyword") or "고객 과업 재정의 필요",
            product_gap="미확인",
            competitor_activity=(
                f"사전 비교군 {len(seed.get('competitors', []))}개 정의"
                if seed.get("competitors")
                else "비교군 미정의"
            ),
            related_products=(),
            related_technologies=(),
            internal_checks=(
                InternalCheck(InternalCheckType.TARGET_CUSTOMER, InternalCheckStatus.HOLD),
                InternalCheck(InternalCheckType.SALES_CHANNEL, InternalCheckStatus.HOLD),
                InternalCheck(InternalCheckType.COST_STRUCTURE, InternalCheckStatus.HOLD),
                InternalCheck(InternalCheckType.DEVELOPMENT_EFFORT, InternalCheckStatus.HOLD),
            ),
        ),
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", type=Path, default=Path("config/competitive-sets-v1.json"))
    parser.add_argument(
        "--assessment", type=Path, default=Path("data/research/seed-scoring/20260917/assessment.json")
    )
    parser.add_argument(
        "--judgments", type=Path, default=Path("data/research/seed-scoring/20260917/judgments.json")
    )
    parser.add_argument(
        "--complete-dir", type=Path, default=Path("docs/research/all-block-details-2026-09-18/complete-inputs")
    )
    parser.add_argument(
        "--output", type=Path, default=Path("docs/research/all-block-details-2026-09-18/results.json")
    )
    args = parser.parse_args()

    seeds = _load(args.seeds)["seeds"]
    assessments = {row["id"]: row for row in _load(args.assessment)["results"]}
    judgments = _load(args.judgments)["accepted"]
    complete_inputs = {
        path.stem: block_detail_input_from_mapping(_load(path)) for path in args.complete_dir.glob("*.json")
    }

    responses: list[dict[str, Any]] = []
    excluded: list[dict[str, str]] = []
    for seed in seeds:
        assessment = assessments[seed["id"]]
        if not assessment["scoring_eligible"]:
            excluded.append(
                {
                    "id": seed["id"],
                    "name": seed["title"],
                    "status": "NOT_COMPARABLE",
                    "reason": assessment["exclusion_reason"],
                }
            )
            continue
        detail_input = complete_inputs.get(seed["id"]) or _base_input(seed, assessment, judgments)
        responses.append(build_block_detail(detail_input))

    output = {
        "version": "all-block-details-prototype-v1",
        "responses": responses,
        "excluded": excluded,
        "summary": {
            "totalSeeds": len(seeds),
            "generatedResponses": len(responses),
            "completeOverallScores": sum(row["overall"]["score"] is not None for row in responses),
            "pendingOverallScores": sum(row["overall"]["score"] is None for row in responses),
            "excluded": len(excluded),
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(output["summary"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

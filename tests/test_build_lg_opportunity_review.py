from __future__ import annotations

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "scripts" / "build_lg_opportunity_review.py"
SPEC = importlib.util.spec_from_file_location("lg_opportunity_review", SCRIPT)
assert SPEC and SPEC.loader
review_script = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(review_script)


def page(company_key: str) -> dict:
    return {
        "candidate_id": "robot-vacuum-arm",
        "capability_taxonomy": "robot-vacuum/manipulator",
        "company_key": company_key,
        "kind": "product",
        "name": f"{company_key} official page",
        "source_role": "official_product",
        "url": f"https://example.test/{company_key}",
        "collection_status": "collected",
        "retrieved_at": "2026-09-21T00:00:00+00:00",
        "document_sha256": "a" * 64,
        "review_version": "lg-opportunity-v1",
    }


def test_review_preserves_checkpoint_provenance_and_withholds_incomplete_gap() -> None:
    checkpoint = {"pages": [page(company) for company in ("lg", "roborock", "dreame", "ecovacs", "dyson")]}
    review = {
        "candidate_id": "robot-vacuum-arm",
        "expected_competitor_keys": ["roborock", "dreame", "ecovacs", "dyson"],
        "verdicts": [
            {"company_key": "lg", "status": "UNKNOWN", "capability_match": None, "quote": None},
            {
                "company_key": "roborock",
                "status": "CONFIRMED",
                "capability_match": True,
                "quote": "A mechanical arm is documented.",
            },
            {"company_key": "dreame", "status": "UNKNOWN", "capability_match": None, "quote": None},
            {"company_key": "ecovacs", "status": "UNKNOWN", "capability_match": None, "quote": None},
            {"company_key": "dyson", "status": "UNKNOWN", "capability_match": None, "quote": None},
        ],
    }

    result = review_script.build_review(checkpoint, review)

    assert result["observations"][1]["document_sha256"] == "a" * 64
    assert result["observations"][1]["quote"] == "A mechanical arm is documented."
    assert result["opportunity"]["gapStatus"] == "UNKNOWN"
    assert result["opportunity"]["competitorGap"] is None


def test_review_retains_explicit_not_comparable_scope_without_verdicts() -> None:
    result = review_script.build_review(
        {"pages": []},
        {
            "candidate_id": "sunday-reset-routine",
            "expected_competitor_keys": [],
            "scope_status": "NOT_COMPARABLE",
            "verdicts": [],
        },
    )

    assert result["scopeStatus"] == "NOT_COMPARABLE"
    assert result["opportunity"]["gapStatus"] == "NOT_COMPARABLE"
    assert result["opportunity"]["publicOpportunityScore"] is None

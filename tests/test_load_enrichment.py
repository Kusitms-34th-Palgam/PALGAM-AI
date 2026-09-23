from __future__ import annotations

import copy

import pytest

from palgam_ai.application.analysis.load_enrichment import (
    MEGA_CODES,
    digest,
    keywords,
    trends,
    validate_enrichment,
)


def enrichment() -> dict:
    quote = "The cleaner removes pet hair from upholstery."
    return {
        "schema": "palgam_ai.block_load_enrichment.v1",
        "rows": {
            "pet-cleaner": {
                "candidate_id": "pet-cleaner",
                "identity": {
                    "title": "Pet Cleaner",
                    "category": "반려동물 청소",
                    "category_terms": ["반려동물", "청소기"],
                    "feature_terms": ["pet-hair"],
                },
                "taxonomy": "vacuum/pet-hair",
                "keywords": ["Pet Cleaner", "반려동물 청소", "반려동물", "청소기", "pet-hair"],
                "pet_evidence": False,
                "trends": [
                    {
                        "code": "PET",
                        "display_order": 1,
                        "rationale": (
                            "pet product identity, reviewed pet capability, or candidate-bound pet use evidence"
                        ),
                    },
                    {"code": "PREMIUM_CARE", "display_order": 2, "rationale": "reviewed care capability"},
                ],
                "sources": {
                    "s1": {
                        "candidate_id": "pet-cleaner",
                        "quote": quote,
                        "url": "https://example.test/pet-cleaner",
                        "sha256": digest(quote),
                    }
                },
                **{
                    field: {"text": f"Reviewed {field}.", "sources": ["s1"]}
                    for field in ("overall_summary", "customer_task", "product_gap", "competitor_activity")
                },
            }
        },
    }


def test_keywords_are_identity_bound_and_nonempty() -> None:
    identity = enrichment()["rows"]["pet-cleaner"]["identity"]
    assert keywords(identity) == ["Pet Cleaner", "반려동물 청소", "반려동물", "청소기", "pet-hair"]
    with pytest.raises(ValueError, match="grounded keywords"):
        keywords({})


def test_pet_trend_is_reachable_and_limited_to_be_codes() -> None:
    row = validate_enrichment(enrichment(), "pet-cleaner")
    assert row["trends"][0]["code"] == "PET"
    assert {item["code"] for item in row["trends"]} <= MEGA_CODES
    assert row["trends"] == trends(row["identity"], row["taxonomy"])


def test_rejects_ungrounded_keywords_and_unbound_detail_provenance() -> None:
    bad_keyword = copy.deepcopy(enrichment())
    bad_keyword["rows"]["pet-cleaner"]["keywords"].append("invented")
    with pytest.raises(ValueError, match="ungrounded keywords"):
        validate_enrichment(bad_keyword, "pet-cleaner")

    bad_source = copy.deepcopy(enrichment())
    bad_source["rows"]["pet-cleaner"]["overall_summary"]["sources"] = ["missing"]
    with pytest.raises(ValueError, match="lacks stored provenance"):
        validate_enrichment(bad_source, "pet-cleaner")

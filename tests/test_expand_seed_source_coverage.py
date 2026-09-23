from __future__ import annotations

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "scripts" / "expand_seed_source_coverage.py"
SPEC = importlib.util.spec_from_file_location("expand_seed_source_coverage", SCRIPT)
assert SPEC and SPEC.loader
coverage = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(coverage)


ENTITY = {
    "id": "roborock saros 10r",
    "title": "Roborock Saros 10R",
    "brand": "Roborock",
    "product_or_model": "Saros 10R",
    "category": "청소",
    "identity_groups": [["Roborock"], ["Saros 10R"]],
}


def test_source_group_keeps_naver_authors_independent() -> None:
    assert coverage.source_group("https://blog.naver.com/first/123") == "blog.naver.com/first"
    assert coverage.source_group("https://blog.naver.com/second/456") == "blog.naver.com/second"


def test_eligible_source_rejects_sellers_manuals_and_social_surfaces() -> None:
    assert coverage.is_eligible_source("https://www.techradar.com/reviews/roborock-saros-10r", ENTITY)
    assert not coverage.is_eligible_source("https://www.coupang.com/vp/products/123", ENTITY)
    assert not coverage.is_eligible_source("https://manuals.plus/roborock/saros-10r-manual", ENTITY)
    assert not coverage.is_eligible_source("https://www.youtube.com/watch?v=123456789", ENTITY)
    assert not coverage.is_eligible_source("https://search.pstatic.net/common/123456789", ENTITY)
    assert not coverage.is_eligible_source("https://www.amazon.co.jp/dp/B012345678", ENTITY)
    assert not coverage.is_eligible_source("https://www.naver.com/redirect/123456789", ENTITY)


def test_selection_limits_each_publisher_group_once() -> None:
    selected = coverage.select_distinct_sources(
        [
            ("review", "https://blog.naver.com/author/123456789"),
            ("another review", "https://blog.naver.com/author/987654321"),
            ("lab review", "https://review.example/roborock-saros-10r-review"),
        ],
        existing_groups=set(),
        limit=None,
    )

    assert [entry[2] for entry in selected] == ["blog.naver.com/author", "review.example"]


def test_round_robin_jobs_spreads_first_attempts_across_seeds() -> None:
    jobs = coverage.round_robin_jobs(
        {
            "first": [
                (ENTITY, {"url": "https://first.example/a"}, Path("a")),
                (ENTITY, {"url": "https://first.example/b"}, Path("b")),
            ],
            "second": [(ENTITY, {"url": "https://second.example/a"}, Path("c"))],
        }
    )

    assert [job[1]["url"] for job in jobs] == [
        "https://first.example/a",
        "https://second.example/a",
        "https://first.example/b",
    ]


def test_quote_requires_both_candidate_identity_groups() -> None:
    text = "Overview\nRoborock Saros 10R review explains its low profile and mop performance.\nFooter"

    assert coverage._quote(text, ENTITY["identity_groups"]) == (
        "Roborock Saros 10R review explains its low profile and mop performance."
    )


def test_extract_links_keeps_candidate_links_for_original_identity_verification() -> None:
    text = "[Unrelated review](https://review.example/product/123456789)"

    assert coverage.extract_links(text, ENTITY) == (
        ("Unrelated review", "https://review.example/product/123456789"),
    )


def test_naver_discovery_uses_web_results_without_becoming_evidence() -> None:
    url = coverage.discovery_url(
        "naver", "https://search.naver.com/search.naver?", '"Roborock Saros 10R" 후기'
    )

    assert "where=web" in url
    assert "query=" in url


def test_citation_quality_rejects_interested_sponsored_and_commerce_pages() -> None:
    quote = "Roborock Saros 10R review covers the navigation performance."

    assert coverage.citation_is_eligible({"source_role": "third_party", "text": quote}, quote)
    assert not coverage.citation_is_eligible({"source_role": "interested", "text": quote}, quote)
    assert not coverage.citation_is_eligible(
        {"source_role": "third_party", "text": f"{quote}\nSponsored content"}, quote
    )
    assert not coverage.citation_is_eligible(
        {"source_role": "third_party", "text": f"{quote}\nAdd to cart"}, quote
    )

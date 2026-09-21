"""Regression coverage for the standalone five-axis research runner."""

from __future__ import annotations

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "scripts" / "score_seeds_5axis.py"
SPEC = importlib.util.spec_from_file_location("score_seeds_5axis", SCRIPT)
assert SPEC and SPEC.loader
score_seeds = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(score_seeds)


def test_page_level_affiliate_disclosure_marks_even_a_neutral_quote_as_interested() -> None:
    quote = "The tested product has an automatic cycle."
    page = "When you buy through links on our site, we may earn an affiliate commission."

    assert score_seeds.ad_status(quote, page) == "disclosed_sponsored"


def test_no_disclosure_leaves_a_neutral_quote_unknown() -> None:
    assert score_seeds.ad_status("The tested product has an automatic cycle.", "Independent test report") == "unknown"


def test_verified_original_excerpt_is_not_misclassified_as_discovery() -> None:
    entity = score_seeds.SEED_IDENTITY["hat-care-device"]

    role = score_seeds.source_role(
        {
            "source": "insane_search_verified",
            "url": "https://publisher.example/hat-care-review",
        },
        entity,
    )

    assert role == "third_party"


def test_verified_publisher_can_only_be_downclassified_to_interested() -> None:
    entity = score_seeds.SEED_IDENTITY["hat-care-device"]

    role = score_seeds.source_role(
        {
            "source": "insane_search_verified",
            "publisher_role": "interested",
            "url": "https://brand.example/products/hat-care-machine",
        },
        entity,
    )

    assert role == "interested"


def test_batch_axis_assessment_ignores_discovery_judgments() -> None:
    assessment = score_seeds.axis_assessment(
        [
            {
                "source_role": "discovery",
                "independence": "separate_source",
                "ad_status": "unknown",
                "source_group": "search.example",
            }
        ],
        [],
    )

    assert assessment["score"] is None
    assert assessment["status"] == "UNASSESSED"

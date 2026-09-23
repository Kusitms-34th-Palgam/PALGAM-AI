from __future__ import annotations

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "scripts" / "build_lg_opportunity_review_batch.py"
SPEC = importlib.util.spec_from_file_location("lg_opportunity_review_batch", SCRIPT)
assert SPEC and SPEC.loader
batch_script = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(batch_script)


def test_batch_requires_an_explicit_review_list() -> None:
    try:
        batch_script.build_review_batch({"pages": []}, {})
    except ValueError as error:
        assert "reviews" in str(error)
    else:
        raise AssertionError("batch plan without reviews must fail")


def test_batch_expands_only_an_explicit_capability_match_profile() -> None:
    review = batch_script._expand_review(
        {
            "review_profiles": {
                "vacuum": {
                    "expected_competitor_keys": ["a", "b", "c", "d"],
                    "capability_matches": {"lg": True, "a": True, "b": True, "c": True, "d": True},
                }
            }
        },
        {"candidate_id": "candidate", "review_profile": "vacuum"},
    )

    assert review["expected_competitor_keys"] == ["a", "b", "c", "d"]
    assert review["verdicts"][0] == {
        "company_key": "lg",
        "status": "CONFIRMED",
        "capability_match": True,
        "quote": None,
    }

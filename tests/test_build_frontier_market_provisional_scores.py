from __future__ import annotations

import importlib.util
import json
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "scripts" / "build_frontier_market_provisional_scores.py"
SPEC = importlib.util.spec_from_file_location("frontier_market_scores", SCRIPT)
assert SPEC and SPEC.loader
scores = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(scores)


def _row(candidate_id: str, text: str) -> dict:
    return {
        "candidate_id": candidate_id,
        "candidate_title": candidate_id.title(),
        "market_taxonomy": "robotic vacuum cleaner",
        "mapping_level": "direct",
        "url": f"https://www.grandviewresearch.com/{candidate_id}",
        "status": "collected",
        "relevance": "relevant",
        "observed_utc": "2026-09-21T00:00:00+00:00",
        "text_sha256": "fixture",
        "text": text,
    }


def test_normalize_preserves_exact_global_value_quote_and_timeseries() -> None:
    row = _row(
        "first",
        "The global robotic vacuum cleaner market size was estimated at USD 4.48 billion in 2021 "
        "and is expected to reach USD 5.65 billion in 2022, growing at a CAGR of 23.4% from 2022 to 2030.",
    )

    observation = scores.normalize_row(row)

    assert observation is not None
    assert observation["geography"] == "global"
    assert observation["currency"] == "USD"
    assert observation["market_size"] == 5.65
    assert observation["base_year"] == 2022
    assert observation["previous_market_size"] == 4.48
    assert observation["previous_year"] == 2021
    assert observation["forecast_cagr"] == 23.4
    assert observation["value_quote"] == row["text"]


def test_automated_score_uses_fixed_absolute_rubric_without_review_gate() -> None:
    fixture = json.loads((Path(__file__).parent / "fixtures" / "frontier-market-absolute-v1.json").read_text())

    results = scores.score_observations(fixture["observations"])

    assert {result["candidate_id"] for result in results} == set(fixture["expected_scores"])
    assert all(result["review_status"] == "provisional_automated" for result in results)
    assert {result["candidate_id"]: result["market_score"] for result in results} == fixture["expected_scores"]
    assert all(result["formula_version"] == fixture["formula_version"] for result in results)


def test_automated_score_leaves_incomplete_timeseries_null() -> None:
    observation = scores.normalize_row(
        _row(
            "only",
            "The global robotic vacuum cleaner market size was USD 7.05 billion in 2026 and is "
            "projected to reach USD 13.29 billion by 2031 at a CAGR of 13.52%.",
        )
    )
    assert observation

    result = scores.score_observations([observation])[0]

    assert result["market_score"] is None
    assert result["score_status"] == "partial"


def test_missing_product_signal_never_becomes_a_midpoint_score() -> None:
    observation = scores.normalize_row(
        _row(
            "only",
            "The global robotic vacuum cleaner market size was estimated at USD 4.48 billion in 2021 "
            "and is expected to reach USD 5.65 billion in 2022, growing at a CAGR of 23.4% from 2022 to 2030.",
        )
    )
    assert observation

    result = scores.score_observations([observation])[0]

    assert result["market_score"] is None
    assert result["score_status"] == "partial"
    assert "product-level" in result["reason"]

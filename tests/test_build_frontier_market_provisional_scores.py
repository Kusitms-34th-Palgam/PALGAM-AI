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
    fixture = json.loads((Path(__file__).parent / "fixtures" / "frontier-market-absolute-v2.json").read_text())

    results = scores.score_observations(fixture["observations"])

    assert {result["candidate_id"] for result in results} == set(fixture["expected_scores"])
    assert all(result["review_status"] == "provisional_automated" for result in results)
    assert {result["candidate_id"]: result["market_score"] for result in results} == fixture["expected_scores"]
    assert all(result["formula_version"] == fixture["formula_version"] for result in results)


def test_automated_score_leaves_incomplete_timeseries_null() -> None:
    observation = scores.normalize_row(
        _row(
            "only",
            "The global robotic vacuum cleaner market size was USD 7.05 billion in 2026, and the "
            "outlook remains positive at a CAGR of 13.52%.",
        )
    )
    assert observation

    result = scores.score_observations([observation])[0]

    assert result["market_score"] is None
    assert result["score_status"] == "partial"
    assert "recent growth" in result["reason"]


def test_product_mention_counts_are_not_a_market_input() -> None:
    """absolute-v2 scores market context only, so mention counts never enter M."""

    observation = scores.normalize_row(
        _row(
            "only",
            "The global robotic vacuum cleaner market size was estimated at USD 4.48 billion in 2021 "
            "and is expected to reach USD 5.65 billion in 2022, growing at a CAGR of 23.4% from 2022 to 2030.",
        )
    )
    assert observation
    assert "product_signal_score" not in observation

    result = scores.score_observations([observation])[0]

    assert result["market_score"] is not None
    assert result["formula_version"] == "absolute-v2"
    assert "product_signal_score" not in result["components"]
    assert set(result["components"]) == {
        "market_size_score",
        "recent_growth_score",
        "forecast_growth_score",
    }


def test_absolute_v2_weights_market_context_only() -> None:
    observation = scores.normalize_row(
        _row(
            "weighted",
            "The global robotic vacuum cleaner market size was USD 5.65 billion in 2022, up from "
            "USD 4.48 billion in 2021, growing at a CAGR of 30.0% from 2022 to 2030.",
        )
    )
    assert observation

    result = scores.score_observations([observation])[0]

    # 0.50*50 (size) + 0.25*100 (recent) + 0.25*100 (forecast)
    assert result["components"]["market_size_score"] == 50.0
    assert result["market_score"] == 75.0


def test_national_value_mentioning_operators_globally_is_not_a_global_observation() -> None:
    row = _row(
        "echo",
        "Amazon, Google, and Apple are the three largest smart speaker platform operators globally. "
        "The US robotic vacuum cleaner market was valued at approximately USD 6.4 Billion in 2025.",
    )

    assert scores.normalize_row(row) is None


def test_score_selects_complete_b_tier_definition_regardless_of_file_order() -> None:
    complete = scores.normalize_row(
        _row(
            "same",
            "The global robotic vacuum cleaner market size was USD 5.65 billion in 2022, up from "
            "USD 4.48 billion in 2021, growing at a CAGR of 30.0% from 2022 to 2030.",
        )
    )
    partial = scores.normalize_row(
        _row("same", "The global robotic vacuum cleaner market size was USD 7.05 billion in 2026.")
    )
    tier_c = {**complete, "source_tier": "C", "source_url": "https://example.com/c"}
    assert complete and partial

    for order in ([complete, partial, tier_c], [tier_c, partial, complete]):
        (result,) = scores.score_observations(order)
        assert result["market_score"] == 75.0
        assert result["source_url"] == complete["source_url"]


def test_forecast_points_do_not_become_recent_realized_growth() -> None:
    row = _row(
        "forecast",
        "The global robotic vacuum cleaner market size was estimated at USD 4.48 billion in 2025 "
        "and is projected to grow from USD 5.65 billion in 2026 to USD 10.0 billion by 2030, "
        "at a CAGR of 15.0% from 2026 to 2030.",
    )
    observation = scores.normalize_row(row)
    assert observation is not None
    assert observation["base_year"] == 2025
    assert observation["previous_market_size"] is None
    assert scores.score_observations([observation])[0]["market_score"] is None


def test_build_keeps_collected_market_mapping_when_numbers_do_not_normalize(tmp_path) -> None:
    (tmp_path / "entities.json").write_text(json.dumps({"entities": [
        {"id": "spot", "title": "Spot", "scoring_eligible": True}
    ]}), encoding="utf-8")
    pages = tmp_path / "market-context-pages"
    pages.mkdir()
    (pages / "one.json").write_text(json.dumps({**_row("spot", "Robotic vacuum market report"),
        "status": "collected", "market_taxonomy": "robotic vacuum cleaner", "mapping_level": "direct"}),
        encoding="utf-8")

    _, output = scores.build(tmp_path, observations_name="observations.json", output_name="scores.json")
    (result,) = json.loads(output.read_text(encoding="utf-8"))["scores"]
    assert result["market_score"] is None
    assert result["score_status"] == "partial"
    assert result["mapping_level"] == "direct"
    assert result["market_taxonomy"] == "robotic vacuum cleaner"

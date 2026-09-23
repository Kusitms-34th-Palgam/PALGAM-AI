from __future__ import annotations

import pytest

from palgam_ai.application.analysis.build_block_market_v10_load import (
    MarketLoadValidationError,
    build_load_input,
    validate_load_input,
    validate_load_row,
)


def observation(**overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "candidate_id": "robot-vacuum",
        "market_taxonomy": "robot vacuum cleaner",
        "mapping_level": "direct",
        "geography": "KR",
        "currency": "KRW",
        "unit": "won",
        "base_year": 2025,
        "market_size": 1000.0,
        "previous_market_size": 850.0,
        "previous_year": 2024,
        "forecast_cagr": 9.5,
        "historical_cagr": None,
        "source_url": "https://example.com/robot-vacuum",
        "publisher": "example.com",
        "retrieved_at": "2026-09-21T00:00:00+00:00",
        "definition_quote": "Korean robot vacuum cleaner market definition.",
        "value_quote": "The market grew from 850 in 2024 to 1000 in 2025 and is forecast at 9.5%.",
        "collection_status": "collected",
        "limitations": "A category observation, not product sales.",
    }
    row.update(overrides)
    return row


def score(**overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "candidate_id": "robot-vacuum",
        "market_taxonomy": "robot vacuum cleaner",
        "mapping_level": "direct",
        "market_score": 75.0,
        "score_status": "provisional_automated",
        "reason": "Fixed absolute rubric.",
    }
    row.update(overrides)
    return row


def test_complete_row_preserves_values_and_cites_every_numeric_metric() -> None:
    payload = build_load_input([observation()], [score()], {"robot-vacuum": "101"})

    row = payload["rows"][0]
    assert row["research_status"] == "COMPLETE"
    assert row["mapping_level"] == "DIRECT"
    assert row["values"]["recent_growth"] == pytest.approx(17.6471)
    assert {citation["metric"] for citation in row["citations"]} == {
        "SCOPE_MAPPING",
        "PREVIOUS_SIZE",
        "CURRENT_SIZE",
        "RECENT_GROWTH",
        "FORECAST_CAGR",
    }
    recent = next(citation for citation in row["citations"] if citation["metric"] == "RECENT_GROWTH")
    assert "Derived from" in recent["calculation"]


def test_partial_row_keeps_null_and_a_missing_reason_without_backfill() -> None:
    payload = build_load_input(
        [observation(previous_market_size=None, previous_year=None)],
        [score(market_score=None, score_status="partial")],
        {"robot-vacuum": "101"},
    )

    row = payload["rows"][0]
    assert row["research_status"] == "PARTIAL"
    assert row["values"]["recent_growth"] is None
    assert "RECENT_GROWTH" in row["values"]["missing_reasons"]
    assert "PREVIOUS_SIZE" not in {citation["metric"] for citation in row["citations"]}


def test_failed_unresolved_input_has_no_invented_market_values() -> None:
    unresolved_score = score(
        candidate_id="hat-care",
        mapping_level="unresolved",
        market_taxonomy=None,
        market_score=None,
        score_status="unresolved",
    )
    payload = build_load_input([], [unresolved_score], {"hat-care": "102"})

    row = payload["rows"][0]
    assert row["research_status"] == "FAILED"
    assert row["mapping_level"] == "UNRESOLVED"
    assert row["values"]["current_size"] is None
    assert row["citations"] == []


@pytest.mark.parametrize(
    "row",
    [
        {
            "candidate_id": "missing-scope",
            "research_status": "COMPLETE",
            "mapping_level": "DIRECT",
            "scope_type": "DIRECT",
            "research_reason": "x",
        },
        {
            "candidate_id": "missing-current-citation",
            "research_status": "COMPLETE",
            "mapping_level": "DIRECT",
            "mapping_rationale": "x",
            "scope_type": "DIRECT",
            "research_reason": "x",
            "values": {"current_size": 1, "missing_reasons": {}},
            "citations": [{"metric": "SCOPE_MAPPING"}],
        },
    ],
)
def test_preload_validation_rejects_missing_contract_data(row: dict[str, object]) -> None:
    with pytest.raises(MarketLoadValidationError):
        validate_load_row(row)


def test_preload_validation_rejects_wrong_artifact_schema() -> None:
    with pytest.raises(MarketLoadValidationError, match="unexpected"):
        validate_load_input({"schema": "old", "rows": []})

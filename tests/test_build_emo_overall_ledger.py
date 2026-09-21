from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from build_emo_overall_ledger import build_ledger


def test_ledger_deduplicates_alias_and_never_uses_legacy_m_as_current_overall() -> None:
    ledger = build_ledger(
        comparison_set={"seeds": [{"id": "switchbot-curtain", "title": "SwitchBot"}]},
        comparison_details={
            "excluded": [],
            "responses": [
                {
                    "id": "switchbot-curtain",
                    "customerEvidence": {"score": 30},
                    "market": {"score": 10},
                }
            ],
        },
        frontier_entities={"entities": [{"id": "switchbot curtain 3", "title": "SwitchBot Curtain 3"}]},
        frontier_market={
            "scores": [
                {
                    "candidate_id": "switchbot curtain 3",
                    "market_score": 90,
                    "score_status": "provisional_automated",
                    "formula_version": "absolute-v1",
                }
            ]
        },
        frontier_customer={"seeds": []},
        frontier_source_plan={"candidates": []},
        legacy_opportunity_reviews=[
            {
                "candidate_id": "switchbot-curtain",
                "opportunity": {"publicOpportunityScore": 60, "scoreStatus": "CONFIRMED"},
            }
        ],
        frontier_opportunity_reviews={"reviews": []},
    )

    assert ledger["seed_count"] == 1
    row = ledger["rows"][0]
    assert row["origins"] == ["comparison_set", "frontier"]
    assert row["market"] == 90.0
    assert row["current_overall"] == 60.0
    assert row["bridge_overall"] is None


def test_ledger_marks_incomplete_and_excluded_rows_without_scoring_them() -> None:
    ledger = build_ledger(
        comparison_set={"seeds": [{"id": "routine", "title": "Routine"}, {"id": "product", "title": "Product"}]},
        comparison_details={
            "excluded": [{"id": "routine", "status": "NOT_COMPARABLE"}],
            "responses": [
                {
                    "id": "product",
                    "customerEvidence": {"score": 20},
                    "market": {"score": 40},
                }
            ],
        },
        frontier_entities={"entities": []},
        frontier_market={"scores": []},
        frontier_customer={"seeds": []},
        frontier_source_plan={"candidates": []},
        legacy_opportunity_reviews=[],
        frontier_opportunity_reviews={"reviews": []},
    )

    rows = {row["candidate_id"]: row for row in ledger["rows"]}
    assert rows["routine"]["overall_status"] == "NOT_APPLICABLE"
    assert rows["product"]["overall_status"] == "WAITING_O"
    assert rows["product"]["current_overall"] is None

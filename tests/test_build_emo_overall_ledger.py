from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from build_emo_overall_ledger import build_ledger, load_hashed_inputs, publish_ledger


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
                    "formula_version": "absolute-v2",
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
    assert row["e5"] is None
    assert row["current_overall"] is None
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
    assert rows["product"]["overall_status"] == "WAITING_E5_O"
    assert rows["product"]["current_overall"] is None


def test_ledger_consumes_e5_score_and_formula_version_from_customer_artifact() -> None:
    ledger = build_ledger(
        comparison_set={"seeds": [{"id": "candidate", "title": "Candidate"}]},
        comparison_details={"excluded": [], "responses": []},
        frontier_entities={"entities": [{"id": "candidate", "title": "Candidate"}]},
        frontier_market={
            "scores": [
                {
                    "candidate_id": "candidate",
                    "market_score": 60,
                    "score_status": "provisional_automated",
                    "formula_version": "absolute-v2",
                }
            ]
        },
        frontier_customer={
            "seeds": [
                {
                    "candidate_id": "candidate",
                    "customer_evidence_score": {
                        "score": 40,
                        "status": "ASSESSED",
                        "formula_version": "detail-e5-mean-v1",
                    },
                }
            ]
        },
        frontier_source_plan={"candidates": [{"candidate_id": "candidate"}]},
        legacy_opportunity_reviews=[
            {
                "candidate_id": "candidate",
                "opportunity": {"publicOpportunityScore": 80, "scoreStatus": "CONFIRMED"},
            }
        ],
        frontier_opportunity_reviews={"reviews": []},
    )

    row = ledger["rows"][0]
    assert row["e5"] == 40.0
    assert row["e5_version"] == "detail-e5-mean-v1"
    assert row["current_overall"] == 60.0


def test_observed_e5_is_reference_only_and_null_overrides_old_o() -> None:
    ledger = build_ledger(
        comparison_set={"seeds": [{"id": "candidate", "title": "Candidate"}]},
        comparison_details={"excluded": [], "responses": []},
        frontier_entities={"entities": [{"id": "candidate", "title": "Candidate"}]},
        frontier_market={"scores": [{"candidate_id": "candidate", "market_score": 90,
                                     "formula_version": "absolute-v2"}]},
        frontier_customer={"seeds": [{"candidate_id": "candidate", "customer_evidence_score": {
            "score": None, "formula_version": "detail-e5-mean-v1"},
            "provisional_customer_evidence_score": {"score": 50}}]},
        frontier_source_plan={"candidates": [{"candidate_id": "candidate"}]},
        legacy_opportunity_reviews=[{"candidate_id": "candidate", "opportunity": {
            "publicOpportunityScore": 25, "scoreStatus": "CONFIRMED"}}],
        frontier_opportunity_reviews={"reviews": []},
        opportunity_overrides={"reviews": [{"candidate_id": "candidate", "opportunity": {
            "publicOpportunityScore": None, "scoreStatus": "UNKNOWN",
            "publicOpportunityFormulaVersion": "competitor-capability-coverage-v2"}}]},
    )
    row = ledger["rows"][0]
    assert row["e5"] is None
    assert row["observed_e5"] == 50.0
    assert row["public_opportunity"] is None
    assert row["current_overall"] is None
    assert row["reference_overall"] is None


def test_hashed_inputs_publish_exclusively_and_keep_integrity_separate_from_goal(tmp_path) -> None:
    payloads = {
        "comparison_set": {"seeds": [{"id": "candidate", "title": "Candidate"}]},
        "comparison_details": {"excluded": [], "responses": []},
        "frontier_entities": {"entities": []},
        "frontier_market": {"scores": []},
        "frontier_customer": {"seeds": []},
        "frontier_source_plan": {"candidates": []},
        "legacy_opportunity_reviews": [],
        "frontier_opportunity_reviews": {"reviews": []},
    }
    entries = {}
    for name, payload in payloads.items():
        path = tmp_path / f"{name}.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        entries[name] = {"path": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    manifest = tmp_path / "inputs.json"
    manifest.write_text(json.dumps({"inputs": entries}), encoding="utf-8")

    inputs, metadata = load_hashed_inputs(manifest)
    ledger = build_ledger(**inputs)
    output = tmp_path / "new-ledger"
    publish_ledger(output, ledger, metadata)

    saved = json.loads((output / "metadata.json").read_text(encoding="utf-8"))
    assert saved["data_integrity_passed"] is True
    assert saved["overall_goal_met"] is False
    assert saved["consumed_inputs"]["frontier_customer"]["sha256"] == entries["frontier_customer"]["sha256"]
    with pytest.raises(FileExistsError):
        publish_ledger(output, ledger, metadata)


def test_hashed_inputs_reject_hash_mismatch(tmp_path) -> None:
    path = tmp_path / "comparison-set.json"
    path.write_text("{}", encoding="utf-8")
    manifest = tmp_path / "inputs.json"
    manifest.write_text(
        json.dumps({"inputs": {"comparison_set": {"path": path.name, "sha256": "bad"}}}), encoding="utf-8"
    )

    with pytest.raises(ValueError, match="hash mismatch"):
        load_hashed_inputs(manifest)


def test_goal_requires_more_than_one_ready_current_overall(tmp_path) -> None:
    row = {
        "candidate_id": "candidate",
        "title": "Candidate",
        "scope_status": "IN_SCOPE",
        "origins": ["fixture"],
        "source_candidate_ids": ["candidate"],
        "e5": 90.0,
        "e5_status": "READY",
        "e5_version": "fixture",
        "market": 90.0,
        "market_status": "READY",
        "market_version": "absolute-v2",
        "public_opportunity": 90.0,
        "opportunity_status": "READY",
        "opportunity_version": "fixture",
        "overall_status": "READY_PROVISIONAL",
        "current_overall": 90.0,
        "bridge_overall": None,
    }
    ledger = {
        "seed_count": 1,
        "summary": {"ready_current_overall": 1, "legacy_m_bridge_overall": 0},
        "rows": [row],
    }
    one_output = tmp_path / "one"
    publish_ledger(one_output, ledger, {})
    assert json.loads((one_output / "metadata.json").read_text())["overall_goal_met"] is False

    ledger["summary"]["ready_current_overall"] = 2
    ledger["rows"].append(row | {"candidate_id": "candidate-2", "title": "Candidate 2"})
    two_output = tmp_path / "two"
    publish_ledger(two_output, ledger, {})
    assert json.loads((two_output / "metadata.json").read_text())["overall_goal_met"] is True

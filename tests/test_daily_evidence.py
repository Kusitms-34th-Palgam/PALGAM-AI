from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path

import pytest

from palgam_ai.application.analysis.adjudicate_stored_evidence import load_stored_contexts
from palgam_ai.application.collection.run_daily_evidence import collect_daily_evidence
from palgam_ai.infrastructure.persistence.run_layout import RunLayout


class Result:
    ok = True
    stop_reason = "success"

    def __init__(self, text: str) -> None:
        self.text = text

    def to_untrusted_text(self) -> str:
        return self.text


def _daily(tmp_path: Path) -> tuple[date, Path]:
    run_date = date(2026, 9, 23)
    directory = RunLayout(tmp_path, run_date, "daily-instagram-frontier").run_directory
    directory.mkdir(parents=True)
    discovery = directory / "daily-discovery.json"
    discovery.write_text(
        json.dumps(
            {
                "schema": "palgam_ai.daily_discovery.v1",
                "status": "discovery_only",
                "candidate_ids": ["roborock q7"],
                "candidates": [
                    {
                        "candidate_id": "roborock q7",
                        "brand": "Roborock",
                        "product_or_model": "Q7",
                        "household_tasks": ["청소"],
                        "discovery_mentions": [],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    selection = tmp_path / "selection.json"
    selection.write_text(
        json.dumps(
            {
                "schema": "palgam_ai.daily_candidate_selection.v1",
                "candidate_ids": ["roborock q7"],
                "discovery_sha256": hashlib.sha256(discovery.read_bytes()).hexdigest(),
            }
        ),
        encoding="utf-8",
    )
    return run_date, selection


def test_daily_evidence_preserves_bounded_search_and_originals(tmp_path: Path) -> None:
    run_date, selection = _daily(tmp_path)
    calls: list[str] = []

    def fetch(url: str, **_kwargs: object) -> Result:
        calls.append(url)
        if "publisher.example" in url:
            return Result("Roborock Q7 review: suction performance confirmed.")
        return Result("Roborock Q7 review https%3A%2F%2Fpublisher.example%2Freviews%2Froborock-q7-long")

    summary = collect_daily_evidence(
        tmp_path, run_date, selection, fetch, query_budget=1, resolve=lambda _host: ("8.8.8.8",)
    )
    run = RunLayout(tmp_path, run_date, "daily-candidate-evidence").run_directory
    assert summary["candidate_count"] == summary["collected"] == 1
    assert len(calls) == 2
    assert len(list((run / "search").glob("*.json"))) == 1
    assert len(list((run / "original").glob("*.json"))) == 1
    assert json.loads((run / "entities.json").read_text())["entities"][0]["scoring_eligible"] is True
    assert "publisher.example" not in (run / "entities.json").read_text()
    contexts = load_stored_contexts(run)
    assert contexts and contexts[0].candidate_id == "roborock q7"


def test_daily_evidence_rejects_changed_review_without_fetch(tmp_path: Path) -> None:
    run_date, selection = _daily(tmp_path)
    calls = 0

    def fetch(_url: str, **_kwargs: object) -> Result:
        nonlocal calls
        calls += 1
        return Result("No relevant original")

    collect_daily_evidence(tmp_path, run_date, selection, fetch, query_budget=1)
    changed = json.loads(selection.read_text(encoding="utf-8"))
    changed["review_note"] = "changed after collection"
    selection.write_text(json.dumps(changed), encoding="utf-8")
    with pytest.raises(ValueError, match="changed after collection"):
        collect_daily_evidence(tmp_path, run_date, selection, fetch, query_budget=1)
    assert calls == 1


def test_daily_evidence_rejects_changed_query_plan(tmp_path: Path) -> None:
    run_date, selection = _daily(tmp_path)
    calls = 0

    def fetch(_url: str, **_kwargs: object) -> Result:
        nonlocal calls
        calls += 1
        return Result("No relevant original")

    collect_daily_evidence(tmp_path, run_date, selection, fetch, query_budget=1)
    with pytest.raises(ValueError, match="changed after collection"):
        collect_daily_evidence(tmp_path, run_date, selection, fetch, query_budget=2)
    assert calls == 1

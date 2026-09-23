from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest
from test_stored_checkpoint_bridge import _source

from palgam_ai.application.analysis.run_daily_stored_analysis import analyze_daily_saved_evidence


class NoJudgmentModel:
    last_model = "fixture"

    def propose(self, *, prompt: str, schema: dict[str, object]) -> str:
        del prompt, schema
        return '{"judgments": []}'


def test_daily_analysis_uses_saved_originals_and_keeps_null_scores(tmp_path: Path) -> None:
    run_date = date(2026, 9, 23)
    _source(tmp_path)
    first = analyze_daily_saved_evidence(tmp_path, run_date, NoJudgmentModel())
    second = analyze_daily_saved_evidence(tmp_path, run_date, NoJudgmentModel())
    report = json.loads((tmp_path / run_date.isoformat() / "daily-customer-analysis" /
                         "issue-31-customer-evidence-immutable.json").read_text())
    assert first == second
    assert first["contexts"] >= 1
    assert first["accepted_judgments"] == 0
    assert report["seeds"][0]["customer_evidence_score"]["score"] is None


def test_daily_analysis_rejects_stale_source_before_model_call(tmp_path: Path) -> None:
    run_date = date(2026, 9, 23)
    source_run, _saved = _source(tmp_path)
    analyze_daily_saved_evidence(tmp_path, run_date, NoJudgmentModel())
    entities = source_run / "entities.json"
    payload = json.loads(entities.read_text())
    payload["entities"][0]["title"] = "changed"
    entities.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="changed after processing"):
        analyze_daily_saved_evidence(tmp_path, run_date, NoJudgmentModel())

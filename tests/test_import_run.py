from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from palgam_ai.application.persistence.import_run import ImportManifestError, build_import_sql


def _manifest() -> dict:
    return {
        "schema": "palgam_ai.import_run.v1",
        "blocks": [
            {
                "external_key": "candidate:steam-cleaner",
                "title": "Steam cleaner",
                "summary": "fixture",
                "business_division": "LIVING_SOLUTION",
                "keywords": ["cleaning"],
                "evidence": [
                    {
                        "fetch_status": "collected",
                        "channel_code": "web_article",
                        "source_title": "Fixture article",
                        "source_url": "https://example.test/article",
                        "source_type": "ORIGINAL",
                        "content": "x" * 1300,
                        "published_at": None,
                        "collected_at": "2026-09-17T00:00:00Z",
                    },
                    {
                        "fetch_status": "access_blocked",
                        "channel_code": "web_article",
                        "source_url": "https://example.test/blocked",
                        "source_type": "ORIGINAL",
                        "collected_at": "2026-09-17T00:00:00Z",
                    },
                ],
                "analysis": {
                    "version": 1,
                    "overall_score": 54.7,
                    "coverage": 0.6,
                    "analyzed_at": "2026-09-17T00:00:00Z",
                    "axes": [
                        {"axis": "PAIN", "score": 3, "status": "SUPPORTED", "rationale": "quote"},
                        {"axis": "ATTENTION", "score": None, "status": "UNASSESSED", "rationale": None},
                        {"axis": "PRODUCT", "score": 2, "status": "MIXED", "rationale": "quote"},
                        {"axis": "TECHNOLOGY", "score": None, "status": "INSUFFICIENT", "rationale": None},
                        {"axis": "COMMITMENT", "score": None, "status": "UNASSESSED", "rationale": None},
                    ],
                },
            }
        ],
    }


def test_import_run_generates_idempotent_block_isolated_sql(tmp_path: Path) -> None:
    source = tmp_path / "run.json"
    output = tmp_path / "load.sql"
    source.write_text(json.dumps(_manifest()), encoding="utf-8")

    summary = build_import_sql(source, output)
    sql = output.read_text(encoding="utf-8")

    assert (summary.blocks, summary.evidence, summary.skipped_evidence, summary.analyses) == (1, 1, 1, 1)
    assert "ON CONFLICT (external_key) WHERE external_key IS NOT NULL DO NOTHING" in sql
    assert "ON CONFLICT (block_id, version) DO NOTHING" in sql
    assert "ON CONFLICT (block_analysis_id, axis) DO NOTHING" in sql
    assert "ON CONFLICT (block_id, source_type, md5(source_url)) DO NOTHING" in sql
    assert "PALGAM import failed for external_key" in sql
    assert "access_blocked" not in sql
    assert "x" * 1201 not in sql


def test_import_run_rejects_unregistered_channel_before_sql_generation(tmp_path: Path) -> None:
    payload = _manifest()
    payload["blocks"][0]["evidence"][0]["channel_code"] = "made_up"
    source = tmp_path / "run.json"
    source.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ImportManifestError, match="unregistered channel_code"):
        build_import_sql(source, tmp_path / "load.sql")


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("published_at", 1, "nullable string"),
        ("content", 1, "nullable string"),
        ("source_title", 1, "nullable string"),
        ("collected_at", "2026-09-17T00:00:00", "timezone offset"),
    ],
)
def test_import_run_rejects_invalid_evidence_types_and_naive_timestamps(
    tmp_path: Path, field: str, value: object, message: str
) -> None:
    payload = _manifest()
    payload["blocks"][0]["evidence"][0][field] = value
    source = tmp_path / "run.json"
    source.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ImportManifestError, match=message):
        build_import_sql(source, tmp_path / "load.sql")


@pytest.mark.parametrize("field", ["version", "overall_score", "coverage"])
def test_import_run_rejects_boolean_analysis_numbers(tmp_path: Path, field: str) -> None:
    payload = _manifest()
    payload["blocks"][0]["analysis"][field] = True
    source = tmp_path / "run.json"
    source.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ImportManifestError):
        build_import_sql(source, tmp_path / "load.sql")


def test_import_run_rejects_boolean_axis_score_and_same_input_output_path(tmp_path: Path) -> None:
    source = tmp_path / "run.json"
    payload = _manifest()
    payload["blocks"][0]["analysis"]["axes"][0]["score"] = True
    source.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ImportManifestError, match="input and output"):
        build_import_sql(source, source)
    with pytest.raises(ImportManifestError, match="axis score"):
        build_import_sql(source, tmp_path / "load.sql")


def test_import_run_rejects_hard_link_output_alias(tmp_path: Path) -> None:
    source = tmp_path / "run.json"
    output_alias = tmp_path / "load.sql"
    source.write_text(json.dumps(_manifest()), encoding="utf-8")
    os.link(source, output_alias)

    with pytest.raises(ImportManifestError, match="input and output"):
        build_import_sql(source, output_alias)

    assert json.loads(source.read_text(encoding="utf-8"))["schema"] == "palgam_ai.import_run.v1"


def test_import_run_separates_block_evidence_and_analysis_savepoints(tmp_path: Path) -> None:
    source = tmp_path / "run.json"
    output = tmp_path / "load.sql"
    source.write_text(json.dumps(_manifest()), encoding="utf-8")

    build_import_sql(source, output)
    sql = output.read_text(encoding="utf-8")

    assert sql.count("  BEGIN") == 2
    assert "PALGAM analysis import failed for external_key" in sql

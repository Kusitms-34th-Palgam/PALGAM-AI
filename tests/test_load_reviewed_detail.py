from __future__ import annotations

import hashlib
import json
from pathlib import Path
from unittest.mock import Mock

import psycopg
import pytest
from test_build_block_detail_v11_load_sql import detail, lg, mapping, v10
from test_load_enrichment import enrichment

from palgam_ai.application.persistence import load_reviewed_detail as loader


def _inputs(tmp_path: Path) -> tuple[Path, ...]:
    candidate = detail()
    candidate["rows"][0]["parent"]["status"] = "READY"
    candidate["rows"][0]["parent"].update(
        {
            "customer_evidence_score": 10,
            "market_score": 20,
            "lg_opportunity_score": 30,
            "overall_score": 20,
        }
    )
    # The normal fixture has UNKNOWN LG and null O; use a partial bundle to
    # check that an otherwise valid incomplete snapshot is rejected before DB.
    candidate["rows"][0]["parent"].update(
        {
            "status": "PARTIAL",
            "customer_evidence_score": None,
            "market_score": None,
            "lg_opportunity_score": None,
            "overall_score": None,
        }
    )
    reviewed_enrichment = enrichment()
    row = reviewed_enrichment["rows"].pop("pet-cleaner")
    row["candidate_id"] = "candidate"
    for source in row["sources"].values():
        source["candidate_id"] = "candidate"
    reviewed_enrichment["rows"]["candidate"] = row
    payloads = [candidate, v10(), lg(), mapping(), reviewed_enrichment]
    paths = tuple(tmp_path / f"{name}.json" for name in ("detail", "market", "lg", "mapping", "enrichment"))
    for path, payload in zip(paths, payloads, strict=True):
        path.write_text(json.dumps(payload), encoding="utf-8")
    approval = tmp_path / "approval.json"
    approval.write_text(
        json.dumps(
            {
                "schema": "palgam_ai.reviewed_detail_approval.v1",
                "decision": "approved",
                "reviewer": "operator",
                "sha256": {
                    name: hashlib.sha256(path.read_bytes()).hexdigest()
                    for name, path in zip(("detail", "market", "lg", "mapping", "enrichment"), paths, strict=True)
                },
            }
        ),
        encoding="utf-8",
    )
    return (*paths, approval)


def test_loader_rejects_incomplete_or_modified_review_before_db(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = _inputs(tmp_path)
    connect = Mock(side_effect=AssertionError("database must not be contacted"))
    monkeypatch.setattr(loader.psycopg, "connect", connect)
    with pytest.raises(loader.ReviewedLoadError, match="READY"):
        loader.load_reviewed_detail(*paths, "postgresql://example")
    connect.assert_not_called()

    paths[0].write_text("{}", encoding="utf-8")
    with pytest.raises(loader.ReviewedLoadError, match="changed after approval"):
        loader.load_reviewed_detail(*paths, "postgresql://example")
    connect.assert_not_called()


def test_loader_checks_schema_and_executes_only_prepared_sql(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    paths = _inputs(tmp_path)
    monkeypatch.setattr(loader, "prepare_reviewed_detail", lambda *_args: ("BEGIN; SELECT 1; COMMIT;", 1))
    cursor = Mock()
    cursor.fetchone.side_effect = [("13",), ("verify_block_detail_snapshot_input_bundle",)]
    cursor.__enter__ = Mock(return_value=cursor)
    cursor.__exit__ = Mock(return_value=False)
    connection = Mock()
    connection.cursor.return_value = cursor
    connection.__enter__ = Mock(return_value=connection)
    connection.__exit__ = Mock(return_value=False)
    connect = Mock(return_value=connection)
    monkeypatch.setattr(loader.psycopg, "connect", connect)

    assert loader.load_reviewed_detail(*paths, "postgresql://example") == 1
    assert cursor.execute.call_args_list[-1].args == ("BEGIN; SELECT 1; COMMIT;",)
    assert connect.call_args.kwargs["autocommit"] is True
    cursor.fetchone.side_effect = [("11",)]
    with pytest.raises(loader.ReviewedLoadError, match="V13"):
        loader.load_reviewed_detail(*paths, "postgresql://example")


def test_database_error_is_sanitized(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    paths = _inputs(tmp_path)
    monkeypatch.setattr(loader, "prepare_reviewed_detail", lambda *_args: ("BEGIN;", 1))
    monkeypatch.setattr(
        loader.psycopg, "connect", Mock(side_effect=psycopg.OperationalError("secret password and original text"))
    )
    with pytest.raises(loader.ReviewedLoadError, match="BE detail load failed") as error:
        loader.load_reviewed_detail(*paths, "postgresql://example")
    assert "secret" not in str(error.value)

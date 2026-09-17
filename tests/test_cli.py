from __future__ import annotations

from datetime import UTC, datetime

import pytest

from palgam_ai import cli
from palgam_ai.domain.collection.models import CollectionRun, CollectionStatus, SourceCollectionResult


def test_cli_rejects_collection_without_a_query(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.argv", ["palgam-ai", "collect"])

    with pytest.raises(SystemExit):
        cli.main()


def test_cli_rejects_collection_without_an_explicit_source() -> None:
    with pytest.raises(SystemExit):
        cli.main(["collect", "--query", "dryer"])


def test_cli_dispatches_only_an_explicitly_composed_command() -> None:
    calls: list[str] = []

    cli.main(["analyze"], commands={"analyze": lambda: calls.append("analyze")})

    assert calls == ["analyze"]


def test_cli_requires_file_input_and_output_for_import_run() -> None:
    with pytest.raises(SystemExit):
        cli.main(["import-run"])


def test_cli_default_collection_emits_source_statuses_without_rows_or_credentials(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    run = CollectionRun.create(
        started_at=datetime.now(UTC),
        status=CollectionStatus.PARTIAL,
        source_results=(SourceCollectionResult("hn", CollectionStatus.COLLECTED),),
    )
    monkeypatch.setattr(cli, "_collect_public_api", lambda _queries, _sources: run)

    returned = cli.main(["collect", "--query", "dryer", "--source", "hn"])

    assert returned == run
    output = capsys.readouterr().out
    assert '"status": "partial"' in output
    assert '"source_id": "hn"' in output
    assert "rows" not in output

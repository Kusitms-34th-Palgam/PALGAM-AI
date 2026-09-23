from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from palgam_ai import cli
from palgam_ai.domain.collection.frontier import FrontierRun, FrontierState
from palgam_ai.domain.collection.models import CollectionRun, CollectionStatus, SourceCollectionResult


def test_cli_rejects_collection_without_a_query(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.argv", ["palgam-ai", "collect"])

    with pytest.raises(SystemExit):
        cli.main()


def test_daily_command_fails_closed_without_loading_backend(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as error:
        cli.main(["run-daily"])
    assert error.value.code == 2
    assert "unavailable until the persisted analysis" in capsys.readouterr().err


def test_reviewed_detail_command_rejects_missing_inputs() -> None:
    with pytest.raises(SystemExit) as error:
        cli.main(["load-reviewed-detail"])
    assert error.value.code == 2


def test_reviewed_detail_command_only_emits_counts(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    calls: list[object] = []
    monkeypatch.setattr(cli, "load_reviewed_detail", lambda *args: calls.extend(args) or 1)
    monkeypatch.setenv("PALGAM_DB_URL", "postgresql://private-token")
    cli.main([
        "load-reviewed-detail", "--detail", "d.json", "--market", "m.json", "--lg", "l.json",
        "--mapping", "map.json", "--enrichment", "e.json", "--approval", "a.json",
    ])
    assert len(calls) == 7
    assert calls[-1] == "postgresql://private-token"
    assert capsys.readouterr().out.strip() == '{"loaded_snapshots": 1}'


def test_daily_discovery_rejects_zero_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "configured_insane_search_fetcher", lambda: lambda **_kwargs: None)
    with pytest.raises(SystemExit) as error:
        cli.main(["collect-daily-discovery", "--page-budget", "0"])
    assert error.value.code == 2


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


def test_cli_frontier_composes_the_configured_runtime_and_emits_only_summary(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path
) -> None:
    frontier = FrontierRun(CollectionStatus.PARTIAL, FrontierState.new(("home",)), 1, 2)
    calls: list[tuple[object, ...]] = []
    monkeypatch.setattr(
        cli,
        "_run_topic_frontier",
        lambda root, run_date, run_id, page_budget: calls.append((root, run_date, run_id, page_budget)) or frontier,
    )

    returned = cli.main(
        [
            "collect-frontier",
            "--run-date",
            "2026-09-17",
            "--run-id",
            "engine-smoke",
            "--page-budget",
            "1",
            "--data-root",
            str(tmp_path),
        ]
    )

    assert returned is frontier
    assert calls == [(tmp_path, date(2026, 9, 17), "engine-smoke", 1)]
    assert capsys.readouterr().out == '{"status": "partial", "collected_count": 1, "remaining_queue_count": 2}\n'


def test_frontier_runtime_loads_the_configured_fetcher_before_running(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class EngineResult:
        ok = True
        content = "# Home\n\n/popular/cleaning/?utm_source=topic_pill"

    calls: list[str] = []

    def fetch(url: str, **_kwargs: object) -> EngineResult:
        calls.append(url)
        return EngineResult()

    monkeypatch.setattr(cli, "configured_insane_search_fetcher", lambda: fetch)

    result = cli._run_topic_frontier(tmp_path, date(2026, 9, 17), "engine-smoke", 1)

    assert calls == ["https://www.instagram.com/popular/home/"]
    assert result.status is CollectionStatus.PARTIAL

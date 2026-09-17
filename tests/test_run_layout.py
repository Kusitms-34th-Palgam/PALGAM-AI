from datetime import date, datetime
from pathlib import Path

import pytest

from palgam_ai.infrastructure.persistence.run_layout import RunLayout, RunLayoutError, discover_runs


def test_layout_resolves_every_preserved_path_from_the_date_and_run_id() -> None:
    layout = RunLayout(Path("data"), date(2026, 9, 13), "insane-search")

    assert layout.run_directory == Path("data/2026-09-13/insane-search")
    assert layout.frontier_path == Path("data/2026-09-13/insane-search/frontier.json")
    assert layout.discovery_seeds_path == Path("data/2026-09-13/insane-search/discovery-seeds.json")
    assert layout.topic_gate_reports_directory == Path("data/2026-09-13/insane-search/topic-gate-reports")
    assert layout.pages_directory == Path("data/2026-09-13/insane-search/pages")
    assert layout.frontier_lock_path == Path("data/2026-09-13/insane-search/.frontier.lock")
    assert layout.evidence_kind_directory("search") == Path("data/2026-09-13/insane-search/search")
    assert layout.evidence_kind_directory("original") == Path("data/2026-09-13/insane-search/original")


def test_evidence_paths_stay_relative_to_the_run_so_preserved_manifests_keep_resolving() -> None:
    layout = RunLayout(Path("data"), date(2026, 9, 13), "insane-search")

    preserved_raw_content_path = "search/68d547bf572edf305a215421.txt"

    assert (layout.run_directory / preserved_raw_content_path) == (
        layout.evidence_kind_directory("search") / "68d547bf572edf305a215421.txt"
    )


def test_a_rerun_keeps_its_own_directory_under_the_same_date() -> None:
    run = RunLayout(Path("data"), date(2026, 9, 13), "insane-search")
    rerun = RunLayout(Path("data"), date(2026, 9, 13), "insane-search-rerun-1")

    assert run.run_directory != rerun.run_directory
    assert run.run_directory.parent == rerun.run_directory.parent


@pytest.mark.parametrize("run_id", ["", " ", "../escape", "insane/search", "Insane-Search", "insane--search", "-run"])
def test_layout_rejects_a_run_id_that_would_escape_or_shadow_the_contract(run_id: str) -> None:
    with pytest.raises(RunLayoutError):
        RunLayout(Path("data"), date(2026, 9, 13), run_id)


def test_layout_rejects_an_unknown_evidence_kind() -> None:
    layout = RunLayout(Path("data"), date(2026, 9, 13), "insane-search")

    with pytest.raises(RunLayoutError):
        layout.evidence_kind_directory("original-and-search")


def test_parse_reads_back_the_same_layout() -> None:
    layout = RunLayout(Path("data"), date(2026, 9, 13), "insane-search")

    assert RunLayout.parse(layout.run_directory) == layout


def test_parse_rejects_a_directory_that_is_not_under_a_date() -> None:
    with pytest.raises(RunLayoutError):
        RunLayout.parse(Path("data/instagram-frontier/insane-search"))


@pytest.mark.parametrize("date_name", ["20260913", "2026-W37-1", "2026-9-13", "2026-13-45"])
def test_parse_rejects_a_date_directory_that_is_not_the_exact_contract_form(date_name: str) -> None:
    # date.fromisoformat also accepts compact and ISO week forms, which would resolve to a
    # directory other than the one that was read.
    with pytest.raises(RunLayoutError):
        RunLayout.parse(Path("data") / date_name / "insane-search")


def test_layout_rejects_a_datetime_so_the_directory_carries_no_time_component() -> None:
    with pytest.raises(RunLayoutError):
        RunLayout(Path("data"), datetime(2026, 9, 13), "insane-search")


def test_discover_runs_returns_oldest_first_and_skips_foreign_directories(tmp_path: Path) -> None:
    (tmp_path / "2026-09-13" / "insane-search").mkdir(parents=True)
    (tmp_path / "2026-09-13" / "insane-search-rerun-1").mkdir(parents=True)
    (tmp_path / "2026-09-12" / "public-api-robot-vacuum").mkdir(parents=True)
    (tmp_path / "instagram-frontier" / "legacy").mkdir(parents=True)
    (tmp_path / "2026-09-13" / "Not A Run").mkdir(parents=True)
    (tmp_path / "20260913" / "compact-date").mkdir(parents=True)
    (tmp_path / "2026-W37-1" / "iso-week-date").mkdir(parents=True)

    discovered = discover_runs(tmp_path)

    assert [(layout.run_date, layout.run_id) for layout in discovered] == [
        (date(2026, 9, 12), "public-api-robot-vacuum"),
        (date(2026, 9, 13), "insane-search"),
        (date(2026, 9, 13), "insane-search-rerun-1"),
    ]


def test_every_discovered_run_reads_back_as_the_directory_it_was_found_in(tmp_path: Path) -> None:
    (tmp_path / "2026-09-13" / "insane-search").mkdir(parents=True)
    (tmp_path / "20260913" / "compact-date").mkdir(parents=True)

    discovered = discover_runs(tmp_path)

    assert discovered
    for layout in discovered:
        assert layout.run_directory.is_dir()
        assert RunLayout.parse(layout.run_directory) == layout


def test_discover_runs_on_a_missing_root_is_empty_rather_than_an_error(tmp_path: Path) -> None:
    assert discover_runs(tmp_path / "absent") == ()

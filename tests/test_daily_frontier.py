from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from palgam_ai.application.collection.run_daily_frontier import DailyFrontier
from palgam_ai.domain.collection.frontier import TopicObservation
from palgam_ai.domain.collection.models import CollectionStatus
from palgam_ai.infrastructure.collection.instagram_frontier import TopicPageFetch
from palgam_ai.infrastructure.persistence.daily_lock import daily_lock
from palgam_ai.infrastructure.persistence.run_layout import RunLayout


class Fetcher:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def fetch(self, slug: str, depth: int) -> TopicPageFetch:
        self.calls.append(slug)
        return TopicPageFetch(
            TopicObservation(
                slug, depth, f"https://www.instagram.com/popular/{slug}/", CollectionStatus.COLLECTED,
                display_summary="Roborock Q7 vacuum cleaner" if slug == "home" else None,
                content_sha256=f"hash-{slug}",
            ),
            f"raw:{slug}",
        )


def test_daily_freezes_saved_observations_and_refuses_duplicate(tmp_path: Path) -> None:
    fetcher = Fetcher()
    run_date = date(2026, 9, 23)
    daily = DailyFrontier(fetcher, tmp_path, page_budget=7)

    run = daily.run(run_date)
    layout = RunLayout(tmp_path, run_date, "daily-instagram-frontier")
    frozen = json.loads((layout.run_directory / "daily-discovery.json").read_text())

    assert run.status is CollectionStatus.COLLECTED
    assert len(fetcher.calls) == 7
    assert frozen["status"] == "discovery_only"
    assert frozen["candidate_ids"] == ["roborock q7"]
    assert frozen["candidates"][0]["brand"] == "Roborock"
    assert frozen["candidates"][0]["discovery_mentions"][0]["observation_sha256"] == "hash-home"
    assert "hash-home" in frozen["source_observation_hashes"]
    with pytest.raises(RuntimeError, match="already been frozen"):
        daily.run(run_date)
    assert len(fetcher.calls) == 7


def test_daily_retries_incomplete_checkpoint_without_refetching(tmp_path: Path) -> None:
    fetcher = Fetcher()
    run_date = date(2026, 9, 23)
    layout = RunLayout(tmp_path, run_date, "daily-instagram-frontier")
    from palgam_ai.application.collection.run_topic_frontier import CheckpointedTopicFrontierRun
    from palgam_ai.infrastructure.persistence.frontier_checkpoint_store import FileFrontierCheckpointStore

    CheckpointedTopicFrontierRun(fetcher, FileFrontierCheckpointStore(layout), pace_seconds=0).run(page_budget=1)
    assert fetcher.calls == ["home"]

    partial = DailyFrontier(fetcher, tmp_path, page_budget=2).run(run_date)
    assert partial.remaining_queue_count == 4
    assert not (layout.run_directory / "daily-discovery.json").exists()
    assert fetcher.calls == ["home", "kitchen", "cleaning"]
    completed = DailyFrontier(fetcher, tmp_path, page_budget=4).run(run_date)
    assert completed.remaining_queue_count == 0
    assert (layout.run_directory / "daily-discovery.json").exists()
    assert len(fetcher.calls) == 7


def test_daily_lock_rejects_overlapping_execution_and_releases_after_failure(tmp_path: Path) -> None:
    with daily_lock(tmp_path):
        with pytest.raises(RuntimeError, match="already running"):
            with daily_lock(tmp_path):
                pass
    with daily_lock(tmp_path):
        pass

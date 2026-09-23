from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path

import pytest

from palgam_ai.domain.collection.frontier import FrontierRun, FrontierState, TopicObservation
from palgam_ai.domain.collection.models import CollectionStatus
from palgam_ai.infrastructure.persistence.atomic_file import publish_text_exclusive
from palgam_ai.infrastructure.persistence.frontier_checkpoint_store import FileFrontierCheckpointStore, _page_stem
from palgam_ai.infrastructure.persistence.run_layout import RunLayout


def _layout(root: Path) -> RunLayout:
    return RunLayout(root, date(2026, 9, 13), "insane-search")


def _observation(slug: str) -> TopicObservation:
    return TopicObservation(slug, 0, f"https://www.instagram.com/popular/{slug}/", CollectionStatus.COLLECTED)


def _body_digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()[:16]


def test_a_page_saved_before_a_manifest_failure_is_recovered_on_resume(tmp_path: Path) -> None:
    layout = _layout(tmp_path)
    store = FileFrontierCheckpointStore(layout)
    with store.lock():
        store.save_run(
            FrontierRun(
                CollectionStatus.PARTIAL,
                FrontierState.new(("cleaning", "laundry")),
                0,
                2,
            )
        )
        # The crash happens here: the page is on disk but the manifest still lists it pending.
        store.save_page(_observation("cleaning"), "raw body")

    with store.lock():
        resumed = store.load_state()

    assert resumed is not None
    assert "cleaning" in resumed.visited_slugs
    assert [item.slug for item in resumed.pending] == ["laundry"]
    assert [item.slug for item in resumed.observations] == ["cleaning"]


def test_a_repeated_request_never_replaces_the_preserved_first_response(tmp_path: Path) -> None:
    layout = _layout(tmp_path)
    store = FileFrontierCheckpointStore(layout)
    with store.lock():
        store.save_page(_observation("cleaning"), "first body")
        store.save_page(_observation("cleaning"), "second body")

    metadata = json.loads(next(layout.pages_directory.glob("*.json")).read_text())
    raw = layout.run_directory / metadata["raw_content_path"]

    assert raw.read_text() == "first body"
    assert metadata["observation"]["slug"] == "cleaning"


def test_metadata_points_at_its_own_raw_body_after_a_raw_only_interruption(tmp_path: Path) -> None:
    layout = _layout(tmp_path)
    interrupted = "body from the interrupted attempt"
    retried = "body from the retry"

    # Reproduce the crash boundary directly: the raw body is on disk and its metadata was
    # never published, so the resumed run requests the same slug again.
    orphan = layout.pages_directory / f"{_page_stem('cleaning')}-{_body_digest(interrupted)}.txt"
    orphan.parent.mkdir(parents=True, exist_ok=True)
    orphan.write_text(interrupted, encoding="utf-8")

    store = FileFrontierCheckpointStore(layout)
    with store.lock():
        store.save_page(_observation("cleaning"), retried)

    metadata = json.loads(next(layout.pages_directory.glob("*.json")).read_text())
    raw = layout.run_directory / metadata["raw_content_path"]

    assert raw.read_text() == retried
    assert _body_digest(retried) in metadata["raw_content_path"]
    # The interrupted attempt's body is preserved rather than overwritten.
    assert orphan.read_text() == interrupted


def test_an_interrupted_process_does_not_leave_the_checkpoint_permanently_locked(tmp_path: Path) -> None:
    store = FileFrontierCheckpointStore(_layout(tmp_path))
    with store.lock():
        pass

    # A lock owned by the descriptor is released even though the lock file remains.
    with store.lock():
        assert store.load_state() is None


def test_a_second_holder_is_rejected_while_the_lock_is_held(tmp_path: Path) -> None:
    store = FileFrontierCheckpointStore(_layout(tmp_path))
    other = FileFrontierCheckpointStore(_layout(tmp_path))

    with store.lock():
        with pytest.raises(RuntimeError):
            with other.lock():
                pass


def test_an_exclusive_publish_never_replaces_a_checkpoint_that_already_exists(tmp_path: Path) -> None:
    path = tmp_path / "discovery-seeds.json"

    assert publish_text_exclusive(path, "first") is True
    assert publish_text_exclusive(path, "second") is False
    assert path.read_text() == "first"
    assert [name.name for name in tmp_path.glob("*.tmp")] == []

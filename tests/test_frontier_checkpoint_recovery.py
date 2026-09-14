from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from palgam_ai.domain.collection.frontier import FrontierRun, FrontierState, TopicObservation
from palgam_ai.domain.collection.models import CollectionStatus
from palgam_ai.infrastructure.persistence.atomic_file import publish_text_exclusive
from palgam_ai.infrastructure.persistence.frontier_checkpoint_store import FileFrontierCheckpointStore


def _observation(slug: str) -> TopicObservation:
    return TopicObservation(slug, 0, f"https://www.instagram.com/popular/{slug}/", CollectionStatus.COLLECTED)


def test_a_page_saved_before_a_manifest_failure_is_recovered_on_resume(tmp_path: Path) -> None:
    store = FileFrontierCheckpointStore(tmp_path)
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
    store = FileFrontierCheckpointStore(tmp_path)
    with store.lock():
        store.save_page(_observation("cleaning"), "first body")
        store.save_page(_observation("cleaning"), "second body")

    metadata = json.loads(next((tmp_path / "pages").glob("*.json")).read_text())
    raw = tmp_path / metadata["raw_content_path"]

    assert raw.read_text() == "first body"
    assert metadata["observation"]["slug"] == "cleaning"


def test_metadata_always_describes_the_raw_body_it_points_at(tmp_path: Path) -> None:
    store = FileFrontierCheckpointStore(tmp_path)
    with store.lock():
        # The crash happens between these two: the raw body is on disk with no metadata.
        store.save_page(_observation("cleaning"), "body from the interrupted attempt")

    with store.lock():
        store.save_page(_observation("cleaning"), "body from the retry")

    for metadata_path in (tmp_path / "pages").glob("*.json"):
        metadata = json.loads(metadata_path.read_text())
        raw = tmp_path / metadata["raw_content_path"]
        digest = hashlib.sha256(raw.read_text().encode()).hexdigest()[:16]
        assert raw.is_file()
        assert digest in metadata["raw_content_path"]


def test_an_interrupted_process_does_not_leave_the_checkpoint_permanently_locked(tmp_path: Path) -> None:
    store = FileFrontierCheckpointStore(tmp_path)
    with store.lock():
        pass

    # A lock owned by the descriptor is released even though the lock file remains.
    with store.lock():
        assert store.load_state() is None


def test_a_second_holder_is_rejected_while_the_lock_is_held(tmp_path: Path) -> None:
    store = FileFrontierCheckpointStore(tmp_path)
    other = FileFrontierCheckpointStore(tmp_path)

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

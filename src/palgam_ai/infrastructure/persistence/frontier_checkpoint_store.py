"""Local runtime checkpoints for public topic discovery; data/ is intentionally gitignored."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote

from palgam_ai.domain.collection.frontier import FrontierQueueItem, FrontierRun, FrontierState, TopicObservation
from palgam_ai.domain.collection.models import CollectionStatus
from palgam_ai.infrastructure.collection.instagram_frontier import canonical_slug
from palgam_ai.infrastructure.persistence.atomic_file import publish_text_exclusive, write_text_atomic
from palgam_ai.infrastructure.persistence.run_layout import RunLayout


class FileFrontierCheckpointStore:
    """Atomically save each page before replacing the resumable frontier manifest."""

    def __init__(self, layout: RunLayout) -> None:
        self._layout = layout
        self._manifest_path = layout.frontier_path
        self._lock_path = layout.run_directory / ".frontier.lock"

    @property
    def run_directory(self) -> Path:
        return self._layout.run_directory

    @contextmanager
    def lock(self) -> Iterator[None]:
        """Reject concurrent mutation; the operating system releases this on process exit.

        A lock based on file existence survives a crash and blocks every later resume.
        An advisory lock is owned by the descriptor, so an interrupted run stays resumable.
        """

        self.run_directory.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(self._lock_path, os.O_CREAT | os.O_RDWR)
        try:
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as error:
                raise RuntimeError("frontier checkpoint is already in use") from error
            yield
        finally:
            # The lock file itself carries no state and is left in place; unlinking it
            # would let a second holder acquire a lock on an already-removed file.
            os.close(descriptor)

    def load_state(self) -> FrontierState | None:
        try:
            payload = json.loads(self._manifest_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            return None
        if not isinstance(payload, dict):
            return None
        pending = tuple(
            FrontierQueueItem(item["slug"], int(item["depth"]))
            for item in payload.get("pending", [])
            if isinstance(item, dict) and canonical_slug(item.get("slug")) == item.get("slug")
        )
        observations = tuple(_observation(item) for item in payload.get("observations", []) if isinstance(item, dict))
        state = FrontierState(
            pending, frozenset(payload.get("visited_slugs", [])), tuple(item for item in observations if item)
        )
        return self._reconcile_saved_pages(state)

    def _reconcile_saved_pages(self, state: FrontierState) -> FrontierState:
        """Treat each saved page as a write-ahead record of a request that already ran.

        A run can save a page and then fail before the manifest is replaced. Without this,
        the next run requests the same slug again and its preserved response would be
        pointless work at best and a lost first response at worst.
        """

        directory = self._layout.pages_directory
        if not directory.is_dir():
            return state
        known = {observation.slug for observation in state.observations}
        visited = set(state.visited_slugs)
        recovered: list[TopicObservation] = []
        for metadata_path in sorted(directory.glob("*.json")):
            try:
                payload = json.loads(metadata_path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError):
                continue
            if not isinstance(payload, dict) or not isinstance(payload.get("observation"), dict):
                continue
            observation = _observation(payload["observation"])
            if observation is None or observation.slug in known:
                continue
            known.add(observation.slug)
            visited.add(observation.slug)
            recovered.append(observation)
        if not recovered:
            return state
        return FrontierState(
            tuple(item for item in state.pending if item.slug not in visited),
            frozenset(visited),
            state.observations + tuple(recovered),
        )

    def save_page(self, observation: TopicObservation, raw_content: str | None) -> None:
        """Persist parsed metadata and its raw source separately; never print either body.

        The raw file is named after its own content, so a run that saved a body and then
        failed before publishing metadata cannot leave metadata describing one body while
        the file on disk holds another.
        """

        page_stem = _page_stem(observation.slug)
        metadata_path = self._layout.pages_directory / f"{page_stem}.json"
        raw_path: Path | None = None
        if raw_content is not None:
            digest = hashlib.sha256(raw_content.encode()).hexdigest()[:16]
            raw_path = self._layout.pages_directory / f"{page_stem}-{digest}.txt"
            publish_text_exclusive(raw_path, raw_content)
        payload = {
            "schema": "palgam_ai.instagram_topic_page.v1",
            "saved_at": datetime.now(UTC).isoformat(),
            "observation": _observation_payload(observation),
            "raw_content_path": str(raw_path.relative_to(self.run_directory)) if raw_path is not None else None,
        }
        # Append-only: a repeated request for the same slug never replaces the first response.
        publish_text_exclusive(metadata_path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")

    def save_run(self, run: FrontierRun) -> None:
        payload = {
            "schema": "palgam_ai.instagram_frontier.v1",
            "updated_at": datetime.now(UTC).isoformat(),
            "status": run.status.value,
            "collected_count": run.collected_count,
            "remaining_queue_count": run.remaining_queue_count,
            "pending": [asdict(item) for item in run.state.pending],
            "visited_slugs": sorted(run.state.visited_slugs),
            "observations": [_observation_payload(item) for item in run.state.observations],
        }
        _write_json_atomic(self._manifest_path, payload)


def _observation_payload(observation: TopicObservation) -> dict[str, object]:
    payload = asdict(observation)
    payload["status"] = observation.status.value
    return payload


def _observation(value: dict[str, object]) -> TopicObservation | None:
    try:
        slug = canonical_slug(value.get("slug"))
        if not slug:
            return None
        return TopicObservation(
            slug=slug,
            depth=max(0, int(value["depth"])),
            requested_url=str(value["requested_url"]),
            status=CollectionStatus(str(value["status"])),
            title=_optional_text(value.get("title")),
            display_summary=_optional_text(value.get("display_summary")),
            post_codes=tuple(str(item) for item in value.get("post_codes", []) if isinstance(item, str)),
            adjacent_slugs=tuple(
                candidate for item in value.get("adjacent_slugs", []) if (candidate := canonical_slug(item))
            ),
            content_sha256=_optional_text(value.get("content_sha256")),
            error_category=_optional_text(value.get("error_category")),
        )
    except (KeyError, TypeError, ValueError):
        return None


def _optional_text(value: object) -> str | None:
    return value if isinstance(value, str) else None


def _page_stem(slug: str) -> str:
    safe_slug = quote(slug, safe="-._~")[:160]
    digest = hashlib.sha256(slug.encode()).hexdigest()[:12]
    return f"topic-{safe_slug}-{digest}"


def _write_json_atomic(path: Path, payload: object) -> None:
    write_text_atomic(path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")

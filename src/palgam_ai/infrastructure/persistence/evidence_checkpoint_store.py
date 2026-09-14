"""Append-only local storage for engine-collected search and original evidence."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from palgam_ai.infrastructure.collection.insane_search_evidence import EvidenceFetch
from palgam_ai.infrastructure.persistence.run_layout import RunLayout


class FileEvidenceCheckpointStore:
    """Save one untrusted engine response as a raw text file plus immutable metadata."""

    def __init__(self, layout: RunLayout) -> None:
        self._layout = layout

    @property
    def run_directory(self) -> Path:
        return self._layout.run_directory

    def save_if_absent(self, kind: str, fetch: EvidenceFetch, *, context: dict[str, str]) -> Path:
        directory = self._layout.evidence_kind_directory(kind)
        digest = hashlib.sha256(fetch.requested_url.encode()).hexdigest()[:24]
        metadata_path = directory / f"{digest}.json"
        if metadata_path.exists():
            return metadata_path
        raw_path = directory / f"{digest}.txt"
        if fetch.text is not None:
            _write_text_atomic(raw_path, fetch.text)
        fetch_metadata = asdict(fetch)
        fetch_metadata.pop("text")
        fetch_metadata["status"] = fetch.status.value
        payload = {
            "schema": "palgam_ai.engine_evidence.v1",
            "kind": kind,
            "saved_at": datetime.now(UTC).isoformat(),
            "context": dict(context),
            "fetch": fetch_metadata,
            "raw_content_path": str(raw_path.relative_to(self.run_directory)) if fetch.text is not None else None,
        }
        _write_text_atomic(metadata_path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
        return metadata_path


def _write_text_atomic(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(value)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_path, path)
    finally:
        temporary_path.unlink(missing_ok=True)

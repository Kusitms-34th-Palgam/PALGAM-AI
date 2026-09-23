"""Append-only local storage for engine-collected search and original evidence."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from palgam_ai.infrastructure.collection.insane_search_evidence import EvidenceFetch
from palgam_ai.infrastructure.persistence.atomic_file import publish_text_exclusive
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
        identity = json.dumps(
            {"url": fetch.requested_url, "context": context if kind == "original" else {}},
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        digest = hashlib.sha256(identity.encode()).hexdigest()[:24]
        metadata_path = directory / f"{digest}.json"
        if metadata_path.exists():
            if kind == "original":
                existing = json.loads(metadata_path.read_text(encoding="utf-8"))
                if existing.get("fetch", {}).get("content_sha256") != fetch.content_sha256:
                    raise ValueError("original checkpoint content changed for an existing context")
            return metadata_path
        raw_hash = hashlib.sha256(fetch.text.encode()).hexdigest()[:24] if fetch.text is not None else digest
        raw_path = directory / f"{digest}-{raw_hash}.txt"
        if fetch.text is not None:
            publish_text_exclusive(raw_path, fetch.text)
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
        # A concurrent writer may publish first; the first checkpoint is never replaced.
        publish_text_exclusive(metadata_path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
        return metadata_path

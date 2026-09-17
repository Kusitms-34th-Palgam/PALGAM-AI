"""Append-only local provenance records; the BE adapter owns operational DB storage."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from palgam_ai.domain.trend.interest import ObservationProvenance
from palgam_ai.infrastructure.persistence.atomic_file import publish_text_exclusive
from palgam_ai.infrastructure.persistence.run_layout import RunLayout


class FileObservationHistoryStore:
    """Persist immutable metadata without copying raw source text into Git or metadata."""

    def __init__(self, layout: RunLayout) -> None:
        self._layout = layout

    def save_if_absent(self, record: ObservationProvenance) -> Path:
        """Publish a record exactly once, preserving an existing equivalent observation."""

        path = self._layout.observation_history_directory / f"{record.idempotency_key}.json"
        payload = asdict(record)
        payload["schema"] = "palgam_ai.observation_provenance.v1"
        payload["idempotency_key"] = record.idempotency_key
        publish_text_exclusive(path, json.dumps(payload, ensure_ascii=False, default=str, indent=2) + "\n")
        return path

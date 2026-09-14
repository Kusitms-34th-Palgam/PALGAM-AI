"""Append-only local checkpoint for a reviewed discovery-seed extraction."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from palgam_ai.domain.analysis.discovery import DiscoverySeed
from palgam_ai.infrastructure.persistence.run_layout import RunLayout


class FileDiscoverySeedStore:
    """Persist seeds and the reason the run cannot progress to a score."""

    def __init__(self, layout: RunLayout) -> None:
        self._path = layout.discovery_seeds_path

    def save_if_absent(self, seeds: tuple[DiscoverySeed, ...], *, outcome: str, detail: str) -> Path:
        """Create one immutable manifest; reruns must use a fresh run directory."""

        if self._path.exists():
            return self._path
        payload = {
            "schema": "palgam_ai.discovery_seed_run.v1",
            "saved_at": datetime.now(UTC).isoformat(),
            "outcome": outcome,
            "detail": detail,
            "seeds": [asdict(seed) for seed in seeds],
        }
        _write_text_atomic(self._path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
        return self._path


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

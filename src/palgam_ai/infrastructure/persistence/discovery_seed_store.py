"""Append-only local checkpoint for a reviewed discovery-seed extraction."""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from palgam_ai.domain.analysis.discovery import DiscoverySeed
from palgam_ai.infrastructure.persistence.atomic_file import publish_text_exclusive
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
        # A concurrent writer may publish first; its manifest is the one that stands.
        publish_text_exclusive(self._path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
        return self._path

"""Filesystem contract for one preserved run; no database, HTTP, or analysis dependency."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

EVIDENCE_KINDS: tuple[str, ...] = ("search", "original")

_RUN_ID_PATTERN = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_RUN_DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")


class RunLayoutError(ValueError):
    """A run date or ID that would escape, shadow, or hide the preserved layout."""


def _contract_date(directory_name: str) -> date:
    """Accept only the exact YYYY-MM-DD form used by the layout.

    `date.fromisoformat` also accepts compact and ISO week forms, so `20260913` and
    `2026-W37-1` would resolve to a directory other than the one that was read.
    """

    if not _RUN_DATE_PATTERN.fullmatch(directory_name):
        raise RunLayoutError("run date directory must be exactly YYYY-MM-DD")
    try:
        return date.fromisoformat(directory_name)
    except ValueError as error:
        raise RunLayoutError("run date directory must be a real calendar date") from error


@dataclass(frozen=True, slots=True)
class RunLayout:
    """Resolve every preserved path for one run so callers never build these strings."""

    root: Path
    run_date: date
    run_id: str

    def __post_init__(self) -> None:
        if type(self.run_date) is not date:
            raise RunLayoutError("run date must be a plain date so the directory carries no time component")
        if not _RUN_ID_PATTERN.fullmatch(self.run_id):
            raise RunLayoutError("run ID must be lowercase alphanumeric segments joined by single dashes")

    @property
    def run_directory(self) -> Path:
        """One immutable run; a rerun uses its own ID and never overwrites this directory."""

        return self.root / self.run_date.isoformat() / self.run_id

    @property
    def frontier_path(self) -> Path:
        return self.run_directory / "frontier.json"

    @property
    def discovery_seeds_path(self) -> Path:
        return self.run_directory / "discovery-seeds.json"

    @property
    def observation_history_directory(self) -> Path:
        """Cross-run immutable metadata records linked to run-local preserved raw files."""

        return self.root / "observation-history"

    @property
    def topic_gate_reports_directory(self) -> Path:
        """Local review reports for model-assisted topic classification."""

        return self.run_directory / "topic-gate-reports"

    @property
    def pages_directory(self) -> Path:
        """Preserved topic page bodies reached during frontier expansion."""

        return self.run_directory / "pages"

    @property
    def frontier_lock_path(self) -> Path:
        """Advisory lock guarding one run's frontier checkpoint."""

        return self.run_directory / ".frontier.lock"

    def evidence_kind_directory(self, kind: str) -> Path:
        """Keep search responses and original documents separable after the run ends.

        The kind directory sits directly under the run so that `raw_content_path` values
        already written into preserved manifests stay resolvable after a layout move.
        """

        if kind not in EVIDENCE_KINDS:
            raise RunLayoutError(f"evidence kind must be one of {', '.join(EVIDENCE_KINDS)}")
        return self.run_directory / kind

    @classmethod
    def parse(cls, run_directory: Path) -> RunLayout:
        """Read a layout back from a path so imports do not re-derive the date and ID."""

        parent = run_directory.parent
        return cls(parent.parent, _contract_date(parent.name), run_directory.name)


def discover_runs(root: Path) -> tuple[RunLayout, ...]:
    """List preserved runs oldest first; directories outside the contract are skipped."""

    if not root.is_dir():
        return ()
    layouts: list[RunLayout] = []
    for date_directory in sorted(entry for entry in root.iterdir() if entry.is_dir()):
        try:
            run_date = _contract_date(date_directory.name)
        except RunLayoutError:
            continue
        for run_directory in sorted(entry for entry in date_directory.iterdir() if entry.is_dir()):
            try:
                layouts.append(RunLayout(root, run_date, run_directory.name))
            except RunLayoutError:
                continue
    return tuple(layouts)

"""Atomic and exclusive file publication shared by the append-only checkpoint stores."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path


def write_text_atomic(path: Path, value: str) -> None:
    """Replace the file in one step so a reader never observes a partial write."""

    _publish(path, value, exclusive=False)


def publish_text_exclusive(path: Path, value: str) -> bool:
    """Create the file only when it is absent; return False when another writer won.

    Two processes can both observe that an append-only checkpoint is missing. Linking the
    temporary file into place lets the filesystem decide which writer publishes, so a
    checkpoint that already exists is never replaced.
    """

    return _publish(path, value, exclusive=True)


def _publish(path: Path, value: str, *, exclusive: bool) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(value)
            handle.flush()
            os.fsync(handle.fileno())
        if not exclusive:
            os.replace(temporary_path, path)
            return True
        try:
            os.link(temporary_path, path)
        except FileExistsError:
            return False
        return True
    finally:
        temporary_path.unlink(missing_ok=True)

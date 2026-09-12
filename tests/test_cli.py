from __future__ import annotations

import pytest

from palgam_ai import cli


def test_cli_accepts_known_batch_command(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.argv", ["palgam-ai", "collect"])

    cli.main()

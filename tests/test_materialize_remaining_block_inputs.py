from __future__ import annotations

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "scripts" / "materialize_remaining_block_inputs.py"
SPEC = importlib.util.spec_from_file_location("materialize_remaining_block_inputs", SCRIPT)
assert SPEC and SPEC.loader
materialize = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(materialize)


def test_percentile_scores_use_midpoint_ranks_and_share_ties() -> None:
    scores = materialize._percentile_scores(
        {"low": 1.0, "tie_a": 2.0, "tie_b": 2.0, "high": 4.0}
    )

    assert scores == {"low": 12.5, "tie_a": 50.0, "tie_b": 50.0, "high": 87.5}

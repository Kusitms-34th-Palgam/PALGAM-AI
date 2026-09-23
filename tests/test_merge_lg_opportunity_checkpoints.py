from __future__ import annotations

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "scripts" / "merge_lg_opportunity_checkpoints.py"
SPEC = importlib.util.spec_from_file_location("merge_lg_opportunity_checkpoints", SCRIPT)
assert SPEC and SPEC.loader
merge_script = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(merge_script)


def page(*, status: str, retrieved_at: str) -> dict:
    return {
        "candidate_id": "roborock-saros-z70",
        "company_key": "lg",
        "collection_status": status,
        "retrieved_at": retrieved_at,
    }


def test_merge_prefers_retry_success_without_deleting_original_checkpoint() -> None:
    result = merge_script.merge_checkpoints(
        [
            {"pages": [page(status="failed", retrieved_at="2026-09-21T00:00:00+00:00")]},
            {"pages": [page(status="collected", retrieved_at="2026-09-21T01:00:00+00:00")]},
        ]
    )

    assert result["pages"] == [page(status="collected", retrieved_at="2026-09-21T01:00:00+00:00")]

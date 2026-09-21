from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from freeze_instagram_topic_cohort import build_manifest


def test_build_manifest_freezes_only_explicit_collected_topic_rules(tmp_path: Path) -> None:
    frontier = tmp_path / "frontier.json"
    source = {
        "observations": [
            {
                "slug": "washing-machine-drum-cleaning-powder",
                "status": "collected",
                "requested_url": "https://www.instagram.com/popular/washing-machine-drum-cleaning-powder/",
                "content_sha256": "a" * 64,
            },
            {
                "slug": "unreviewed-adjacent-topic",
                "status": "collected",
                "requested_url": "https://www.instagram.com/popular/unreviewed-adjacent-topic/",
                "content_sha256": "b" * 64,
            },
            {
                "slug": "how-to-clean-mold-in-shower",
                "status": "failed",
                "requested_url": "https://www.instagram.com/popular/how-to-clean-mold-in-shower/",
            },
        ]
    }
    frontier.write_text(json.dumps(source), encoding="utf-8")

    manifest = build_manifest(frontier)

    assert manifest["candidate_count"] == 1
    assert manifest["cohort_status"] == "CATEGORY_HYPOTHESES_ONLY"
    assert manifest["source_frontier_sha256"] == hashlib.sha256(frontier.read_bytes()).hexdigest()
    assert manifest["candidates"] == [
        {
            "candidate_id": "topic:washing-machine-drum-cleaning-powder",
            "identity_level": "category",
            "scoring_eligible": True,
            "household_task": "세탁조 세척",
            "category": "세탁기 통세척·세척제",
            "frontier_observation": {
                "slug": "washing-machine-drum-cleaning-powder",
                "url": "https://www.instagram.com/popular/washing-machine-drum-cleaning-powder/",
                "content_sha256": "a" * 64,
                "collected_status": "collected",
            },
        }
    ]

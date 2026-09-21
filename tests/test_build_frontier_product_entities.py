from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from build_frontier_product_entities import build_entities


def test_build_entities_preserves_discovery_lineage_and_identity_aliases(tmp_path: Path) -> None:
    cohort = tmp_path / "frozen-product-cohort.json"
    cohort.write_text(
        json.dumps(
            {
                "schema": "palgam_ai.frozen_instagram_product_cohort.v1",
                "candidates": [
                    {
                        "candidate_id": "ikea besta",
                        "evidence_collection_eligible": True,
                        "brand": "IKEA",
                        "product_or_model": "BESTÅ",
                        "household_tasks": ["수납"],
                        "discovery_mentions": [
                            {"topic_url": "https://example.test/topic", "independence": "unknown_same_platform"}
                        ],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    payload = build_entities(cohort)

    assert payload["entity_count"] == 1
    entity = payload["entities"][0]
    assert entity["id"] == "ikea besta"
    assert entity["title"] == "IKEA BESTÅ"
    assert entity["brand"] == "IKEA"
    assert entity["product_or_model"] == "BESTÅ"
    assert entity["household_tasks"] == ["수납"]
    assert entity["identity_groups"] == [["IKEA", "ikea"], ["BESTÅ", "besta"]]
    assert entity["scoring_eligible"] is True
    assert entity["discovery_mentions"][0]["independence"] == "unknown_same_platform"

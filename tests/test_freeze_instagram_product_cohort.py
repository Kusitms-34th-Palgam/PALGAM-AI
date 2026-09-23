from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from freeze_instagram_product_cohort import build_manifest


def test_build_manifest_merges_equivalent_models_and_excludes_generic_model_names(tmp_path: Path) -> None:
    first = tmp_path / "first" / "frontier.json"
    second = tmp_path / "second" / "frontier.json"
    first.parent.mkdir()
    second.parent.mkdir()
    first.write_text(
        json.dumps(
            {
                "observations": [
                    _observation("ikea-besta", "IKEA BESTÅ storage cabinet for small homes."),
                    _observation("stratasys-3d", "Stratasys 3D printer for home making."),
                ]
            }
        ),
        encoding="utf-8",
    )
    second.write_text(
        json.dumps(
            {
                "observations": [
                    _observation("ikea-besta-white", "IKEA BESTA storage cabinet organization."),
                    _observation("roborock-saros-z70", "Roborock Saros Z70 robot vacuum cleans floors."),
                ]
            }
        ),
        encoding="utf-8",
    )

    manifest = build_manifest((first, second))

    assert manifest["candidate_count"] == 2
    assert manifest["cohort_status"] == "PRODUCT_MODELS_DISCOVERY_ONLY"
    assert [candidate["candidate_id"] for candidate in manifest["candidates"]] == [
        "ikea besta",
        "roborock saros z70",
    ]
    ikea = manifest["candidates"][0]
    assert ikea["brand"] == "IKEA"
    assert ikea["product_or_model"] == "BESTÅ"
    assert len(ikea["discovery_mentions"]) == 2
    assert ikea["discovery_mentions"][0]["independence"] == "unknown_same_platform"
    assert len(manifest["source_frontiers"]) == 2


def _observation(slug: str, summary: str) -> dict[str, object]:
    return {
        "slug": slug,
        "depth": 1,
        "requested_url": f"https://www.instagram.com/popular/{slug}/",
        "status": "collected",
        "display_summary": summary,
        "content_sha256": f"hash-{slug}",
    }

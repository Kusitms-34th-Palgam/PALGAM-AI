"""Freeze reviewable category candidates from one immutable Instagram frontier run."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

# These are category-level hypotheses, not inferred products or models.  Each item
# is deliberately explicit so an adjacent-topic string alone can never create a
# scoreable candidate.
TOPIC_RULES = (
    ("washing-machine-drum-cleaning-powder", "세탁조 세척", "세탁기 통세척·세척제"),
    ("how-to-clean-mold-in-shower", "욕실 곰팡이 청소", "욕실 곰팡이 청소"),
    ("sunbelt-rentals-tile-cleaning-machines", "타일 청소", "타일 청소 장비"),
    ("teen-bedroom-storage-solutions", "작은 침실 수납", "침실 수납"),
    ("potato-and-onion-storage", "식재료 보관", "식재료 보관"),
    ("garage-storage-ideas-for-small-spaces", "협소 공간 수납", "협소 공간 수납"),
    ("ikea-hallway-storage-ideas", "현관 수납", "현관 수납"),
    ("amazon-bathroom-storage-solutions", "욕실 수납", "욕실 수납"),
    ("kitchen-gadgets-for-vegetable-prep", "채소 손질·조리 준비", "채소 손질 가전"),
    ("cleaning-supplies-near-me", "일상 청소", "청소 용품"),
    ("aesthetic-gadgets", "가정용 보조 기기", "생활 보조 기기"),
)


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_manifest(frontier_path: Path) -> dict[str, object]:
    payload = json.loads(frontier_path.read_text(encoding="utf-8"))
    observations = {
        item["slug"]: item
        for item in payload.get("observations", [])
        if isinstance(item, dict) and item.get("status") == "collected"
    }
    candidates = []
    for slug, household_task, category in TOPIC_RULES:
        observation = observations.get(slug)
        if observation is None:
            continue
        candidates.append(
            {
                "candidate_id": f"topic:{slug}",
                "identity_level": "category",
                "scoring_eligible": True,
                "household_task": household_task,
                "category": category,
                "frontier_observation": {
                    "slug": slug,
                    "url": observation["requested_url"],
                    "content_sha256": observation.get("content_sha256"),
                    "collected_status": observation["status"],
                },
            }
        )
    return {
        "schema": "palgam_ai.frozen_instagram_topic_cohort.v1",
        "created_at": datetime.now(UTC).isoformat(),
        "source_frontier": str(frontier_path),
        "source_frontier_sha256": _digest(frontier_path),
        "cohort_status": "CATEGORY_HYPOTHESES_ONLY",
        "detail": (
            "Instagram topic observations are same-platform discovery signals. "
            "They are not independent demand, market, or product evidence."
        ),
        "candidate_count": len(candidates),
        "candidates": candidates,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("--output-name", default="frozen-topic-cohort.json")
    args = parser.parse_args()

    frontier = args.run / "frontier.json"
    output = args.run / args.output_name
    if output.exists():
        print(output)
        return 0
    manifest = build_manifest(frontier)
    output.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

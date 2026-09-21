"""Build a set of reviewed LG opportunity records from one merged checkpoint."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
from build_lg_opportunity_review import build_review


def build_review_batch(checkpoint: dict[str, Any], plan: dict[str, Any]) -> dict[str, Any]:
    reviews = plan.get("reviews")
    if not isinstance(reviews, list):
        raise ValueError("review batch plan requires reviews")
    return {
        "schema": "palgam_ai.lg_opportunity_review_batch.v1",
        "review_version": plan.get("review_version"),
        "reviews": [build_review(checkpoint, _expand_review(plan, review)) for review in reviews],
    }


def _expand_review(plan: dict[str, Any], review: Any) -> dict[str, Any]:
    if not isinstance(review, dict):
        raise ValueError("review must be an object")
    if isinstance(review.get("verdicts"), list):
        return review
    profiles = plan.get("review_profiles")
    profile_name = review.get("review_profile")
    profile = profiles.get(profile_name) if isinstance(profiles, dict) else None
    if not isinstance(profile, dict):
        raise ValueError("review requires verdicts or a known review_profile")
    matches = profile.get("capability_matches")
    comparators = profile.get("expected_competitor_keys")
    if not isinstance(matches, dict) or not isinstance(comparators, list):
        raise ValueError("review profile requires comparator keys and capability matches")
    if set(matches) != {"lg", *comparators}:
        raise ValueError("review profile matches must cover LG and each fixed comparator exactly once")
    return {
        "candidate_id": review.get("candidate_id"),
        "expected_competitor_keys": comparators,
        "scope_status": review.get("scope_status", "IN_SCOPE"),
        "verdicts": [
            {"company_key": company_key, "status": "CONFIRMED", "capability_match": match, "quote": None}
            for company_key, match in matches.items()
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite existing review batch: {args.output}")
    output = build_review_batch(
        json.loads(args.checkpoint.read_text(encoding="utf-8")),
        json.loads(args.plan.read_text(encoding="utf-8")),
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"reviews": len(output["reviews"]), "output": str(args.output)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

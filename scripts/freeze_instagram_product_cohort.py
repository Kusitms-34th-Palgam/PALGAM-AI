"""Freeze identifiable product/model discovery candidates from frontier snapshots."""

from __future__ import annotations

import argparse
import hashlib
import json
import unicodedata
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from palgam_ai.domain.collection.frontier import TopicObservation
from palgam_ai.domain.collection.models import CollectionStatus
from palgam_ai.infrastructure.collection.candidate_extractor import extract_candidates
from palgam_ai.infrastructure.persistence.frontier_checkpoint_store import _observation

GENERIC_MODEL_NAMES = frozenset({"3d"})


def build_manifest(frontiers: tuple[Path, ...]) -> dict[str, object]:
    """Build a reviewable, immutable snapshot from one or more frontier manifests."""

    observations_by_frontier = tuple((path, _collected_observations(path)) for path in frontiers)
    candidates: dict[str, dict[str, object]] = {}
    for _, observations in observations_by_frontier:
        for candidate in extract_candidates(observations):
            if _is_generic_model_name(candidate.product_or_model):
                continue
            identity = _identity(candidate.brand, candidate.product_or_model)
            entry = candidates.setdefault(
                identity,
                {
                    "candidate_id": identity,
                    "brand": candidate.brand,
                    "product_or_model": candidate.product_or_model,
                    "household_tasks": set(),
                    "discovery_mentions": [],
                },
            )
            entry["household_tasks"].update(candidate.household_tasks)  # type: ignore[union-attr]
            entry["discovery_mentions"].extend(asdict(mention) for mention in candidate.mentions)  # type: ignore[union-attr]

    frozen_candidates = [
        {
            "candidate_id": entry["candidate_id"],
            "identity_level": "product_model",
            "evidence_collection_eligible": True,
            "brand": entry["brand"],
            "product_or_model": entry["product_or_model"],
            "household_tasks": sorted(entry["household_tasks"]),
            "discovery_mentions": sorted(
                entry["discovery_mentions"],
                key=lambda mention: (mention["topic_url"], mention["observation_sha256"] or ""),
            ),
        }
        for _, entry in sorted(candidates.items())
    ]
    return {
        "schema": "palgam_ai.frozen_instagram_product_cohort.v1",
        "created_at": datetime.now(UTC).isoformat(),
        "cohort_status": "PRODUCT_MODELS_DISCOVERY_ONLY",
        "detail": (
            "Product/model identity was extracted from Instagram topic observations. "
            "These candidates require independent corroborating evidence before scoring."
        ),
        "source_frontiers": [
            {"path": str(path), "sha256": _digest(path), "observation_count": len(observations)}
            for path, observations in observations_by_frontier
        ],
        "candidate_count": len(frozen_candidates),
        "candidates": frozen_candidates,
    }


def _collected_observations(frontier: Path) -> tuple[TopicObservation, ...]:
    payload = json.loads(frontier.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        return ()
    return tuple(
        observation
        for item in payload.get("observations", [])
        if isinstance(item, dict)
        and (observation := _observation(item)) is not None
        and observation.status is CollectionStatus.COLLECTED
    )


def _identity(brand: str, product_or_model: str) -> str:
    normalized = unicodedata.normalize("NFKD", f"{brand} {product_or_model}").casefold()
    return " ".join("".join(char for char in normalized if not unicodedata.combining(char)).split())


def _is_generic_model_name(value: str) -> bool:
    return _identity("", value) in GENERIC_MODEL_NAMES


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("runs", nargs="+", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    frontiers = tuple(run / "frontier.json" for run in args.runs)
    output = args.output or args.runs[0] / "frozen-product-cohort.json"
    if output.exists():
        print(output)
        return 0
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(build_manifest(frontiers), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

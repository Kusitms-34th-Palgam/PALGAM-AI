"""Convert a frozen discovery cohort into #31 evidence-collection entities."""

from __future__ import annotations

import argparse
import hashlib
import json
import unicodedata
from datetime import UTC, datetime
from pathlib import Path


def build_entities(cohort_path: Path) -> dict[str, object]:
    """Preserve discovery lineage while making product identity explicit for evidence checks."""

    cohort = json.loads(cohort_path.read_text(encoding="utf-8"))
    if not isinstance(cohort, dict):
        raise ValueError("frozen cohort must be a JSON object")
    candidates = cohort.get("candidates")
    if not isinstance(candidates, list):
        raise ValueError("frozen cohort must contain candidates")

    entities = []
    for candidate in candidates:
        if not isinstance(candidate, dict) or not candidate.get("evidence_collection_eligible"):
            continue
        brand = _required_text(candidate, "brand")
        product = _required_text(candidate, "product_or_model")
        candidate_id = _required_text(candidate, "candidate_id")
        tasks = tuple(item for item in candidate.get("household_tasks", []) if isinstance(item, str))
        product_aliases = _aliases(product)
        entities.append(
            {
                "id": candidate_id,
                "title": f"{brand} {product}",
                "brand": brand,
                "product_or_model": product,
                "category": " / ".join(tasks),
                "household_tasks": list(tasks),
                "identity_level": "product",
                "scoring_eligible": True,
                "exclusion_reason": None,
                "query_base": f"{brand} {product}",
                "identity_groups": [_aliases(brand), product_aliases],
                "identity_alias_groups": [_aliases(brand), product_aliases],
                "quote_groups": [_aliases(brand), product_aliases],
                "interested_tokens": [brand.casefold()],
                "discovery_mentions": candidate.get("discovery_mentions", []),
            }
        )

    return {
        "schema": "palgam_ai.frontier_product_entities.v1",
        "generated_at": datetime.now(UTC).isoformat(),
        "source_cohort": str(cohort_path),
        "source_cohort_sha256": hashlib.sha256(cohort_path.read_bytes()).hexdigest(),
        "entity_count": len(entities),
        "note": (
            "Discovery mentions are same-platform signals only. Scoring requires separately collected, "
            "candidate-identified original evidence."
        ),
        "entities": entities,
    }


def _aliases(value: str) -> list[str]:
    ascii_equivalent = "".join(
        character
        for character in unicodedata.normalize("NFKD", value)
        if not unicodedata.combining(character)
    )
    return list(dict.fromkeys((value, ascii_equivalent.casefold())))


def _required_text(candidate: dict[str, object], key: str) -> str:
    value = candidate.get(key)
    if not isinstance(value, str) or not value:
        raise ValueError(f"candidate is missing {key}")
    return value


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("cohort", type=Path)
    parser.add_argument("run", type=Path)
    args = parser.parse_args()

    output = args.run / "entities.json"
    if output.exists():
        print(output)
        return 0
    args.run.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(build_entities(args.cohort), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

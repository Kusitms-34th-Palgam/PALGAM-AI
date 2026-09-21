"""Collect LG/competitor official pages into a provenance-first checkpoint.

The input plan names the fixed company set and already-approved official URLs.
This script does not infer a capability match from a search snippet or a page
fetch: that verdict is recorded later as a reviewed observation.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from palgam_ai.infrastructure.collection.insane_search_evidence import InsaneSearchEvidenceCollector

REQUIRED_SOURCE_FIELDS = frozenset(
    {
        "candidate_id",
        "capability_taxonomy",
        "company_key",
        "kind",
        "name",
        "source_role",
        "url",
    }
)


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _load_engine(engine_root: Path):
    sys.path.insert(0, str(engine_root))
    from engine import fetch  # noqa: PLC0415

    return fetch


def expand_sources(plan: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Expand an explicit profile registry without hiding any approved URL."""

    sources = plan.get("sources")
    if isinstance(sources, list):
        return [dict(source) for source in sources]

    profiles = plan.get("source_profiles")
    candidates = plan.get("candidates")
    if not isinstance(profiles, Mapping) or not isinstance(candidates, list):
        raise ValueError("plan requires sources or source_profiles with candidates")
    expanded: list[dict[str, Any]] = []
    for candidate in candidates:
        if not isinstance(candidate, Mapping):
            raise ValueError("candidate must be an object")
        candidate_id = candidate.get("candidate_id")
        capability = candidate.get("capability_taxonomy")
        profile_name = candidate.get("source_profile")
        candidate_source = candidate.get("candidate_source")
        profile = profiles.get(profile_name)
        if not isinstance(candidate_id, str) or not isinstance(capability, str):
            raise ValueError("candidate requires candidate_id and capability_taxonomy")
        if not isinstance(profile, list) or not isinstance(candidate_source, Mapping):
            raise ValueError("candidate requires a known source_profile and candidate_source")
        static_keys = {source.get("company_key") for source in profile if isinstance(source, Mapping)}
        if candidate_source.get("company_key") in static_keys:
            raise ValueError("candidate source company must not duplicate a profile comparator")
        for source in [*profile, candidate_source]:
            if not isinstance(source, Mapping):
                raise ValueError("profile source must be an object")
            expanded.append(
                {
                    "candidate_id": candidate_id,
                    "capability_taxonomy": capability,
                    **dict(source),
                }
            )
    return expanded


def collect_checkpoint(plan: dict[str, Any], collector: InsaneSearchEvidenceCollector) -> dict[str, Any]:
    """Return append-only page provenance for every source in an LG evidence plan."""

    review_version = plan.get("review_version")
    sources = expand_sources(plan)
    if not isinstance(review_version, str) or not review_version:
        raise ValueError("plan requires a non-empty review_version")

    pages = []
    for source in sources:
        missing = sorted(REQUIRED_SOURCE_FIELDS - set(source))
        if missing:
            raise ValueError(f"source is missing required fields: {', '.join(missing)}")
        outcome = collector.collect_original(str(source["url"]))
        pages.append(
            {
                **{field: source[field] for field in REQUIRED_SOURCE_FIELDS},
                "requested_url": outcome.requested_url,
                "collection_status": outcome.status.value,
                "retrieved_at": _now(),
                "document_sha256": outcome.content_sha256,
                "content": outcome.text,
                "engine_stop_reason": outcome.engine_stop_reason,
                "error_category": outcome.error_category,
                "review_version": review_version,
            }
        )
    return {
        "schema": "palgam_ai.lg_opportunity_collection_checkpoint.v1",
        "review_version": review_version,
        "pages": pages,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--engine-root", type=Path, default=Path.home() / ".codex" / "skills" / "insane-search"
    )
    parser.add_argument("--candidate-id", action="append", default=[])
    args = parser.parse_args()

    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    if args.candidate_id:
        wanted = set(args.candidate_id)
        sources = [row for row in expand_sources(plan) if row["candidate_id"] in wanted]
        if not sources:
            raise ValueError("no sources matched --candidate-id")
        plan = {**plan, "sources": sources}
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite existing checkpoint: {args.output}")
    checkpoint = collect_checkpoint(plan, InsaneSearchEvidenceCollector(_load_engine(args.engine_root)))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(checkpoint, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"pages": len(checkpoint["pages"]), "output": str(args.output)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

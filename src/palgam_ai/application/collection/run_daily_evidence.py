"""Collect bounded corroboration for explicitly reviewed daily discovery candidates."""

from __future__ import annotations

import hashlib
import json
import unicodedata
from collections.abc import Callable, Sequence
from datetime import date
from pathlib import Path
from typing import Any

from palgam_ai.application.collection.collect_candidate_evidence import collect_candidate_evidence
from palgam_ai.application.collection.plan_axis_queries import plan_axis_queries
from palgam_ai.domain.analysis.candidates import CandidateEntity, CandidateMention
from palgam_ai.infrastructure.collection.insane_search_evidence import InsaneSearchEvidenceCollector
from palgam_ai.infrastructure.persistence.atomic_file import publish_text_exclusive
from palgam_ai.infrastructure.persistence.daily_lock import daily_lock
from palgam_ai.infrastructure.persistence.evidence_checkpoint_store import FileEvidenceCheckpointStore
from palgam_ai.infrastructure.persistence.run_layout import RunLayout


def _aliases(value: str) -> list[str]:
    normalized = "".join(
        character for character in unicodedata.normalize("NFKD", value) if not unicodedata.combining(character)
    )
    return list(dict.fromkeys((value, normalized.casefold())))


def collect_daily_evidence(
    root: Path,
    run_date: date,
    reviewed_manifest: Path,
    fetch: Any,
    *,
    query_budget: int = 50,
    resolve: Callable[[str], Sequence[str]] | None = None,
) -> dict[str, object]:
    """Select reviewed identities, preserve source hashes, then collect by fair query plan.

    On partial network failure, the checkpoint remains available but no score or
    approved result is synthesized. The explicit selection cannot be inferred from
    discovery mentions alone.
    """

    if not 1 <= query_budget <= 100:
        raise ValueError("query budget must be between 1 and 100")
    frontier = RunLayout(root, run_date, "daily-instagram-frontier").run_directory / "daily-discovery.json"
    source = json.loads(frontier.read_text(encoding="utf-8"))
    if source.get("schema") != "palgam_ai.daily_discovery.v1" or source.get("status") != "discovery_only":
        raise ValueError("completed daily discovery is required")
    reviewed = json.loads(reviewed_manifest.read_text(encoding="utf-8"))
    ids = reviewed.get("candidate_ids")
    if (
        reviewed.get("schema") != "palgam_ai.daily_candidate_selection.v1"
        or not isinstance(ids, list)
        or not ids
        or any(not isinstance(value, str) or not value for value in ids)
        or len(set(ids)) != len(ids)
        or not isinstance(source.get("candidate_ids"), list)
        or not isinstance(source.get("candidates"), list)
        or set(ids) - set(source["candidate_ids"])
        or reviewed.get("discovery_sha256") != hashlib.sha256(frontier.read_bytes()).hexdigest()
    ):
        raise ValueError("an explicit nonempty subset of discovered candidate IDs is required")
    if any(
        not isinstance(item, dict) or not isinstance(item.get("candidate_id"), str)
        for item in source["candidates"]
    ):
        raise ValueError("daily discovery candidate identities are invalid")
    by_id = {item["candidate_id"]: item for item in source["candidates"]}
    if len(by_id) != len(source["candidates"]):
        raise ValueError("daily discovery candidate identities are duplicated")
    if set(ids) - set(by_id):
        raise ValueError("selected candidate identity is missing from discovery")
    if any(
        not isinstance(by_id[candidate_id].get(field), str) or not by_id[candidate_id][field].strip()
        for candidate_id in ids
        for field in ("brand", "product_or_model")
    ):
        raise ValueError("selected candidate must have an identifiable product and brand")
    candidates = tuple(
        CandidateEntity(
            candidate_id,
            by_id[candidate_id]["brand"],
            by_id[candidate_id]["product_or_model"],
            tuple(by_id[candidate_id]["household_tasks"]),
            tuple(CandidateMention(**mention) for mention in by_id[candidate_id]["discovery_mentions"]),
        )
        for candidate_id in sorted(ids)
    )
    layout = RunLayout(root, run_date, "daily-candidate-evidence")
    plan = plan_axis_queries(candidates, budget=query_budget)
    with daily_lock(layout.run_directory):
        entities_path = layout.run_directory / "entities.json"
        metadata = {
            "schema": "palgam_ai.frontier_product_entities.v1",
            "source_discovery_sha256": hashlib.sha256(frontier.read_bytes()).hexdigest(),
            "reviewed_manifest_sha256": hashlib.sha256(reviewed_manifest.read_bytes()).hexdigest(),
            "query_plan": [
                {"candidate_id": query.candidate_id, "axis": query.axis.value, "intent": query.intent.value,
                 "query": query.query}
                for query in plan
            ],
            "entities": [
                {
                    "id": item.candidate_id,
                    "title": f"{item.brand} {item.product_or_model}",
                    "brand": item.brand,
                    "product_or_model": item.product_or_model,
                    "household_tasks": list(item.household_tasks),
                    "scoring_eligible": True,
                    "identity_level": "product",
                    "exclusion_reason": None,
                    "identity_alias_groups": [_aliases(item.brand), _aliases(item.product_or_model)],
                    "discovery_mentions": [mention.topic_url for mention in item.mentions],
                }
                for item in candidates
            ],
        }
        serialized = json.dumps(metadata, ensure_ascii=False, sort_keys=True) + "\n"
        if (
            not publish_text_exclusive(entities_path, serialized)
            and entities_path.read_text(encoding="utf-8") != serialized
        ):
            raise ValueError("daily evidence selection or discovery changed after collection started")
        outcomes = collect_candidate_evidence(
            plan,
            candidates,
            InsaneSearchEvidenceCollector(fetch, resolve=resolve),
            FileEvidenceCheckpointStore(layout),
        )
    return {
        "candidate_count": len(candidates),
        "query_count": len(outcomes),
        "collected": sum(row.outcome == "collected" for row in outcomes),
        "query_failed": sum(row.outcome == "query_failed" for row in outcomes),
        "run_directory": str(layout.run_directory),
    }

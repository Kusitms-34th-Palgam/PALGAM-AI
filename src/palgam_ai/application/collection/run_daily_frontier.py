"""Resume one calendar day's bounded discovery and freeze only saved observations."""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import date
from pathlib import Path

from palgam_ai.application.collection.run_topic_frontier import CheckpointedTopicFrontierRun, TopicPageFetcher
from palgam_ai.domain.collection.frontier import FrontierRun
from palgam_ai.domain.collection.models import CollectionStatus
from palgam_ai.infrastructure.collection.candidate_extractor import extract_candidates
from palgam_ai.infrastructure.persistence.atomic_file import publish_text_exclusive
from palgam_ai.infrastructure.persistence.daily_lock import daily_lock
from palgam_ai.infrastructure.persistence.frontier_checkpoint_store import FileFrontierCheckpointStore
from palgam_ai.infrastructure.persistence.run_layout import RunLayout


class DailyFrontier:
    """Keep the checkpoint lock across collection and candidate freezing."""

    def __init__(self, fetcher: TopicPageFetcher, root: Path, *, page_budget: int = 12) -> None:
        if not 1 <= page_budget <= 100:
            raise ValueError("daily page budget must be between 1 and 100")
        self._fetcher = fetcher
        self._root = root
        self._page_budget = page_budget

    def run(self, run_date: date) -> FrontierRun:
        layout = RunLayout(self._root, run_date, "daily-instagram-frontier")
        store = FileFrontierCheckpointStore(layout)
        # A separate daily lock is required: the frontier releases its own lock
        # before the saved observations are frozen.
        with daily_lock(layout.run_directory):
            marker = layout.run_directory / "daily-discovery.json"
            if marker.exists():
                raise RuntimeError("daily discovery has already been frozen")
            run = CheckpointedTopicFrontierRun(self._fetcher, store).run(page_budget=self._page_budget)
            if run.remaining_queue_count:
                return run
            saved = store.load_state()
            if saved is None:
                raise RuntimeError("daily frontier checkpoint is unavailable")
            candidates = extract_candidates(saved.observations)
            payload = {
                "schema": "palgam_ai.daily_discovery.v1",
                "run_date": run_date.isoformat(),
                "frontier_status": run.status.value,
                "candidate_ids": [candidate.candidate_id for candidate in candidates],
                "candidates": [
                    {
                        "candidate_id": candidate.candidate_id,
                        "brand": candidate.brand,
                        "product_or_model": candidate.product_or_model,
                        "household_tasks": list(candidate.household_tasks),
                        "discovery_mentions": [asdict(mention) for mention in candidate.mentions],
                    }
                    for candidate in candidates
                ],
                "source_observation_hashes": sorted(
                    {
                        row.content_sha256
                        for row in saved.observations
                        if row.status is CollectionStatus.COLLECTED and row.content_sha256
                    }
                ),
                "status": "discovery_only",
            }
            if not publish_text_exclusive(marker, json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n"):
                raise RuntimeError("daily discovery has already been frozen")
            return run

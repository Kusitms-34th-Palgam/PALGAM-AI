from __future__ import annotations

import json
from datetime import date

from palgam_ai.application.analysis.extract_discovery_seeds import extract_discovery_seeds
from palgam_ai.domain.collection.frontier import TopicObservation
from palgam_ai.domain.collection.models import CollectionStatus
from palgam_ai.infrastructure.persistence.discovery_seed_store import FileDiscoverySeedStore
from palgam_ai.infrastructure.persistence.run_layout import RunLayout


def _observation(slug: str, status: CollectionStatus = CollectionStatus.COLLECTED) -> TopicObservation:
    return TopicObservation(slug, 1, f"https://www.instagram.com/popular/{slug}/", status)


def test_extracts_only_collected_allowlisted_task_hypotheses() -> None:
    seeds = extract_discovery_seeds(
        (
            _observation("washing-machine-drum-cleaning-powder"),
            _observation("how-to-clean-mold-in-shower", CollectionStatus.FAILED),
            _observation("how-to-clean-adidas-gazelles"),
        )
    )

    assert [(seed.topic_slug, seed.household_task, seed.status) for seed in seeds] == [
        ("washing-machine-drum-cleaning-powder", "세탁조 세척", "DISCOVERY_ONLY")
    ]
    assert seeds[0].evidence_query == "세탁기 통세척 세척 파우더 불편 구매 후기"


def test_seed_checkpoint_is_immutable(tmp_path) -> None:
    store = FileDiscoverySeedStore(RunLayout(tmp_path, date(2026, 9, 13), "insane-search"))
    seeds = extract_discovery_seeds((_observation("washing-machine-drum-cleaning-powder"),))

    first = store.save_if_absent(seeds, outcome="WAITING_FOR_ORIGINAL_EVIDENCE", detail="engine budget exhausted")
    second = store.save_if_absent((), outcome="SHOULD_NOT_REPLACE", detail="changed")
    payload = json.loads(first.read_text())

    assert first == second
    assert payload["outcome"] == "WAITING_FOR_ORIGINAL_EVIDENCE"
    assert payload["seeds"][0]["status"] == "DISCOVERY_ONLY"

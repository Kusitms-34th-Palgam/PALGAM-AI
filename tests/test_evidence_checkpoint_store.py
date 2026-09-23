from __future__ import annotations

import hashlib
import json
from datetime import date

import pytest

from palgam_ai.domain.collection.models import CollectionStatus
from palgam_ai.infrastructure.collection.insane_search_evidence import EvidenceFetch
from palgam_ai.infrastructure.persistence.evidence_checkpoint_store import FileEvidenceCheckpointStore
from palgam_ai.infrastructure.persistence.run_layout import RunLayout


def test_evidence_checkpoint_is_append_only_and_keeps_raw_text_out_of_metadata(tmp_path) -> None:
    layout = RunLayout(tmp_path, date(2026, 9, 13), "insane-search")
    store = FileEvidenceCheckpointStore(layout)
    fetch = EvidenceFetch(
        "https://search.naver.com/search.naver?query=fixture",
        CollectionStatus.COLLECTED,
        "untrusted source text",
        "hash",
        "success",
    )

    first = store.save_if_absent("search", fetch, context={"topic": "fixture"})
    second = store.save_if_absent("search", fetch, context={"topic": "changed"})
    payload = json.loads(first.read_text())

    assert first == second
    assert payload["context"] == {"topic": "fixture"}
    assert "untrusted source text" not in first.read_text()
    assert (layout.run_directory / payload["raw_content_path"]).read_text() == "untrusted source text"
    assert payload["raw_content_path"].startswith("search/")


def test_same_original_url_keeps_distinct_candidate_axis_contexts(tmp_path) -> None:
    layout = RunLayout(tmp_path, date(2026, 9, 13), "multi-context")
    store = FileEvidenceCheckpointStore(layout)
    text = "Roborock Q7 review and drawbacks"
    fetch = EvidenceFetch(
        "https://publisher.example/review/roborock-q7",
        CollectionStatus.COLLECTED,
        text,
        hashlib.sha256(text.encode()).hexdigest(),
        "success",
    )
    pain = store.save_if_absent("original", fetch, context={"candidate_id": "roborock-q7", "axis": "pain"})
    product = store.save_if_absent("original", fetch, context={"candidate_id": "roborock-q7", "axis": "product"})

    assert pain != product
    assert json.loads(pain.read_text())["context"]["axis"] == "pain"
    assert json.loads(product.read_text())["context"]["axis"] == "product"
    assert len(list(layout.evidence_kind_directory("original").glob("*.json"))) == 2
    changed = "A changed original body"
    changed_fetch = EvidenceFetch(
        fetch.requested_url,
        CollectionStatus.COLLECTED,
        changed,
        hashlib.sha256(changed.encode()).hexdigest(),
        "success",
    )
    with pytest.raises(ValueError, match="checkpoint content changed"):
        store.save_if_absent("original", changed_fetch, context={"candidate_id": "roborock-q7", "axis": "pain"})

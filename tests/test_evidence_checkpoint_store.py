from __future__ import annotations

import json
from datetime import date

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

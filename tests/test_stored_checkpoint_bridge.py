from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path

import pytest

from palgam_ai.application.analysis.adjudicate_stored_evidence import _load_document, load_stored_contexts
from palgam_ai.domain.collection.models import CollectionStatus
from palgam_ai.infrastructure.collection.insane_search_evidence import EvidenceFetch
from palgam_ai.infrastructure.persistence.evidence_checkpoint_store import FileEvidenceCheckpointStore
from palgam_ai.infrastructure.persistence.run_layout import RunLayout


def _source(tmp_path: Path, *, status: CollectionStatus = CollectionStatus.COLLECTED) -> tuple[Path, Path]:
    layout = RunLayout(tmp_path, date(2026, 9, 23), "daily-candidate-evidence")
    run = layout.run_directory
    run.mkdir(parents=True)
    (run / "entities.json").write_text(
        json.dumps(
            {
                "entities": [
                    {
                        "id": "roborock-q7",
                        "title": "Roborock Q7",
                        "brand": "Roborock",
                        "product_or_model": "Q7",
                        "scoring_eligible": True,
                        "identity_level": "product",
                        "exclusion_reason": None,
                        "identity_alias_groups": [["Roborock"], ["Q7"]],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    text = "Roborock Q7 cleaner works automatically and has strong suction."
    saved = FileEvidenceCheckpointStore(layout).save_if_absent(
        "original",
        EvidenceFetch(
            "https://publisher.example/reviews/roborock-q7",
            status,
            text if status is CollectionStatus.COLLECTED else None,
            hashlib.sha256(text.encode()).hexdigest() if status is CollectionStatus.COLLECTED else None,
            "success",
        ),
        context={"candidate_id": "roborock-q7", "axis": "Technology", "intent": "support"},
    )
    return run, saved


def test_saved_original_is_loaded_into_analysis_without_refetch(tmp_path: Path) -> None:
    run, saved = _source(tmp_path)
    contexts = load_stored_contexts(run)
    assert any(context.candidate_id == "roborock-q7" and context.axis == "Technology" for context in contexts)
    assert all(context.document_path.startswith("original/") for context in contexts)
    assert _load_document(run, contexts[0].document_path).startswith("Roborock Q7")
    assert "text" not in json.loads(saved.read_text())["fetch"]


def test_tampered_original_is_rejected_at_context_load_and_read(tmp_path: Path) -> None:
    run, saved = _source(tmp_path)
    raw = run / json.loads(saved.read_text())["raw_content_path"]
    raw.write_text("Roborock Q7 forged statement.", encoding="utf-8")
    with pytest.raises(ValueError, match="raw hash mismatch"):
        load_stored_contexts(run)
    with pytest.raises(ValueError, match="raw hash mismatch"):
        _load_document(run, str(raw.relative_to(run)))


def test_uncollected_original_is_not_an_analysis_input(tmp_path: Path) -> None:
    run, _saved = _source(tmp_path, status=CollectionStatus.ACCESS_BLOCKED)
    assert load_stored_contexts(run) == ()

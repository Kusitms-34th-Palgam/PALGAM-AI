from __future__ import annotations

import hashlib
from datetime import date
from urllib.parse import quote

import pytest

from palgam_ai.application.analysis.run_five_axis_evidence_batch import FiveAxisEvidenceBatch, FiveAxisStepStatus
from palgam_ai.domain.analysis.candidates import CandidateEntity, CandidateMention
from palgam_ai.domain.collection.models import CollectionStatus
from palgam_ai.infrastructure.collection.insane_search_evidence import EvidenceFetch
from palgam_ai.infrastructure.persistence.evidence_checkpoint_store import FileEvidenceCheckpointStore
from palgam_ai.infrastructure.persistence.run_layout import RunLayout


def _candidate(candidate_id: str = "roborock-saros-z70") -> CandidateEntity:
    return CandidateEntity(
        candidate_id,
        "Roborock",
        "Saros Z70",
        ("cleaning",),
        (CandidateMention("topic", "https://example.test/topic", "Roborock Saros Z70", None),),
    )


def _fetch(url: str, text: str | None, status: CollectionStatus = CollectionStatus.COLLECTED) -> EvidenceFetch:
    return EvidenceFetch(
        url,
        status,
        text,
        hashlib.sha256(text.encode()).hexdigest() if text is not None else None,
        "fixture",
        None if status is CollectionStatus.COLLECTED else status.value,
    )


class FixtureCollector:
    def __init__(self, originals: dict[str, EvidenceFetch], search_text: str) -> None:
        self.originals = originals
        self.search_text = search_text

    def collect_search(self, query: str) -> EvidenceFetch:
        return _fetch(f"https://search.naver.com/search.naver?query={quote(query)}", self.search_text)

    def collect_original(self, url: str) -> EvidenceFetch:
        return self.originals[url]


class EchoModel:
    def propose(self, *, prompt: str, schema: dict[str, object]) -> str:
        assert "document_sha256=" in prompt
        assert "<source_text>" in prompt
        assert schema["required"] == ["judgments"]
        quote_text = "A reviewer says cleaning thick rugs with Roborock Saros Z70 is a recurring hassle after testing."
        source_text = prompt.split("<source_text>\n", 1)[1].split("\n</source_text>", 1)[0]
        digest = hashlib.sha256(source_text.encode()).hexdigest()
        return (
            '{"judgments":[{"candidate_id":"roborock-saros-z70","axis":"Pain","stance":"support",'
            f'"quote":"{quote_text}","document_sha256":"{digest}",'
            '"claim_type":"customer_pain","applicability":"customer_task",'
            '"direct_experience":false}]}'
        )


class InvalidJsonModel:
    def propose(self, **_kwargs: object) -> str:
        return "not json"


def test_five_axis_batch_collects_originals_adjudicates_and_scores_without_network(tmp_path) -> None:
    original_url = "https://review.example/articles/roborock-saros-z70-review"
    text = "A reviewer says cleaning thick rugs with Roborock Saros Z70 is a recurring hassle after testing."
    collector = FixtureCollector(
        {original_url: _fetch(original_url, text)},
        'engine found https%3A%2F%2Freview.example%2Farticles%2Froborock-saros-z70-review "result"',
    )
    batch = FiveAxisEvidenceBatch(
        collector,
        FileEvidenceCheckpointStore(RunLayout(tmp_path, date(2026, 9, 20), "five-axis")),
        EchoModel(),
    )

    result = batch.run((_candidate(),), query_budget=1, originals_per_query=1)[0]

    assert len(result.judgments) == 1
    assert result.score.overall is not None
    assert result.steps[0].status is FiveAxisStepStatus.ADJUDICATED
    assert (tmp_path / "2026-09-20" / "five-axis" / "search").is_dir()
    assert (tmp_path / "2026-09-20" / "five-axis" / "original").is_dir()


def test_five_axis_batch_records_model_schema_failure_and_continues(tmp_path) -> None:
    original_url = "https://review.example/articles/roborock-saros-z70-review"
    collector = FixtureCollector(
        {original_url: _fetch(original_url, "Roborock Saros Z70 is named but not scored.")},
        "https%3A%2F%2Freview.example%2Farticles%2Froborock-saros-z70-review",
    )
    batch = FiveAxisEvidenceBatch(
        collector,
        FileEvidenceCheckpointStore(RunLayout(tmp_path, date(2026, 9, 20), "five-axis")),
        InvalidJsonModel(),
    )

    result = batch.run((_candidate(),), query_budget=1, originals_per_query=1)[0]

    assert result.judgments == ()
    assert result.score.overall is None
    assert result.steps[0].error_category == "invalid_json"


def test_five_axis_batch_bounds_expanded_originals_per_query(tmp_path) -> None:
    batch = FiveAxisEvidenceBatch(
        FixtureCollector({}, ""),
        FileEvidenceCheckpointStore(RunLayout(tmp_path, date(2026, 9, 20), "five-axis")),
        EchoModel(),
    )

    with pytest.raises(ValueError, match="between 0 and 12"):
        batch.run((_candidate(),), query_budget=1, originals_per_query=13)

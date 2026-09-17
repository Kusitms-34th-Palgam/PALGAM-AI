from __future__ import annotations

from datetime import date

from palgam_ai.application.collection.collect_candidate_evidence import collect_candidate_evidence
from palgam_ai.application.collection.plan_axis_queries import plan_axis_queries
from palgam_ai.domain.analysis.candidates import CandidateEntity, CandidateMention
from palgam_ai.infrastructure.collection.insane_search_evidence import InsaneSearchEvidenceCollector
from palgam_ai.infrastructure.persistence.evidence_checkpoint_store import FileEvidenceCheckpointStore
from palgam_ai.infrastructure.persistence.run_layout import RunLayout


class Result:
    def __init__(self, text: str) -> None:
        self.text = text
        self.ok = True
        self.stop_reason = "success"

    def to_untrusted_text(self) -> str:
        return self.text


def _candidate(candidate_id: str, brand: str, model: str) -> CandidateEntity:
    return CandidateEntity(candidate_id, brand, model, ("청소",), (CandidateMention("topic", "url", "quote", None),))


def test_unrelated_search_is_query_failed_and_matching_original_is_preserved(tmp_path) -> None:
    candidates = (_candidate("roborock-saros", "Roborock", "Saros Z70"), _candidate("dreame-x", "Dreame", "X50"))
    plan = plan_axis_queries(candidates, budget=2)
    requested: list[str] = []

    def fetch(url: str, **_kwargs: object) -> Result:
        requested.append(url)
        if "Dreame" in url or "dreame" in url:
            return Result("Unrelated lifestyle roundup.")
        if "publisher.example" in url:
            return Result("Roborock Saros Z70 independent review.")
        return Result("Roborock Saros Z70 review https%3A%2F%2Fpublisher.example%2Farticle%2F123")

    store = FileEvidenceCheckpointStore(RunLayout(tmp_path, date(2026, 9, 17), "candidate-evidence"))
    outcomes = collect_candidate_evidence(
        plan,
        candidates,
        InsaneSearchEvidenceCollector(fetch, resolve=lambda _host: ("8.8.8.8",)),
        store,
    )

    by_candidate = {outcome.query.candidate_id: outcome for outcome in outcomes}
    assert by_candidate["roborock-saros"].outcome == "collected"
    assert len(by_candidate["roborock-saros"].original_fetches) == 1
    assert by_candidate["dreame-x"].outcome == "query_failed"
    assert by_candidate["dreame-x"].original_fetches == ()
    assert len(list((store.run_directory / "search").glob("*.json"))) == 2
    assert len(list((store.run_directory / "original").glob("*.json"))) == 1
    assert any("publisher.example/article/123" in url for url in requested)


def test_each_planned_candidate_axis_and_intent_keeps_its_own_checkpoint_context(tmp_path) -> None:
    candidates = (_candidate("a", "Roborock", "Saros Z70"), _candidate("b", "Dreame", "X50"))
    plan = plan_axis_queries(candidates, budget=4)
    store = FileEvidenceCheckpointStore(RunLayout(tmp_path, date(2026, 9, 17), "fair-budget"))
    collector = InsaneSearchEvidenceCollector(lambda _url, **_kwargs: Result("No matching result."))

    outcomes = collect_candidate_evidence(plan, candidates, collector, store)

    assert [outcome.query.candidate_id for outcome in outcomes] == ["a", "b", "a", "b"]
    assert all(outcome.outcome == "query_failed" for outcome in outcomes)
    metadata = sorted((store.run_directory / "search").glob("*.json"))
    assert len(metadata) == 4


def test_unrelated_original_is_preserved_but_cannot_make_a_query_collected(tmp_path) -> None:
    candidate = _candidate("roborock-saros", "Roborock", "Saros Z70")
    plan = plan_axis_queries((candidate,), budget=1)

    def fetch(url: str, **_kwargs: object) -> Result:
        if "publisher.example" in url:
            return Result("An unrelated lifestyle roundup.")
        return Result("Roborock Saros Z70 review https%3A%2F%2Fpublisher.example%2Farticle%2F123")

    store = FileEvidenceCheckpointStore(RunLayout(tmp_path, date(2026, 9, 17), "unrelated-original"))
    outcome = collect_candidate_evidence(
        plan,
        (candidate,),
        InsaneSearchEvidenceCollector(fetch, resolve=lambda _host: ("8.8.8.8",)),
        store,
    )[0]

    assert outcome.outcome == "query_failed"
    assert outcome.original_fetches == ()
    assert len(list((store.run_directory / "original").glob("*.json"))) == 1

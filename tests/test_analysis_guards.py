from __future__ import annotations

from palgam_ai.application.analysis.adjudicate_evidence import _names_candidate
from palgam_ai.application.analysis.score_candidate import score_candidate
from palgam_ai.application.collection.plan_axis_queries import plan_axis_queries
from palgam_ai.domain.analysis.adjudication import EvidenceStance, SourceRole
from palgam_ai.domain.analysis.candidates import CandidateEntity, EvidenceAxis
from palgam_ai.domain.analysis.scoring import ScoringEvidence


def _candidate(model: str) -> CandidateEntity:
    return CandidateEntity("cand_1", "Roborock", model, ("청소",), ())


def test_a_quote_about_a_longer_model_number_is_not_attached_to_a_shorter_candidate() -> None:
    assert _names_candidate("Roborock T300 후기", _candidate("T300")) is True
    assert _names_candidate("Roborock T300 후기", _candidate("T30")) is False


def test_a_korean_particle_after_a_distinctive_model_still_matches() -> None:
    assert _names_candidate("사로스 Z70은 물체를 인식하지 못했습니다.", _candidate("Z70")) is True


def test_evidence_that_cannot_be_weighed_is_reported_as_unknown_rather_than_zero() -> None:
    evidence = (
        ScoringEvidence(
            EvidenceAxis.PAIN,
            EvidenceStance.SUPPORT,
            SourceRole.THIRD_PARTY,
            "group",
            "unrecognized_independence",
            "unrecognized_disclosure",
        ),
    )

    score = score_candidate(evidence)

    assert score.demand is None
    assert score.status == "PENDING"


def test_a_zero_budget_plans_no_queries() -> None:
    assert plan_axis_queries((_candidate("S8"),), budget=0) == ()

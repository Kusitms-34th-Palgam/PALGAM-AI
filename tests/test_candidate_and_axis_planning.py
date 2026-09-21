from __future__ import annotations

from palgam_ai.application.collection.plan_axis_queries import plan_axis_queries
from palgam_ai.domain.analysis.candidates import CandidateEntity, CandidateMention
from palgam_ai.domain.collection.frontier import TopicObservation
from palgam_ai.domain.collection.models import CollectionStatus
from palgam_ai.infrastructure.collection.candidate_extractor import extract_candidates


def _observation(summary: str) -> TopicObservation:
    return TopicObservation(
        slug="robot-vacuum",
        depth=1,
        requested_url="https://www.instagram.com/popular/robot-vacuum/",
        status=CollectionStatus.COLLECTED,
        display_summary=summary,
        content_sha256="fixture-hash",
    )


def test_candidate_requires_a_product_or_model_and_keeps_discovery_as_same_platform() -> None:
    candidates = extract_candidates(
        (
            _observation("Roborock Saros Z70 robot vacuum handles cleaning before the user starts."),
            _observation("Ninja appears in a lifestyle roundup."),
        )
    )

    assert len(candidates) == 1
    candidate = candidates[0]
    assert candidate.candidate_id == "roborock saros z70"
    assert candidate.household_tasks == ("청소",)
    assert candidate.mentions[0].independence == "unknown_same_platform"
    assert candidate.mentions[0].observation_sha256 == "fixture-hash"


def test_candidate_rejects_seasonal_or_yearly_brand_headlines_without_a_model() -> None:
    candidates = extract_candidates((_observation("IKEA Fall 2026 storage trends for small homes."),))

    assert candidates == ()


def test_candidate_rejects_brand_words_embedded_in_a_venue_name() -> None:
    candidates = extract_candidates(
        (_observation("Chinese ear cleaning at Toy Apple Beauty Salon uses tools for earwax removal."),)
    )

    assert candidates == ()


def test_axis_budget_interleaves_candidates_instead_of_exhausting_one_candidate_first() -> None:
    candidates = (
        CandidateEntity("a", "A", "Model", ("청소",), (CandidateMention("a", "url", "quote", None),)),
        CandidateEntity("b", "B", "Model", ("세탁",), (CandidateMention("b", "url", "quote", None),)),
        CandidateEntity("c", "C", "Model", ("주방",), (CandidateMention("c", "url", "quote", None),)),
    )

    plan = plan_axis_queries(candidates, budget=5)

    assert [item.candidate_id for item in plan] == ["a", "b", "c", "a", "b"]
    assert {item.axis.value for item in plan[:3]} == {"Pain", "Attention", "Product"}
    assert all(item.query_shape == "brand_model" for item in plan)

from __future__ import annotations

import pytest

from palgam_ai.application.analysis.score_candidate import score_candidate
from palgam_ai.domain.analysis.adjudication import EvidenceStance, SourceRole
from palgam_ai.domain.analysis.candidates import EvidenceAxis
from palgam_ai.domain.analysis.scoring import EvidenceReadiness, ScoringEvidence


def item(
    axis: EvidenceAxis, stance: EvidenceStance, group: str, role: SourceRole = SourceRole.THIRD_PARTY
) -> ScoringEvidence:
    return ScoringEvidence(axis, stance, role, group, "separate_source", "no_disclosure_seen")


def test_market_deduplicates_product_and_commitment_from_the_same_source_group() -> None:
    evidence = (
        item(EvidenceAxis.PAIN, EvidenceStance.SUPPORT, "pain-a"),
        item(EvidenceAxis.PRODUCT, EvidenceStance.SUPPORT, "commerce-a"),
        item(EvidenceAxis.COMMITMENT, EvidenceStance.SUPPORT, "commerce-a"),
        item(EvidenceAxis.TECHNOLOGY, EvidenceStance.SUPPORT, "tech-a"),
    )

    score = score_candidate(evidence)

    assert score.market == 76.7
    assert score.overall is not None
    assert score.technology_gate == "PASS"
    assert score.readiness is EvidenceReadiness.DIRECT_READY


def test_counter_only_technology_blocks_and_attention_is_not_a_single_snapshot_score() -> None:
    evidence = (
        item(EvidenceAxis.PAIN, EvidenceStance.SUPPORT, "pain-a"),
        item(EvidenceAxis.PRODUCT, EvidenceStance.SUPPORT, "market-a"),
        item(EvidenceAxis.TECHNOLOGY, EvidenceStance.COUNTER, "tech-a"),
        item(EvidenceAxis.ATTENTION, EvidenceStance.SUPPORT, "attention-a"),
    )

    score = score_candidate(evidence)

    assert score.status == "BLOCKED"
    assert score.overall is None
    assert score.momentum_state == "SNAPSHOT_ONLY"
    assert score.momentum_growth is None


def test_missing_evidence_is_insufficient_not_zero() -> None:
    score = score_candidate((item(EvidenceAxis.PAIN, EvidenceStance.SUPPORT, "pain-a"),))

    assert score.market is None
    assert score.overall is None
    assert score.readiness is EvidenceReadiness.INSUFFICIENT


def test_discovery_evidence_never_creates_an_exploration_or_direct_score() -> None:
    evidence = (
        item(EvidenceAxis.PAIN, EvidenceStance.SUPPORT, "search-pain", SourceRole.DISCOVERY),
        item(EvidenceAxis.PRODUCT, EvidenceStance.SUPPORT, "search-market", SourceRole.DISCOVERY),
        item(EvidenceAxis.TECHNOLOGY, EvidenceStance.SUPPORT, "search-tech", SourceRole.DISCOVERY),
    )

    score = score_candidate(evidence)

    assert score.demand is None
    assert score.market is None
    assert score.overall is None
    assert score.direct_overall is None
    assert score.readiness is EvidenceReadiness.INSUFFICIENT


def test_interested_market_evidence_is_not_direct_ready_without_third_party_evidence() -> None:
    evidence = (
        item(EvidenceAxis.PAIN, EvidenceStance.SUPPORT, "pain", SourceRole.THIRD_PARTY),
        item(EvidenceAxis.PRODUCT, EvidenceStance.SUPPORT, "brand-market", SourceRole.INTERESTED),
        item(EvidenceAxis.COMMITMENT, EvidenceStance.SUPPORT, "brand-commitment", SourceRole.INTERESTED),
        item(EvidenceAxis.TECHNOLOGY, EvidenceStance.SUPPORT, "brand-tech", SourceRole.INTERESTED),
    )

    score = score_candidate(evidence)

    assert score.overall is not None
    assert score.direct_market is None
    assert score.direct_overall is None
    assert score.readiness is EvidenceReadiness.PROVISIONAL
    assert score.technology_gate == "HOLD"
    assert score.comparison_status == "PARTIAL_EVIDENCE"


@pytest.mark.parametrize("removed_axis", list(EvidenceAxis))
def test_removed_observation_never_promotes_a_partial_score_to_a_comparable_business_rank(
    removed_axis: EvidenceAxis,
) -> None:
    baseline = (
        item(EvidenceAxis.PAIN, EvidenceStance.SUPPORT, "pain"),
        item(EvidenceAxis.PRODUCT, EvidenceStance.SUPPORT, "market"),
        item(EvidenceAxis.COMMITMENT, EvidenceStance.SUPPORT, "commitment"),
        item(EvidenceAxis.TECHNOLOGY, EvidenceStance.SUPPORT, "technology"),
        item(EvidenceAxis.ATTENTION, EvidenceStance.SUPPORT, "attention"),
    )

    score = score_candidate(entry for entry in baseline if entry.axis is not removed_axis)

    if removed_axis is EvidenceAxis.ATTENTION:
        assert score.comparison_status == "COMPARABLE"
    else:
        assert score.comparison_status != "COMPARABLE"
        assert score.readiness is not EvidenceReadiness.DIRECT_READY

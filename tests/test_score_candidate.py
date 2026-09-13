from __future__ import annotations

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

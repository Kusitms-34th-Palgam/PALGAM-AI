from __future__ import annotations

from palgam_ai.application.analysis.score_candidate import score_candidate
from palgam_ai.domain.analysis.adjudication import EvidenceStance, SourceRole
from palgam_ai.domain.analysis.candidates import EvidenceAxis
from palgam_ai.domain.analysis.scoring import CommitmentSignal, EvidenceReadiness, ScoringEvidence


def item(
    axis: EvidenceAxis, stance: EvidenceStance, group: str, role: SourceRole = SourceRole.THIRD_PARTY
) -> ScoringEvidence:
    return ScoringEvidence(
        axis,
        stance,
        role,
        group,
        "separate_source",
        "no_disclosure_seen",
        commitment_signal=(
            CommitmentSignal.SELF_REPORTED_PURCHASE_OR_USE
            if axis is EvidenceAxis.COMMITMENT and stance is EvidenceStance.SUPPORT
            else None
        ),
    )


def test_market_deduplicates_product_and_commitment_from_the_same_source_group() -> None:
    evidence = (
        item(EvidenceAxis.PAIN, EvidenceStance.SUPPORT, "pain-a"),
        item(EvidenceAxis.PRODUCT, EvidenceStance.SUPPORT, "commerce-a"),
        item(EvidenceAxis.COMMITMENT, EvidenceStance.SUPPORT, "commerce-a"),
        item(EvidenceAxis.TECHNOLOGY, EvidenceStance.SUPPORT, "tech-a"),
    )

    score = score_candidate(evidence)

    assert score.pain == 33.33
    assert score.attention is None
    assert score.product == 33.33
    assert score.technology == 33.33
    assert score.commitment == 33.33
    assert score.demand == 33.33
    assert score.market == 33.33
    assert score.overall == 33.33
    assert score.coverage == 0.8
    assert score.technology_gate == "PASS"
    assert score.readiness is EvidenceReadiness.PROVISIONAL
    assert score.comparison_status == "PARTIAL_EVIDENCE"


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
    assert score.comparison_status == "NOT_COMPARABLE"


def test_missing_evidence_is_insufficient_not_zero() -> None:
    score = score_candidate((item(EvidenceAxis.PAIN, EvidenceStance.SUPPORT, "pain-a"),))

    assert score.market is None
    assert score.overall == 33.33
    assert score.coverage == 0.4
    assert score.readiness is EvidenceReadiness.PROVISIONAL
    assert score.comparison_status == "PARTIAL_EVIDENCE"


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
    assert score.coverage == 0.0
    assert score.direct_overall is None
    assert score.readiness is EvidenceReadiness.INSUFFICIENT
    assert score.comparison_status == "NOT_COMPARABLE"


def test_interested_market_evidence_is_not_direct_ready_without_third_party_evidence() -> None:
    evidence = (
        item(EvidenceAxis.PAIN, EvidenceStance.SUPPORT, "pain", SourceRole.THIRD_PARTY),
        item(EvidenceAxis.PRODUCT, EvidenceStance.SUPPORT, "brand-market", SourceRole.INTERESTED),
        item(EvidenceAxis.TECHNOLOGY, EvidenceStance.SUPPORT, "brand-tech", SourceRole.INTERESTED),
    )

    score = score_candidate(evidence)

    assert score.overall == 19.05
    assert score.coverage == 0.7
    assert score.direct_market is None
    assert score.direct_overall is None
    assert score.readiness is EvidenceReadiness.PROVISIONAL
    assert score.technology_gate == "HOLD"
    assert score.comparison_status == "PARTIAL_EVIDENCE"


def test_measured_attention_growth_is_metadata_not_a_priority_score_input() -> None:
    evidence = (
        item(EvidenceAxis.PAIN, EvidenceStance.SUPPORT, "pain-a"),
        item(EvidenceAxis.PRODUCT, EvidenceStance.SUPPORT, "market-a"),
        item(EvidenceAxis.TECHNOLOGY, EvidenceStance.SUPPORT, "tech-a"),
    )

    baseline = score_candidate(evidence)
    measured = score_candidate(evidence, attention_growth=0.5)

    assert measured.momentum_state == "MEASURED"
    assert measured.momentum_growth == 0.5
    assert measured.overall == baseline.overall
    assert measured.comparison_status == "PARTIAL_EVIDENCE"


def test_two_independent_third_party_sources_raise_an_axis_to_rubric_three() -> None:
    evidence = (
        item(EvidenceAxis.PAIN, EvidenceStance.SUPPORT, "pain-a"),
        item(EvidenceAxis.PAIN, EvidenceStance.SUPPORT, "pain-b"),
        item(EvidenceAxis.PRODUCT, EvidenceStance.SUPPORT, "market-a"),
    )

    score = score_candidate(evidence)

    # Rubric 3 anchors the band at 66.67 and the second independent source is
    # corroboration inside it, so the axis sits above the anchor without
    # reaching the rubric-4 anchor at 100.
    assert score.demand == 83.33
    assert score.market == 33.33
    assert score.overall == 69.69
    assert score.coverage == 0.55


def test_product_and_commitment_cannot_combine_distinct_sources_into_one_market_rubric() -> None:
    evidence = (
        item(EvidenceAxis.PAIN, EvidenceStance.SUPPORT, "pain-a"),
        item(EvidenceAxis.PRODUCT, EvidenceStance.SUPPORT, "product-a"),
        item(EvidenceAxis.COMMITMENT, EvidenceStance.SUPPORT, "commitment-b"),
    )

    score = score_candidate(evidence)

    assert score.market == 33.33


def test_market_is_the_mean_of_the_independently_scored_product_and_commitment_axes() -> None:
    evidence = (
        item(EvidenceAxis.PAIN, EvidenceStance.SUPPORT, "pain-a"),
        item(EvidenceAxis.PRODUCT, EvidenceStance.SUPPORT, "product-a"),
        item(EvidenceAxis.COMMITMENT, EvidenceStance.SUPPORT, "commitment-a"),
        item(EvidenceAxis.COMMITMENT, EvidenceStance.SUPPORT, "commitment-b"),
    )

    score = score_candidate(evidence)

    assert score.product == 33.33
    assert score.commitment == 83.33
    assert score.market == 58.33


def test_stakeholder_only_support_is_rubric_one_not_a_hidden_65_point_floor() -> None:
    evidence = (
        item(EvidenceAxis.PAIN, EvidenceStance.SUPPORT, "brand-pain", SourceRole.INTERESTED),
        item(EvidenceAxis.PRODUCT, EvidenceStance.SUPPORT, "brand-product", SourceRole.INTERESTED),
    )

    score = score_candidate(evidence)

    assert score.demand == 0.0
    assert score.market == 0.0
    assert score.overall == 0.0
    assert score.coverage == 0.55


def test_interested_claim_does_not_lower_an_axis_that_has_an_independent_source() -> None:
    evidence = (
        item(EvidenceAxis.PAIN, EvidenceStance.SUPPORT, "brand-pain", SourceRole.INTERESTED),
        item(EvidenceAxis.PAIN, EvidenceStance.SUPPORT, "review-pain"),
    )

    score = score_candidate(evidence)

    assert score.pain == 33.33


def test_sponsored_sources_do_not_count_as_independent_repetition() -> None:
    evidence = (
        item(EvidenceAxis.PAIN, EvidenceStance.SUPPORT, "affiliate-a"),
        item(EvidenceAxis.PAIN, EvidenceStance.SUPPORT, "affiliate-b"),
    )
    evidence = tuple(
        ScoringEvidence(
            axis=item.axis,
            stance=item.stance,
            source_role=item.source_role,
            source_group=item.source_group,
            independence=item.independence,
            disclosure="disclosed_sponsored",
        )
        for item in evidence
    )

    score = score_candidate(evidence)

    assert score.pain == 0.0


def test_sponsored_third_party_source_never_qualifies_for_direct_score() -> None:
    evidence = (
        ScoringEvidence(
            axis=EvidenceAxis.PAIN,
            stance=EvidenceStance.SUPPORT,
            source_role=SourceRole.THIRD_PARTY,
            source_group="affiliate-pain",
            independence="separate_source",
            disclosure="disclosed_sponsored",
        ),
    )

    score = score_candidate(evidence)

    assert score.overall == 0.0
    assert score.direct_overall is None


def test_five_axis_priority_score_weights_pain_most_heavily() -> None:
    evidence = tuple(
        item(axis, EvidenceStance.SUPPORT, f"{axis.value}-a")
        for axis in EvidenceAxis
    )

    score = score_candidate(evidence)

    assert score.pain == 33.33
    assert score.attention == 33.33
    assert score.product == 33.33
    assert score.technology == 33.33
    assert score.commitment == 33.33
    assert score.overall == 33.33
    assert score.coverage == 1.0
    assert score.direct_overall == 33.33
    assert score.direct_coverage == 1.0
    assert score.readiness is EvidenceReadiness.DIRECT_READY


def test_a_first_hand_source_outscores_an_announcement_at_the_same_rubric_level() -> None:
    announcement = (item(EvidenceAxis.PAIN, EvidenceStance.SUPPORT, "newswire"),)
    evaluated = (
        ScoringEvidence(
            axis=EvidenceAxis.PAIN,
            stance=EvidenceStance.SUPPORT,
            source_role=SourceRole.THIRD_PARTY,
            source_group="lab",
            independence="separate_source",
            disclosure="no_disclosure_seen",
            first_hand=True,
        ),
    )

    relayed = score_candidate(announcement)
    tested = score_candidate(evaluated)

    assert relayed.pain == 33.33
    assert tested.pain == 50.0
    # Both remain rubric 2, so neither reaches the rubric-3 anchor.
    assert tested.pain < 66.67


def test_two_sponsored_posts_are_not_corroboration() -> None:
    sponsored = tuple(
        ScoringEvidence(
            axis=EvidenceAxis.PAIN,
            stance=EvidenceStance.SUPPORT,
            source_role=SourceRole.THIRD_PARTY,
            source_group=group,
            independence="separate_source",
            disclosure="disclosed_sponsored",
        )
        for group in ("affiliate-a", "affiliate-b")
    )

    assert score_candidate(sponsored).pain == 0.0


def test_an_independent_counter_pulls_an_axis_back_within_its_band() -> None:
    with_counter = (
        ScoringEvidence(
            axis=EvidenceAxis.PAIN,
            stance=EvidenceStance.SUPPORT,
            source_role=SourceRole.THIRD_PARTY,
            source_group="lab",
            independence="separate_source",
            disclosure="no_disclosure_seen",
            first_hand=True,
        ),
        item(EvidenceAxis.PAIN, EvidenceStance.COUNTER, "other-lab"),
    )

    assert score_candidate(with_counter).pain == 33.33

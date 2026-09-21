"""Decision 001 scoring: evidence roles, market deduplication, and readiness."""

from __future__ import annotations

from collections.abc import Iterable

from palgam_ai.domain.analysis.adjudication import EvidenceStance, SourceRole
from palgam_ai.domain.analysis.candidates import EvidenceAxis
from palgam_ai.domain.analysis.scoring import CandidateScore, EvidenceReadiness, ScoringEvidence

AXIS_WEIGHTS = {
    EvidenceAxis.PAIN: 0.40,
    EvidenceAxis.ATTENTION: 0.20,
    EvidenceAxis.PRODUCT: 0.15,
    EvidenceAxis.TECHNOLOGY: 0.15,
    EvidenceAxis.COMMITMENT: 0.10,
}


def score_candidate(evidence: Iterable[ScoringEvidence], *, attention_growth: float | None = None) -> CandidateScore:
    """Calculate the v3 rubric score from accepted evidence only.

    The 1--4 evidence rubric is the source of truth.  The earlier weighted
    strength experiment made a single supporting source look like 65/100, so
    it is deliberately not used for a Block's ``overall_score``.
    """

    all_evidence = tuple(item for item in evidence if item.source_role is not SourceRole.DISCOVERY)
    by_axis = {axis: _for_axis(all_evidence, axis) for axis in EvidenceAxis}
    axis_scores = {axis: _strength(items) for axis, items in by_axis.items()}
    direct_axis_scores = {axis: _strength(_direct(items)) for axis, items in by_axis.items()}
    pain = axis_scores[EvidenceAxis.PAIN]
    product = axis_scores[EvidenceAxis.PRODUCT]
    commitment = axis_scores[EvidenceAxis.COMMITMENT]
    technology = axis_scores[EvidenceAxis.TECHNOLOGY]
    attention_score = axis_scores[EvidenceAxis.ATTENTION]
    demand = pain
    market_score = _mean_present(product, commitment)
    direct_demand = direct_axis_scores[EvidenceAxis.PAIN]
    direct_market = _mean_present(
        direct_axis_scores[EvidenceAxis.PRODUCT], direct_axis_scores[EvidenceAxis.COMMITMENT]
    )
    technology_gate = _technology_gate(by_axis[EvidenceAxis.TECHNOLOGY])
    momentum_state = (
        "MEASURED"
        if attention_growth is not None
        else "SNAPSHOT_ONLY"
        if by_axis[EvidenceAxis.ATTENTION]
        else "UNOBSERVED"
    )
    overall, coverage = _priority_score(axis_scores)
    direct_overall, direct_coverage = _priority_score(direct_axis_scores)

    if technology_gate == "BLOCKED":
        return CandidateScore(
            pain,
            attention_score,
            product,
            technology,
            commitment,
            demand,
            market_score,
            None,
            coverage,
            direct_demand,
            direct_market,
            None,
            direct_coverage,
            technology_gate,
            momentum_state,
            attention_growth,
            EvidenceReadiness.INSUFFICIENT,
            "NOT_COMPARABLE",
            "BLOCKED",
            "Technology evidence is counter-only",
        )
    if overall is None:
        return CandidateScore(
            pain,
            attention_score,
            product,
            technology,
            commitment,
            demand,
            market_score,
            None,
            coverage,
            direct_demand,
            direct_market,
            None,
            direct_coverage,
            technology_gate,
            momentum_state,
            attention_growth,
            EvidenceReadiness.INSUFFICIENT,
            "NOT_COMPARABLE",
            "PENDING",
            "Pain has no judged evidence",
        )

    is_direct_ready = direct_coverage == 1.0 and technology_gate == "PASS"
    return CandidateScore(
        pain,
        attention_score,
        product,
        technology,
        commitment,
        demand,
        market_score,
        overall,
        coverage,
        direct_demand,
        direct_market,
        direct_overall if is_direct_ready else None,
        direct_coverage,
        technology_gate,
        momentum_state,
        attention_growth,
        EvidenceReadiness.DIRECT_READY if is_direct_ready else EvidenceReadiness.PROVISIONAL,
        "COMPARABLE" if is_direct_ready else "PARTIAL_EVIDENCE",
        "SCORED",
        None,
    )


def _for_axis(evidence: tuple[ScoringEvidence, ...], axis: EvidenceAxis) -> tuple[ScoringEvidence, ...]:
    return tuple(
        item
        for item in evidence
        if item.axis is axis
        and (
            axis is not EvidenceAxis.COMMITMENT
            or item.stance is EvidenceStance.COUNTER
            or item.commitment_signal is not None
        )
    )


def _mean_present(*scores: float | None) -> float | None:
    present = tuple(score for score in scores if score is not None)
    return round(sum(present) / len(present), 2) if present else None


def _priority_score(axis_scores: dict[EvidenceAxis, float | None]) -> tuple[float | None, float]:
    """Return a Pain-gated, coverage-labelled score from independently measured axes.

    Missing evidence remains missing: it is excluded from both numerator and
    denominator and its omitted weight is returned as coverage.  This makes a
    partial research priority useful for queueing follow-up without pretending
    it is a five-axis operating score.
    """

    if axis_scores[EvidenceAxis.PAIN] is None:
        return None, 0.0
    present = tuple(
        (axis_scores[axis], weight) for axis, weight in AXIS_WEIGHTS.items() if axis_scores[axis] is not None
    )
    coverage = round(sum(weight for _score, weight in present), 2)
    score = sum(score * weight for score, weight in present if score is not None) / coverage
    return round(score, 2), coverage


def _direct(evidence: tuple[ScoringEvidence, ...], *, allow_interested: bool = False) -> tuple[ScoringEvidence, ...]:
    roles = {SourceRole.THIRD_PARTY}
    if allow_interested:
        roles.add(SourceRole.INTERESTED)
    return tuple(
        item
        for item in evidence
        if item.source_role in roles and item.disclosure not in {"disclosed_sponsored", "seller_or_brand"}
    )


def _technology_gate(evidence: tuple[ScoringEvidence, ...]) -> str:
    direct = _direct(evidence)
    if any(item.stance is EvidenceStance.SUPPORT for item in direct):
        return "PASS"
    if any(item.stance is EvidenceStance.COUNTER for item in direct):
        return "BLOCKED"
    return "HOLD"


def _strength(evidence: tuple[ScoringEvidence, ...]) -> float | None:
    """Place an axis inside its rubric band using checkable evidence properties.

    The integer rubric stays the stored source of truth, but on its own it made
    every axis backed by a single named third party identical. A source that
    evaluated the thing, disclosed a trade-off, or was joined by a second source
    is stronger, and each of those is verifiable from the stored original. The
    refinement never reaches the next band, so the integer and the derived value
    cannot disagree about which rubric level was reached.
    """

    supports = tuple(item for item in evidence if item.stance is EvidenceStance.SUPPORT)
    counters = tuple(item for item in evidence if item.stance is EvidenceStance.COUNTER)
    if not supports and not counters:
        return None
    if not supports:
        return None
    if any(
        item.independence not in {"separate_source", "unknown", "same_source"}
        or item.disclosure not in {"unknown", "no_disclosure_seen", "disclosed_sponsored", "seller_or_brand"}
        for item in (*supports, *counters)
    ):
        return None
    third_party_groups = {
        item.source_group
        for item in supports
        if item.source_role is SourceRole.THIRD_PARTY
        and item.independence == "separate_source"
        and item.disclosure != "disclosed_sponsored"
    }
    if len(third_party_groups) >= 2:
        magnitude = 4 if all(item.limits_noted for item in supports) else 3
    elif all(
        item.source_role is SourceRole.INTERESTED or item.disclosure in {"disclosed_sponsored", "seller_or_brand"}
        for item in supports
    ):
        magnitude = 1
    else:
        magnitude = 2
    if magnitude >= 4:
        return 100.0
    independent_counter = any(
        item.source_role is SourceRole.THIRD_PARTY and item.independence == "separate_source"
        for item in counters
    )
    signals = (
        any(item.first_hand for item in supports)
        + any(item.limits_noted for item in supports)
        # Corroboration counts only sources that already qualify as independent.
        # Counting every supporting group would let two sponsored posts read as
        # repetition, which is the opposite of what the rubric measures.
        + min(2, max(0, len(third_party_groups) - 1))
        - independent_counter
    )
    return round((magnitude - 1) / 3 * 100 + (100 / 3) * (1 - 0.5 ** max(signals, 0)), 2)

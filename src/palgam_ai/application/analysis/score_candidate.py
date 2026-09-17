"""Decision 001 scoring: evidence roles, market deduplication, and readiness."""

from __future__ import annotations

from collections.abc import Iterable

from palgam_ai.domain.analysis.adjudication import EvidenceStance, SourceRole
from palgam_ai.domain.analysis.candidates import EvidenceAxis
from palgam_ai.domain.analysis.scoring import CandidateScore, EvidenceReadiness, ScoringEvidence
from palgam_ai.domain.trend.interest import AttentionMeasurement

INDEPENDENCE_WEIGHT = {"separate_source": 1.0, "unknown": 0.6, "same_source": 0.5}
DISCLOSURE_WEIGHT = {
    "unknown": 0.8,
    "no_disclosure_seen": 0.9,
    "disclosed_sponsored": 0.6,
    "seller_or_brand": 0.6,
}
ROLE_WEIGHT = {SourceRole.THIRD_PARTY: 1.0, SourceRole.INTERESTED: 0.6, SourceRole.DISCOVERY: 0.4}


def score_candidate(
    evidence: Iterable[ScoringEvidence],
    *,
    attention: AttentionMeasurement | None = None,
) -> CandidateScore:
    """Calculate only from accepted evidence; absent evidence is never converted to zero."""

    all_evidence = tuple(item for item in evidence if item.source_role is not SourceRole.DISCOVERY)
    pain = _for_axis(all_evidence, EvidenceAxis.PAIN)
    market = _deduplicated_market(all_evidence)
    demand = _strength(pain)
    market_score = _strength(market)
    direct_demand = _strength(_direct(pain))
    direct_market = _strength(_direct(market))
    technology_gate = _technology_gate(_for_axis(all_evidence, EvidenceAxis.TECHNOLOGY))
    attention_evidence = _for_axis(all_evidence, EvidenceAxis.ATTENTION)
    momentum_state = attention.state.value if attention else "SNAPSHOT_ONLY" if attention_evidence else "UNOBSERVED"
    momentum_growth = attention.growth if attention else None

    if technology_gate == "BLOCKED":
        return CandidateScore(
            demand,
            market_score,
            None,
            direct_demand,
            direct_market,
            None,
            technology_gate,
            momentum_state,
            momentum_growth,
            EvidenceReadiness.INSUFFICIENT,
            "NOT_COMPARABLE",
            "BLOCKED",
            "Technology evidence is counter-only",
        )
    if demand is None or market_score is None:
        reason = "Demand leg has no judged evidence" if demand is None else "Market leg has no judged evidence"
        return CandidateScore(
            demand,
            market_score,
            None,
            direct_demand,
            direct_market,
            None,
            technology_gate,
            momentum_state,
            momentum_growth,
            EvidenceReadiness.INSUFFICIENT,
            "NOT_COMPARABLE",
            "PENDING",
            reason,
        )

    overall = round((demand + market_score) / 2, 1)
    has_direct_product_and_commitment = all(
        _strength(_direct(_for_axis(all_evidence, axis))) is not None
        for axis in (EvidenceAxis.PRODUCT, EvidenceAxis.COMMITMENT)
    )
    is_direct_ready = (
        direct_demand is not None
        and direct_market is not None
        and has_direct_product_and_commitment
        and technology_gate == "PASS"
    )
    return CandidateScore(
        demand,
        market_score,
        overall,
        direct_demand,
        direct_market,
        round((direct_demand + direct_market) / 2, 1) if is_direct_ready else None,
        technology_gate,
        momentum_state,
        momentum_growth,
        EvidenceReadiness.DIRECT_READY if is_direct_ready else EvidenceReadiness.PROVISIONAL,
        "COMPARABLE" if is_direct_ready else "PARTIAL_EVIDENCE",
        "SCORED",
        None,
    )


def _for_axis(evidence: tuple[ScoringEvidence, ...], axis: EvidenceAxis) -> tuple[ScoringEvidence, ...]:
    return tuple(item for item in evidence if item.axis is axis)


def _deduplicated_market(evidence: tuple[ScoringEvidence, ...]) -> tuple[ScoringEvidence, ...]:
    result: list[ScoringEvidence] = []
    seen: set[tuple[EvidenceStance, str]] = set()
    for item in evidence:
        if item.axis not in {EvidenceAxis.PRODUCT, EvidenceAxis.COMMITMENT}:
            continue
        identity = (item.stance, item.source_group)
        if identity not in seen:
            result.append(item)
            seen.add(identity)
    return tuple(result)


def _direct(evidence: tuple[ScoringEvidence, ...], *, allow_interested: bool = False) -> tuple[ScoringEvidence, ...]:
    roles = {SourceRole.THIRD_PARTY}
    if allow_interested:
        roles.add(SourceRole.INTERESTED)
    return tuple(item for item in evidence if item.source_role in roles)


def _technology_gate(evidence: tuple[ScoringEvidence, ...]) -> str:
    direct = _direct(evidence)
    if any(item.stance is EvidenceStance.SUPPORT for item in direct):
        return "PASS"
    if any(item.stance is EvidenceStance.COUNTER for item in direct):
        return "BLOCKED"
    return "HOLD"


def _strength(evidence: tuple[ScoringEvidence, ...]) -> float | None:
    supports = tuple(item for item in evidence if item.stance is EvidenceStance.SUPPORT)
    counters = tuple(item for item in evidence if item.stance is EvidenceStance.COUNTER)
    if not supports and not counters:
        return None
    support_weight = sum(_weight(item) for item in supports)
    counter_weight = sum(_weight(item) for item in counters)
    total_weight = support_weight + counter_weight
    if total_weight == 0:
        # Unrecognized independence or disclosure values mean the evidence cannot be
        # weighed. Absent weight is reported as unknown rather than converted to zero.
        return None
    net = (support_weight - counter_weight) / total_weight
    third_party_groups = {item.source_group for item in supports if item.source_role is SourceRole.THIRD_PARTY}
    volume = min(1.0, len(third_party_groups) / 3.0)
    return round(100 * (0.65 * (net + 1) / 2 + 0.35 * volume), 1)


def _weight(item: ScoringEvidence) -> float:
    return (
        INDEPENDENCE_WEIGHT.get(item.independence, 0.0)
        * DISCLOSURE_WEIGHT.get(item.disclosure, 0.0)
        * ROLE_WEIGHT[item.source_role]
    )

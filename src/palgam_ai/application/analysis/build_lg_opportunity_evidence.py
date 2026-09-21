"""Build auditable LG opportunity inputs from already collected public observations."""

from __future__ import annotations

from collections.abc import Iterable

from palgam_ai.domain.analysis.lg_opportunity import (
    InternalCheck,
    InternalCheckStatus,
    InternalCheckType,
    LgOpportunityScopeStatus,
)


def build_lg_opportunity_evidence(
    candidate_id: str,
    observations: Iterable[dict],
    *,
    expected_competitor_keys: Iterable[str],
    scope_status: LgOpportunityScopeStatus | str = LgOpportunityScopeStatus.IN_SCOPE,
) -> dict:
    """Build public LG evidence without turning an unreviewed absence into a gap."""

    rows = tuple(observations)
    competitor_keys = frozenset(expected_competitor_keys)
    scope = LgOpportunityScopeStatus(scope_status)
    if scope is not LgOpportunityScopeStatus.IN_SCOPE:
        _validate_out_of_scope(candidate_id, rows)
        return _out_of_scope_result(candidate_id, rows, scope)
    _validate(candidate_id, rows, competitor_keys)
    lg_rows = [row for row in rows if row["company_key"] == "lg"]
    competitors = [row for row in rows if row["company_key"] != "lg"]
    lg_complete = bool(lg_rows) and all(row["status"] == "CONFIRMED" for row in lg_rows)
    competitor_complete = (
        {row["company_key"] for row in competitors} == competitor_keys
        and all(row["status"] == "CONFIRMED" for row in competitors)
    )
    lg_has_capability = any(row["capability_match"] is True for row in lg_rows)
    competitors_all_have_capability = bool(competitors) and all(
        row["capability_match"] is True for row in competitors
    )
    confirmed_count = sum(row["status"] == "CONFIRMED" for row in rows)
    evidence_coverage = round(confirmed_count / (len(competitor_keys) + 1) * 100, 2)
    competitor_capability_coverage = (
        round(sum(row["capability_match"] is True for row in competitors) / len(competitor_keys) * 100, 2)
        if lg_complete and competitor_complete
        else None
    )

    technology_fit = 100.0 if lg_has_capability else None
    if not lg_complete or not competitor_complete:
        gap_status = "UNKNOWN"
        competitor_gap = None
    elif not lg_has_capability and competitors_all_have_capability:
        gap_status = "PROVISIONAL_GAP"
        competitor_gap = 100.0
    else:
        gap_status = "CONFIRMED"
        competitor_gap = 0.0

    lg_adjacency = 100.0 if lg_has_capability else 50.0 if lg_complete else None
    public_opportunity_score = public_opportunity_score_for_gap(
        competitor_gap,
        competitor_capability_coverage,
        gap_status,
        lg_has_capability=lg_has_capability,
    )

    related_products = [_public_item(row) for row in rows if row["kind"] == "product"]
    related_technologies = [_public_item(row) for row in rows if row["kind"] == "technology"]
    internal_checks = (
        InternalCheck(InternalCheckType.TARGET_CUSTOMER, InternalCheckStatus.HOLD),
        InternalCheck(InternalCheckType.SALES_CHANNEL, InternalCheckStatus.HOLD),
        InternalCheck(InternalCheckType.COST_STRUCTURE, InternalCheckStatus.HOLD),
        InternalCheck(InternalCheckType.DEVELOPMENT_EFFORT, InternalCheckStatus.HOLD),
        InternalCheck(InternalCheckType.STRATEGIC_PRIORITY, InternalCheckStatus.HOLD),
    )
    return {
        "candidate_id": candidate_id,
        "scopeStatus": scope,
        "technologyFit": technology_fit,
        "customerChannelFit": None,
        "portfolioFit": None,
        "competitorGap": competitor_gap,
        "competitorCapabilityCoverage": competitor_capability_coverage,
        "gapStatus": gap_status,
        "lgAdjacency": lg_adjacency,
        "evidenceCoverage": evidence_coverage,
        "publicOpportunityScore": public_opportunity_score,
        "publicOpportunityFormulaVersion": "competitor-capability-coverage-v2",
        "scoreStatus": gap_status,
        "executionReadiness": "HOLD",
        "judgment": "HOLD" if technology_fit is None else "공개 근거 일부 확인",
        "relatedProducts": related_products,
        "relatedTechnologies": related_technologies,
        "internalChecks": [item.as_response() for item in internal_checks],
    }


def public_opportunity_score_for_gap(
    competitor_gap: float | None,
    competitor_capability_coverage: float | None,
    gap_status: str,
    *,
    lg_has_capability: bool,
) -> float | None:
    """Return public O on a full 0–100 scale from completed capability evidence.

    A binary full-gap flag is preserved separately in ``competitorGap``.  O is
    the prevalence of this capability in the fixed four-company comparator set
    when LG has no direct match: 0, 25, 50, 75, or 100.  This avoids the former
    arbitrary 30-point ceiling while retaining ``null`` for incomplete evidence.
    """

    if gap_status == "PROVISIONAL_GAP":
        if competitor_gap != 100.0 or competitor_capability_coverage != 100.0 or lg_has_capability:
            raise ValueError("provisional gap requires four competitor matches and no LG direct match")
        return 100.0
    if gap_status == "CONFIRMED":
        if competitor_gap != 0.0 or competitor_capability_coverage is None:
            raise ValueError("confirmed public evidence requires a completed competitor coverage value")
        return 0.0 if lg_has_capability else competitor_capability_coverage
    if competitor_gap is not None or competitor_capability_coverage is not None:
        raise ValueError("incomplete public evidence must not retain gap or competitor coverage")
    return None


def _out_of_scope_result(
    candidate_id: str,
    rows: tuple[dict, ...],
    scope: LgOpportunityScopeStatus,
) -> dict:
    """Keep excluded frontier seeds visible without manufacturing a public O score."""

    reason = (
        "LG 공개 사업 영역 밖의 시드"
        if scope is LgOpportunityScopeStatus.OUT_OF_SCOPE
        else (
            "제품·모델 식별이 공식 원문으로 성립하지 않는 시드"
            if scope is LgOpportunityScopeStatus.INVALID_IDENTITY
            else "제품·모델 기능 비교가 성립하지 않는 시드"
        )
    )
    return {
        "candidate_id": candidate_id,
        "scopeStatus": scope,
        "technologyFit": None,
        "customerChannelFit": None,
        "portfolioFit": None,
        "competitorGap": None,
        "competitorCapabilityCoverage": None,
        "gapStatus": scope,
        "lgAdjacency": None,
        "evidenceCoverage": None,
        "publicOpportunityScore": None,
        "publicOpportunityFormulaVersion": "competitor-capability-coverage-v2",
        "scoreStatus": scope,
        "executionReadiness": "HOLD",
        "judgment": reason,
        "relatedProducts": [_public_item(row) for row in rows if row.get("kind") == "product"],
        "relatedTechnologies": [_public_item(row) for row in rows if row.get("kind") == "technology"],
        "internalChecks": [
            InternalCheck(
                InternalCheckType.STRATEGIC_PRIORITY,
                InternalCheckStatus.NOT_APPLICABLE,
                reason,
            ).as_response()
        ],
    }


def _validate(candidate_id: str, rows: tuple[dict, ...], competitor_keys: frozenset[str]) -> None:
    required = {
        "candidate_id",
        "capability_taxonomy",
        "company_key",
        "kind",
        "name",
        "status",
        "capability_match",
        "url",
        "retrieved_at",
        "document_sha256",
        "review_version",
    }
    for row in rows:
        if row.get("candidate_id") != candidate_id:
            raise ValueError("all observations must belong to the requested candidate")
        required_for_status = required - {"capability_match"}
        if row.get("status") == "UNKNOWN":
            required_for_status -= {"document_sha256"}
        missing = sorted(field for field in required_for_status if not row.get(field))
        if missing:
            raise ValueError(f"observation is missing required provenance: {', '.join(missing)}")
        if row["status"] not in {"CONFIRMED", "UNKNOWN"}:
            raise ValueError("public observations must be CONFIRMED or UNKNOWN")
        if row["company_key"] != "lg" and row["company_key"] not in competitor_keys:
            raise ValueError("observation company is outside the fixed comparator set")
        if row["status"] == "CONFIRMED" and not isinstance(row["capability_match"], bool):
            raise ValueError("confirmed observation requires a boolean capability_match verdict")
        if row["status"] == "UNKNOWN" and row["capability_match"] is not None:
            raise ValueError("unknown observation must not claim a capability match")
    if len(competitor_keys) != 4:
        raise ValueError("a fixed comparison group requires exactly four competitor keys")
    if "lg" in competitor_keys:
        raise ValueError("LG must not be included in competitor keys")


def _validate_out_of_scope(candidate_id: str, rows: tuple[dict, ...]) -> None:
    """Excluded seeds may retain collected provenance but never produce a gap."""

    for row in rows:
        if row.get("candidate_id") != candidate_id:
            raise ValueError("all observations must belong to the requested candidate")


def _public_item(row: dict) -> dict:
    return {"name": row["name"], "status": row["status"], "url": row["url"]}

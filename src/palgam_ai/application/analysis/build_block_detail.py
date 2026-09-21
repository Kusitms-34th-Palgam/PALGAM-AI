"""Build the compact block-detail payload used by the prototype modal.

This module composes already collected observations into a product-detail score.
It does not collect sources and it deliberately does not redefine the internal
five-axis investigation-priority ``block_analysis.overall_score``.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from palgam_ai.domain.analysis.lg_opportunity import InternalCheck


@dataclass(frozen=True, slots=True)
class AxisInput:
    name: str
    score: float | None
    reason: str
    tone: str


@dataclass(frozen=True, slots=True)
class EvidenceLinkInput:
    title: str
    date: str | None
    summary: str
    url: str


@dataclass(frozen=True, slots=True)
class MarketInput:
    name: str
    scope: str
    current_year: int | None
    current_size_usd_billion: float | None
    previous_year: int | None
    previous_size_usd_billion: float | None
    historical_cagr: float | None
    historical_cagr_note: str | None
    forecast_cagr: float | None
    size_score: float | None
    recent_growth_score: float | None
    forecast_growth_score: float | None
    source_name: str | None
    source_url: str | None
    score: float | None = None
    score_status: str = "partial"


@dataclass(frozen=True, slots=True)
class LgOpportunityInput:
    technology_fit: float | None
    customer_channel_fit: float | None
    portfolio_fit: float | None
    competitor_gap: float | None
    judgment: str
    business: str
    customer_task: str
    product_gap: str
    competitor_activity: str
    related_products: tuple[dict[str, str], ...]
    related_technologies: tuple[dict[str, str | None], ...]
    internal_checks: tuple[InternalCheck, ...]
    gap_status: str = "UNKNOWN"
    public_opportunity_score: float | None = None
    evidence_coverage: float | None = None
    score_status: str | None = None
    execution_readiness: str = "HOLD"
    scope_status: str = "IN_SCOPE"
    competitor_capability_coverage: float | None = None


@dataclass(frozen=True, slots=True)
class BlockDetailInput:
    block_id: str
    name: str
    business_type: str
    keywords: tuple[str, ...]
    summary: str
    customer_axes: tuple[AxisInput, ...]
    channels: tuple[str, ...]
    evidence: tuple[EvidenceLinkInput, ...]
    market: MarketInput
    lg: LgOpportunityInput


def block_detail_input_from_mapping(payload: Mapping[str, Any]) -> BlockDetailInput:
    """Parse the reviewed portable input fixture used by the prototype run."""

    market = payload["market"]
    lg = payload["lgOpportunity"]
    return BlockDetailInput(
        block_id=str(payload["id"]),
        name=str(payload["name"]),
        business_type=str(payload["businessType"]),
        keywords=tuple(str(value) for value in payload["keywords"]),
        summary=str(payload["summary"]),
        customer_axes=tuple(
            AxisInput(
                name=str(axis["name"]),
                score=float(axis["score"]) if axis.get("score") is not None else None,
                reason=str(axis["reason"]),
                tone=str(axis["tone"]),
            )
            for axis in payload["customerEvidence"]["axes"]
        ),
        channels=tuple(str(value) for value in payload["customerEvidence"]["channels"]),
        evidence=tuple(
            EvidenceLinkInput(
                title=str(item["title"]),
                date=str(item["date"]) if item.get("date") is not None else None,
                summary=str(item["summary"]),
                url=str(item["url"]),
            )
            for item in payload["customerEvidence"]["evidence"]
        ),
        market=MarketInput(
            name=str(market["name"]),
            scope=str(market["scope"]),
            current_year=int(market["currentYear"]) if market.get("currentYear") is not None else None,
            current_size_usd_billion=(
                float(market["currentSizeUsdBillion"])
                if market.get("currentSizeUsdBillion") is not None
                else None
            ),
            previous_year=int(market["previousYear"]) if market.get("previousYear") is not None else None,
            previous_size_usd_billion=(
                float(market["previousSizeUsdBillion"])
                if market.get("previousSizeUsdBillion") is not None
                else None
            ),
            historical_cagr=(
                float(market["historicalCagr"]) if market.get("historicalCagr") is not None else None
            ),
            historical_cagr_note=(
                str(market["historicalCagrNote"]) if market.get("historicalCagrNote") is not None else None
            ),
            forecast_cagr=float(market["forecastCagr"]) if market.get("forecastCagr") is not None else None,
            size_score=float(market["sizeScore"]) if market.get("sizeScore") is not None else None,
            recent_growth_score=(
                float(market["recentGrowthScore"]) if market.get("recentGrowthScore") is not None else None
            ),
            forecast_growth_score=(
                float(market["forecastGrowthScore"]) if market.get("forecastGrowthScore") is not None else None
            ),
            source_name=str(market["source"]["name"]) if market.get("source") else None,
            source_url=str(market["source"]["url"]) if market.get("source") else None,
            score=float(market["score"]) if market.get("score") is not None else None,
            score_status=str(market.get("scoreStatus", "partial")),
        ),
        lg=LgOpportunityInput(
            technology_fit=float(lg["technologyFit"]) if lg.get("technologyFit") is not None else None,
            customer_channel_fit=(
                float(lg["customerChannelFit"]) if lg.get("customerChannelFit") is not None else None
            ),
            portfolio_fit=float(lg["portfolioFit"]) if lg.get("portfolioFit") is not None else None,
            competitor_gap=float(lg["competitorGap"]) if lg.get("competitorGap") is not None else None,
            judgment=str(lg["judgment"]),
            business=str(lg["business"]),
            customer_task=str(lg["customerTask"]),
            product_gap=str(lg["productGap"]),
            competitor_activity=str(lg["competitorActivity"]),
            related_products=tuple(dict(item) for item in lg["relatedProducts"]),
            related_technologies=tuple(dict(item) for item in lg["relatedTechnologies"]),
            internal_checks=tuple(InternalCheck.from_mapping(value) for value in lg["internalChecks"]),
            gap_status=str(lg.get("gapStatus", "UNKNOWN")),
            public_opportunity_score=(
                float(lg["publicOpportunityScore"])
                if lg.get("publicOpportunityScore") is not None
                else None
            ),
            evidence_coverage=(
                float(lg["evidenceCoverage"]) if lg.get("evidenceCoverage") is not None else None
            ),
            score_status=str(lg["scoreStatus"]) if lg.get("scoreStatus") is not None else None,
            execution_readiness=str(lg.get("executionReadiness", "HOLD")),
            scope_status=str(lg.get("scopeStatus", "IN_SCOPE")),
            competitor_capability_coverage=(
                float(lg["competitorCapabilityCoverage"])
                if lg.get("competitorCapabilityCoverage") is not None
                else None
            ),
        ),
    )


def build_block_detail(data: BlockDetailInput) -> dict[str, Any]:
    """Return only the fields rendered by the prototype's detail modal."""

    if len(data.customer_axes) != 5:
        raise ValueError("customer opportunity requires exactly five evidence axes")
    _validate_lg_gap(data.lg)
    series_values = (
        data.market.previous_year,
        data.market.current_year,
        data.market.previous_size_usd_billion,
        data.market.current_size_usd_billion,
    )
    if any(value is not None for value in series_values) and not all(value is not None for value in series_values):
        raise ValueError("market series requires both years and both values")
    if all(value is not None for value in series_values):
        assert data.market.previous_year is not None and data.market.current_year is not None
        assert data.market.previous_size_usd_billion is not None
        assert data.market.current_size_usd_billion is not None
        if data.market.previous_year >= data.market.current_year:
            raise ValueError("market years must be chronological")
        if data.market.previous_size_usd_billion <= 0 or data.market.current_size_usd_billion < 0:
            raise ValueError("market sizes must have a positive base and non-negative current value")

    axis_scores = tuple(axis.score for axis in data.customer_axes)
    customer_score = _mean(axis_scores) if all(score is not None for score in axis_scores) else None
    recent_growth = None
    market_series: list[dict[str, int | float]] = []
    if all(value is not None for value in series_values):
        assert data.market.previous_year is not None and data.market.current_year is not None
        assert data.market.previous_size_usd_billion is not None
        assert data.market.current_size_usd_billion is not None
        recent_growth = round(
            (data.market.current_size_usd_billion / data.market.previous_size_usd_billion - 1) * 100,
            2,
        )
        market_series = [
            {"year": data.market.previous_year, "value": data.market.previous_size_usd_billion},
            {"year": data.market.current_year, "value": data.market.current_size_usd_billion},
        ]
    market_score = data.market.score
    lg_score = data.lg.public_opportunity_score
    overall_components = (customer_score, market_score, lg_score)
    overall_score = _mean(overall_components) if all(score is not None for score in overall_components) else None

    return {
        "id": data.block_id,
        "name": data.name,
        "businessType": data.business_type,
        "keywords": list(data.keywords),
        "overall": {
            "score": overall_score,
            "status": "잠정평가" if overall_score is not None else "평가 중",
            "metric": "제품 종합 잠정평가",
            "summary": data.summary,
        },
        "customerEvidence": {
            "score": customer_score,
            "axes": [
                {"name": axis.name, "score": axis.score, "reason": axis.reason, "tone": axis.tone}
                for axis in data.customer_axes
            ],
            "channels": list(data.channels),
            "evidence": [
                {
                    "title": item.title,
                    "date": item.date,
                    "summary": item.summary,
                    "url": item.url,
                }
                for item in data.evidence
            ],
        },
        "market": {
            "score": market_score,
            "scoreStatus": data.market.score_status,
            "name": data.market.name,
            "scope": data.market.scope,
            "currentSize": {
                "year": data.market.current_year,
                "value": data.market.current_size_usd_billion,
                "unit": "USD_BILLION",
            },
            "historicalCagr": data.market.historical_cagr,
            "historicalCagrNote": data.market.historical_cagr_note,
            "recentGrowth": recent_growth,
            "recentGrowthPeriod": (
                f"{data.market.previous_year}-{data.market.current_year}" if recent_growth is not None else None
            ),
            "forecastCagr": data.market.forecast_cagr,
            "series": market_series,
            "source": (
                {"name": data.market.source_name, "url": data.market.source_url}
                if data.market.source_name and data.market.source_url
                else None
            ),
        },
        "lgOpportunity": {
            "score": lg_score,
            "competitorGap": data.lg.competitor_gap,
            "competitorCapabilityCoverage": data.lg.competitor_capability_coverage,
            "gapStatus": data.lg.gap_status,
            "publicOpportunityScore": data.lg.public_opportunity_score,
            "evidenceCoverage": data.lg.evidence_coverage,
            "scoreStatus": data.lg.score_status or data.lg.gap_status,
            "executionReadiness": data.lg.execution_readiness,
            "scopeStatus": data.lg.scope_status,
            "judgment": data.lg.judgment,
            "technologyFit": data.lg.technology_fit,
            "customerChannelFit": data.lg.customer_channel_fit,
            "portfolioFit": data.lg.portfolio_fit,
            "business": data.lg.business,
            "customerTask": data.lg.customer_task,
            "productGap": data.lg.product_gap,
            "competitorActivity": data.lg.competitor_activity,
            "relatedProducts": list(data.lg.related_products),
            "relatedTechnologies": list(data.lg.related_technologies),
            "internalChecks": [item.as_response() for item in data.lg.internal_checks],
        },
    }


def _mean(values: Any) -> float:
    materialized = tuple(values)
    if not materialized:
        raise ValueError("at least one score is required")
    if any(value is None for value in materialized):
        raise ValueError("all scores must be present")
    if any(not 0 <= value <= 100 for value in materialized):
        raise ValueError("scores must be between 0 and 100")
    return round(sum(materialized) / len(materialized), 2)


def _validate_lg_gap(lg: LgOpportunityInput) -> None:
    if lg.scope_status not in {"IN_SCOPE", "OUT_OF_SCOPE", "INVALID_IDENTITY", "NOT_COMPARABLE"}:
        raise ValueError("lg scope status must be a supported LG-opportunity scope")
    if lg.gap_status not in {
        "UNKNOWN",
        "PROVISIONAL_GAP",
        "CONFIRMED",
        "OUT_OF_SCOPE",
        "INVALID_IDENTITY",
        "NOT_COMPARABLE",
    }:
        raise ValueError("lg gap status must be a supported public-evidence status")
    expected_gap = {
        "UNKNOWN": None,
        "PROVISIONAL_GAP": 100.0,
        "CONFIRMED": 0.0,
        "OUT_OF_SCOPE": None,
        "INVALID_IDENTITY": None,
        "NOT_COMPARABLE": None,
    }[lg.gap_status]
    if lg.competitor_gap != expected_gap:
        raise ValueError("lg competitor gap must match its gap status")
    expected_public_score = {
        "UNKNOWN": None,
        "PROVISIONAL_GAP": 100.0,
        "CONFIRMED": 0.0,
        "OUT_OF_SCOPE": None,
        "INVALID_IDENTITY": None,
        "NOT_COMPARABLE": None,
    }[lg.gap_status]
    if lg.public_opportunity_score is not None and lg.public_opportunity_score != expected_public_score:
        if lg.gap_status != "CONFIRMED" or lg.competitor_capability_coverage is None:
            raise ValueError("public opportunity score must match its public-evidence status")
        expected_public_score = 0.0 if lg.technology_fit == 100.0 else lg.competitor_capability_coverage
        if lg.public_opportunity_score != expected_public_score:
            raise ValueError("public opportunity score must match its public-evidence status")
    if lg.scope_status == "IN_SCOPE" and lg.gap_status in {
        "OUT_OF_SCOPE",
        "INVALID_IDENTITY",
        "NOT_COMPARABLE",
    }:
        raise ValueError("in-scope LG opportunity cannot have an excluded gap status")
    if lg.scope_status != "IN_SCOPE" and lg.gap_status != lg.scope_status:
        raise ValueError("excluded LG opportunity must use its scope status as gap status")

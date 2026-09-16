"""Compute positioning coordinates from already-collected company observations."""

from __future__ import annotations

import math
from collections.abc import Iterable

from palgam_ai.domain.trend.competitive_positioning import (
    ActivityStatus,
    CompetitivePosition,
    CompetitiveSeed,
    MetricObservation,
    PositioningBasis,
    PositioningMetric,
    PositioningScale,
    PositionStatus,
    ScopeStatus,
)

PATENT_WEIGHT = 0.40
PRODUCT_WEIGHT = 0.25
NEWS_WEIGHT = 0.35
PILOT_SCALE = PositioningScale(patent=20, news=50)
FULL_BASIS = PositioningBasis()
METRIC_WEIGHTS = (
    (PositioningMetric.PATENT, PATENT_WEIGHT),
    (PositioningMetric.PRODUCT, PRODUCT_WEIGHT),
    (PositioningMetric.NEWS, NEWS_WEIGHT),
)
_METRIC_NAMES = ("patent", "product", "news")


def score_position(
    seed: CompetitiveSeed,
    *,
    scale: PositioningScale = PILOT_SCALE,
    basis: PositioningBasis = FULL_BASIS,
) -> CompetitivePosition:
    """Compute X/Y for an in-scope five-company set over the declared metric basis.

    A metric outside the basis was not collected by this run at all, so it is
    removed from both axes and the remaining weights are renormalised. That is
    not the same as observing zero activity, so the excluded weight is reported
    and the status records that the basis was narrower than the full 3C set.
    A metric inside the basis must still be fully observed; an incomplete one
    keeps the seed at PARTIAL rather than turning a gap into a zero.
    """

    if seed.scope_status is ScopeStatus.NOT_COMPARABLE:
        return _empty(
            PositionStatus.NOT_COMPARABLE,
            "product, manufacturer, or competitor set is not identifiable",
            basis,
        )
    if seed.scope_status is ScopeStatus.OUT_OF_SCOPE:
        return _empty(PositionStatus.OUT_OF_SCOPE, "seed is outside LG's assigned business scope", basis)
    assert seed.companies is not None
    incomplete = _first_incomplete(seed, basis)
    if incomplete:
        return _empty(PositionStatus.PARTIAL, incomplete, basis)

    companies = {item.company: item for item in seed.activity}
    lg = companies[seed.companies.lg]
    competitors = tuple(companies[name] for name in seed.companies.competitors)
    metrics = (
        _metric(lg.patents, (item.patents for item in competitors), PATENT_WEIGHT, scale.patent, logarithmic=True)
        if basis.covers(PositioningMetric.PATENT)
        else (None, None, PATENT_WEIGHT, False),
        _metric(lg.products, (item.products for item in competitors), PRODUCT_WEIGHT, None, logarithmic=False)
        if basis.covers(PositioningMetric.PRODUCT)
        else (None, None, PRODUCT_WEIGHT, False),
        _metric(lg.news, (item.news for item in competitors), NEWS_WEIGHT, scale.news, logarithmic=True)
        if basis.covers(PositioningMetric.NEWS)
        else (None, None, NEWS_WEIGHT, False),
    )
    basis_weight = _basis_weight(basis)
    ready = PositionStatus.READY if basis.is_complete else PositionStatus.READY_PARTIAL_BASIS
    active = tuple(metric for metric in metrics if metric[0] is not None)
    if not active:
        return CompetitivePosition(
            PositionStatus.LOW_ACTIVITY,
            None,
            None,
            None,
            None,
            None,
            None,
            0.0,
            None,
            "no company has measured activity",
            basis.metrics,
            basis_weight,
        )
    active_weight = sum(metric[2] for metric in active)
    market_activity = sum(metric[0] * metric[2] for metric in active) / active_weight
    activities = tuple(round(metric[0], 2) if metric[0] is not None else None for metric in metrics)
    gaps = tuple(round(metric[1], 4) if metric[1] is not None else None for metric in metrics)
    if market_activity < scale.minimum_market_activity:
        return CompetitivePosition(
            PositionStatus.LOW_ACTIVITY,
            *activities,
            *gaps,
            round(market_activity, 2),
            None,
            f"market activity {market_activity:.2f} is below {scale.minimum_market_activity:.2f}",
            basis.metrics,
            basis_weight,
        )
    gap_metrics = tuple(metric for metric in active if metric[1] is not None)
    gap_weight = sum(metric[2] for metric in gap_metrics)
    deficit = 100 * sum(metric[1] * metric[2] for metric in gap_metrics) / gap_weight if gap_weight else None
    # A deficit needs a competitor benchmark. When the four competitors show no
    # activity for a metric, LG is not behind anyone on it, so the deficit is a
    # real zero rather than a missing value. That reading is still relative to
    # the current query, so the reason records which metric had no benchmark.
    hollow = tuple(name for name, metric in zip(_METRIC_NAMES, metrics, strict=True) if metric[3])
    note = ("deficit benchmark is zero for: " + ", ".join(hollow)) if hollow else None
    return CompetitivePosition(
        ready,
        *activities,
        *gaps,
        round(market_activity, 2),
        round(deficit, 2) if deficit is not None else None,
        note,
        basis.metrics,
        basis_weight,
    )


def _metric(
    lg: MetricObservation,
    competitors: Iterable[MetricObservation],
    weight: float,
    scale: float | None,
    *,
    logarithmic: bool,
) -> tuple[float | None, float | None, float, bool]:
    readings = tuple(competitors)
    competitor_total = sum(item.value or 0 for item in readings)
    lg_value = lg.value or 0
    if not lg_value and not competitor_total:
        return None, None, weight, False
    activity = (
        100 * competitor_total / 4
        if not logarithmic
        else min(100.0, 100 * math.log1p(competitor_total) / math.log1p(scale or 1))
    )
    competitor_deficit_total = sum(item.deficit_reading or 0 for item in readings)
    lg_deficit_reading = lg.deficit_reading or 0
    if competitor_deficit_total:
        return activity, max(0.0, 1 - lg_deficit_reading / (competitor_deficit_total / 4)), weight, False
    return activity, 0.0, weight, True


def _basis_weight(basis: PositioningBasis) -> float:
    return round(sum(weight for metric, weight in METRIC_WEIGHTS if basis.covers(metric)), 4)


def _first_incomplete(seed: CompetitiveSeed, basis: PositioningBasis) -> str | None:
    for item in seed.activity:
        readings = (
            ("patent", PositioningMetric.PATENT, item.patents),
            ("product", PositioningMetric.PRODUCT, item.products),
            ("news", PositioningMetric.NEWS, item.news),
        )
        for metric, declared, observation in readings:
            if not basis.covers(declared):
                continue
            if observation.status not in {ActivityStatus.COLLECTED, ActivityStatus.EMPTY}:
                return f"{item.company} {metric} activity is {observation.status}"
    return None


def _empty(status: PositionStatus, reason: str, basis: PositioningBasis) -> CompetitivePosition:
    return CompetitivePosition(
        status, None, None, None, None, None, None, None, None, reason, basis.metrics, _basis_weight(basis)
    )

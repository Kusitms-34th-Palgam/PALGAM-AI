from __future__ import annotations

import pytest

from palgam_ai.application.trend.score_competitive_positioning import score_position
from palgam_ai.domain.trend.competitive_positioning import (
    ActivityStatus,
    BusinessDivision,
    CompanyActivity,
    CompanySet,
    CompetitiveSeed,
    MetricObservation,
    PositioningBasis,
    PositioningMetric,
    PositioningScale,
    PositionStatus,
    ScopeStatus,
)


def observation(value: int | None, status: ActivityStatus = ActivityStatus.COLLECTED) -> MetricObservation:
    return MetricObservation(value=value, status=status)


def test_business_division_codes_match_the_shared_be_contract() -> None:
    assert {division.value for division in BusinessDivision} == {
        "LIVING_SOLUTION",
        "KITCHEN_SOLUTION",
        "BUILTIN_COOKING",
        "COMPONENT_SOLUTION",
    }


def test_status_vocabulary_matches_the_shared_be_contract() -> None:
    assert {status.value for status in ActivityStatus} == {
        "COLLECTED",
        "EMPTY",
        "PARTIAL",
        "NOT_CONFIGURED",
        "AUTH_REQUIRED",
        "RATE_LIMITED",
        "ACCESS_BLOCKED",
        "FAILED",
        "ALIAS_UNVERIFIED",
    }


def seed(*, product_lg: int = 0, activity_status: ActivityStatus = ActivityStatus.COLLECTED) -> CompetitiveSeed:
    values = (2, product_lg, 5) if activity_status is ActivityStatus.COLLECTED else (None, None, None)
    return CompetitiveSeed(
        seed_id="robot-arm-vacuum",
        title="기계팔 로봇청소기",
        category="robot_vacuum",
        companies=CompanySet(lg="LG", competitors=("Samsung", "Roborock", "Dreame", "Ecovacs")),
        activity=(
            CompanyActivity("LG", *(observation(value, activity_status) for value in values)),
            CompanyActivity("Samsung", observation(4), observation(1), observation(11)),
            CompanyActivity("Roborock", observation(8), observation(1), observation(24)),
            CompanyActivity("Dreame", observation(6), observation(1), observation(18)),
            CompanyActivity("Ecovacs", observation(2), observation(1), observation(7)),
        ),
    )


def test_score_uses_four_competitor_average_and_four_product_denominator() -> None:
    score = score_position(seed())

    assert score.status is PositionStatus.READY
    assert score.patent_activity == 100.0
    assert score.product_activity == 100.0
    assert score.news_activity == 100.0
    assert score.patent_gap == 0.6
    assert score.product_gap == 1.0
    assert score.news_gap == 0.6667
    assert score.market_activity_x == 100.0
    assert score.lg_deficit_y == 72.33


def test_equal_lg_and_four_competitor_activity_is_not_white_space() -> None:
    equal_activity = CompetitiveSeed(
        seed_id="equal-activity",
        title="동일 활동 후보",
        category="test",
        companies=CompanySet(lg="LG", competitors=("A", "B", "C", "D")),
        activity=tuple(
            CompanyActivity(company, observation(10), observation(1), observation(10))
            for company in ("LG", "A", "B", "C", "D")
        ),
    )

    score = score_position(equal_activity)

    assert score.status is PositionStatus.READY
    assert score.lg_deficit_y == 0.0


def test_missing_measurement_is_partial_not_zero() -> None:
    score = score_position(seed(activity_status=ActivityStatus.NOT_CONFIGURED))

    assert score.status is PositionStatus.PARTIAL
    assert score.market_activity_x is None
    assert score.lg_deficit_y is None
    assert score.reason == "LG patent activity is NOT_CONFIGURED"


def test_x_below_twenty_hides_y() -> None:
    low_activity = CompetitiveSeed(
        seed_id="low-activity",
        title="저활동 후보",
        category="test",
        companies=CompanySet(lg="LG", competitors=("A", "B", "C", "D")),
        activity=(
            CompanyActivity("LG", observation(0), observation(0), observation(0)),
            CompanyActivity("A", observation(0), observation(0), observation(1)),
            CompanyActivity("B", observation(0), observation(0), observation(0)),
            CompanyActivity("C", observation(0), observation(0), observation(0)),
            CompanyActivity("D", observation(0), observation(0), observation(0)),
        ),
    )

    score = score_position(low_activity, scale=PositioningScale(patent=20, news=50))

    assert score.status is PositionStatus.LOW_ACTIVITY
    assert score.market_activity_x == 17.63
    assert score.lg_deficit_y is None


def test_not_comparable_seed_never_creates_a_coordinate() -> None:
    seed_without_company_set = CompetitiveSeed(
        seed_id="art-vending",
        title="소액 아트 자판기",
        category="not_comparable",
        companies=None,
        activity=(),
        scope_status=ScopeStatus.NOT_COMPARABLE,
    )

    score = score_position(seed_without_company_set)

    assert score.status is PositionStatus.NOT_COMPARABLE
    assert score.market_activity_x is None


def test_product_activity_rejects_counts_instead_of_silently_changing_the_denominator() -> None:
    with pytest.raises(ValueError, match="official-lineup"):
        CompanyActivity("LG", observation(0), observation(2), observation(0))


NEWS_ONLY = PositioningBasis(metrics=(PositioningMetric.NEWS,))


def news_only_seed() -> CompetitiveSeed:
    unmeasured = MetricObservation(value=None, status=ActivityStatus.NOT_CONFIGURED)
    return CompetitiveSeed(
        seed_id="news-only",
        title="뉴스만 측정한 후보",
        category="test",
        companies=CompanySet(lg="LG", competitors=("A", "B", "C", "D")),
        activity=(
            CompanyActivity("LG", unmeasured, unmeasured, observation(5)),
            CompanyActivity("A", unmeasured, unmeasured, observation(11)),
            CompanyActivity("B", unmeasured, unmeasured, observation(24)),
            CompanyActivity("C", unmeasured, unmeasured, observation(18)),
            CompanyActivity("D", unmeasured, unmeasured, observation(7)),
        ),
    )


def test_declared_narrow_basis_publishes_a_coordinate_without_zeroing_the_missing_metrics() -> None:
    score = score_position(news_only_seed(), basis=NEWS_ONLY)

    assert score.status is PositionStatus.READY_PARTIAL_BASIS
    assert score.basis == (PositioningMetric.NEWS,)
    assert score.basis_weight == 0.35
    assert score.patent_activity is None
    assert score.product_activity is None
    assert score.market_activity_x == 100.0
    assert score.lg_deficit_y == 66.67


def test_the_same_seed_stays_partial_when_the_run_claims_the_full_basis() -> None:
    score = score_position(news_only_seed())

    assert score.status is PositionStatus.PARTIAL
    assert score.market_activity_x is None
    assert score.basis_weight == 1.0


def test_a_metric_inside_the_declared_basis_must_still_be_observed() -> None:
    unmeasured = MetricObservation(value=None, status=ActivityStatus.RATE_LIMITED)
    seed_with_missing_news = CompetitiveSeed(
        seed_id="news-missing",
        title="뉴스 수집 실패",
        category="test",
        companies=CompanySet(lg="LG", competitors=("A", "B", "C", "D")),
        activity=tuple(
            CompanyActivity(company, unmeasured, unmeasured, unmeasured)
            for company in ("LG", "A", "B", "C", "D")
        ),
    )

    score = score_position(seed_with_missing_news, basis=NEWS_ONLY)

    assert score.status is PositionStatus.PARTIAL
    assert score.market_activity_x is None
    assert score.reason == "LG news activity is RATE_LIMITED"


def test_full_basis_result_is_still_labelled_ready_and_carries_the_whole_weight() -> None:
    score = score_position(seed())

    assert score.status is PositionStatus.READY
    assert score.basis_weight == 1.0
    assert len(score.basis) == 3


def test_a_basis_cannot_be_empty_or_repeat_a_metric() -> None:
    with pytest.raises(ValueError, match="at least one metric"):
        PositioningBasis(metrics=())
    with pytest.raises(ValueError, match="repeat a metric"):
        PositioningBasis(metrics=(PositioningMetric.NEWS, PositioningMetric.NEWS))


def test_deficit_is_measured_at_feature_specificity_while_activity_stays_category_wide() -> None:
    unmeasured = MetricObservation(value=None, status=ActivityStatus.NOT_CONFIGURED)
    split = CompetitiveSeed(
        seed_id="split-readings",
        title="카테고리 활동과 기능 결핍을 분리한 후보",
        category="test",
        companies=CompanySet(lg="LG", competitors=("A", "B", "C", "D")),
        activity=(
            # LG is busy in the category but ships none of the specific feature.
            CompanyActivity("LG", unmeasured, unmeasured, MetricObservation(400, ActivityStatus.COLLECTED, 0)),
            CompanyActivity("A", unmeasured, unmeasured, MetricObservation(100, ActivityStatus.COLLECTED, 20)),
            CompanyActivity("B", unmeasured, unmeasured, MetricObservation(100, ActivityStatus.COLLECTED, 20)),
            CompanyActivity("C", unmeasured, unmeasured, MetricObservation(100, ActivityStatus.COLLECTED, 20)),
            CompanyActivity("D", unmeasured, unmeasured, MetricObservation(100, ActivityStatus.COLLECTED, 20)),
        ),
    )

    score = score_position(split, basis=NEWS_ONLY, scale=PositioningScale(patent=20, news=400))

    assert score.status is PositionStatus.READY_PARTIAL_BASIS
    # Category volume drives X, so the busy category still reads as active.
    assert score.market_activity_x == 100.0
    # The feature reading drives Y, so LG's category volume cannot hide the gap.
    assert score.lg_deficit_y == 100.0


def test_a_deficit_reading_cannot_be_attached_to_an_uncollected_observation() -> None:
    with pytest.raises(ValueError, match="deficit reading requires"):
        MetricObservation(value=None, status=ActivityStatus.RATE_LIMITED, gap_value=3)


def test_no_competitor_benchmark_is_a_zero_deficit_that_says_so_rather_than_a_blank() -> None:
    unmeasured = MetricObservation(value=None, status=ActivityStatus.NOT_CONFIGURED)
    nobody_ships_the_feature = CompetitiveSeed(
        seed_id="hollow-benchmark",
        title="경쟁사도 그 기능을 안 하는 후보",
        category="test",
        companies=CompanySet(lg="LG", competitors=("A", "B", "C", "D")),
        activity=tuple(
            CompanyActivity(company, unmeasured, unmeasured, MetricObservation(120, ActivityStatus.COLLECTED, 0))
            for company in ("LG", "A", "B", "C", "D")
        ),
    )

    score = score_position(
        nobody_ships_the_feature, basis=NEWS_ONLY, scale=PositioningScale(patent=20, news=400)
    )

    assert score.status is PositionStatus.READY_PARTIAL_BASIS
    assert score.lg_deficit_y == 0.0
    assert score.reason == "deficit benchmark is zero for: news"


def test_unverified_applicant_alias_blocks_the_coordinate_without_calling_it_a_failure() -> None:
    unverified = MetricObservation(value=None, status=ActivityStatus.ALIAS_UNVERIFIED)
    unknown_applicant = CompetitiveSeed(
        seed_id="alias-unverified",
        title="출원인 별칭이 확인되지 않은 후보",
        category="test",
        companies=CompanySet(lg="LG", competitors=("A", "B", "C", "D")),
        activity=tuple(
            CompanyActivity(company, unverified, observation(0), observation(5))
            for company in ("LG", "A", "B", "C", "D")
        ),
    )

    score = score_position(unknown_applicant)

    assert score.status is PositionStatus.PARTIAL
    assert score.reason is not None
    assert "ALIAS_UNVERIFIED" in score.reason


def test_a_collected_reading_may_carry_zero_attributed_articles() -> None:
    attributed_nothing = MetricObservation(value=0, status=ActivityStatus.COLLECTED)

    assert attributed_nothing.status is ActivityStatus.COLLECTED
    assert attributed_nothing.value == 0
    assert attributed_nothing.deficit_reading == 0

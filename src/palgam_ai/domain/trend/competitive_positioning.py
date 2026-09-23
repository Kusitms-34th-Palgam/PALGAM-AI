"""Deterministic contracts for four-competitor relative positioning."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class ActivityStatus(StrEnum):
    COLLECTED = "COLLECTED"
    EMPTY = "EMPTY"
    PARTIAL = "PARTIAL"
    NOT_CONFIGURED = "NOT_CONFIGURED"
    AUTH_REQUIRED = "AUTH_REQUIRED"
    RATE_LIMITED = "RATE_LIMITED"
    ACCESS_BLOCKED = "ACCESS_BLOCKED"
    FAILED = "FAILED"
    # A patent search answers zero for an applicant that does not exist, so an
    # unverified applicant alias is not an observation of zero and not a call
    # failure either. Collapsing it into FAILED would hide why the reading is
    # missing and make the seed look like an outage.
    ALIAS_UNVERIFIED = "ALIAS_UNVERIFIED"


class PositionStatus(StrEnum):
    READY = "READY"
    READY_PARTIAL_BASIS = "READY_PARTIAL_BASIS"
    PARTIAL = "PARTIAL"
    LOW_ACTIVITY = "LOW_ACTIVITY"
    OUT_OF_SCOPE = "OUT_OF_SCOPE"
    NOT_COMPARABLE = "NOT_COMPARABLE"


class PositioningMetric(StrEnum):
    PATENT = "PATENT"
    PRODUCT = "PRODUCT"
    NEWS = "NEWS"


class ScopeStatus(StrEnum):
    IN_SCOPE = "IN_SCOPE"
    OUT_OF_SCOPE = "OUT_OF_SCOPE"
    NOT_COMPARABLE = "NOT_COMPARABLE"


class BusinessDivision(StrEnum):
    LIVING_SOLUTION = "LIVING_SOLUTION"
    KITCHEN_SOLUTION = "KITCHEN_SOLUTION"
    BUILTIN_COOKING = "BUILTIN_COOKING"
    COMPONENT_SOLUTION = "COMPONENT_SOLUTION"


@dataclass(frozen=True, slots=True)
class MetricObservation:
    value: int | None
    status: ActivityStatus
    gap_value: int | None = None

    def __post_init__(self) -> None:
        if self.status in {ActivityStatus.COLLECTED, ActivityStatus.EMPTY} and self.value is None:
            raise ValueError("a collected or empty observation requires a value")
        if self.status not in {ActivityStatus.COLLECTED, ActivityStatus.EMPTY} and self.value is not None:
            raise ValueError("an incomplete observation must not carry a numeric value")
        if self.value is not None and self.value < 0:
            raise ValueError("activity cannot be negative")
        # The market-activity axis and the LG-deficit axis can be measured at
        # different query specificity: how busy the category is, versus whether
        # LG ships the specific capability. When a source separates the two, the
        # deficit reading is kept here instead of overwriting the activity value.
        if self.gap_value is not None:
            if self.value is None:
                raise ValueError("a deficit reading requires a collected activity reading")
            if self.gap_value < 0:
                raise ValueError("activity cannot be negative")

    @property
    def deficit_reading(self) -> int | None:
        return self.value if self.gap_value is None else self.gap_value


@dataclass(frozen=True, slots=True)
class CompanySet:
    lg: str
    competitors: tuple[str, str, str, str]

    def __post_init__(self) -> None:
        companies = (self.lg, *self.competitors)
        if len(set(companies)) != 5 or any(not company.strip() for company in companies):
            raise ValueError("a positioning set requires LG and four distinct competitors")


@dataclass(frozen=True, slots=True)
class CompanyActivity:
    company: str
    patents: MetricObservation
    products: MetricObservation
    news: MetricObservation

    def __post_init__(self) -> None:
        if self.products.value not in {None, 0, 1}:
            raise ValueError("product activity must be official-lineup presence (0 or 1)")


@dataclass(frozen=True, slots=True)
class CompetitiveSeed:
    seed_id: str
    title: str
    category: str
    companies: CompanySet | None
    activity: tuple[CompanyActivity, ...]
    scope_status: ScopeStatus = ScopeStatus.IN_SCOPE
    business_division: BusinessDivision | None = None

    def __post_init__(self) -> None:
        if self.scope_status is ScopeStatus.NOT_COMPARABLE:
            if self.companies is not None or self.activity:
                raise ValueError("a not-comparable seed cannot carry company activity")
            return
        if self.companies is None:
            raise ValueError("an in-scope seed requires a company set")
        expected = {self.companies.lg, *self.companies.competitors}
        actual = {item.company for item in self.activity}
        if actual != expected or len(self.activity) != 5:
            raise ValueError("activity must contain exactly the configured five companies")


@dataclass(frozen=True, slots=True)
class PositioningScale:
    patent: float
    news: float
    minimum_market_activity: float = 20.0

    def __post_init__(self) -> None:
        if self.patent <= 0 or self.news <= 0:
            raise ValueError("normalization scales must be positive")
        if not 0 <= self.minimum_market_activity <= 100:
            raise ValueError("minimum market activity must be in 0..100")


@dataclass(frozen=True, slots=True)
class PositioningBasis:
    """The metrics a run declares it actually measured.

    A source that has not been collected at all — an unapproved patent API, for
    example — is different from a metric that was measured and came back empty.
    Declaring the basis lets a run publish a coordinate from what it measured
    without silently substituting zero for what it did not. The excluded weight
    is reported so a narrow-basis coordinate can never be read as a full 3C one.
    """

    metrics: tuple[PositioningMetric, ...] = (
        PositioningMetric.PATENT,
        PositioningMetric.PRODUCT,
        PositioningMetric.NEWS,
    )

    def __post_init__(self) -> None:
        if not self.metrics:
            raise ValueError("a positioning basis requires at least one metric")
        if len(set(self.metrics)) != len(self.metrics):
            raise ValueError("a positioning basis cannot repeat a metric")

    def covers(self, metric: PositioningMetric) -> bool:
        return metric in self.metrics

    @property
    def is_complete(self) -> bool:
        return len(self.metrics) == len(PositioningMetric)


@dataclass(frozen=True, slots=True)
class CompetitivePosition:
    status: PositionStatus
    patent_activity: float | None
    product_activity: float | None
    news_activity: float | None
    patent_gap: float | None
    product_gap: float | None
    news_gap: float | None
    market_activity_x: float | None
    lg_deficit_y: float | None
    reason: str | None
    basis: tuple[PositioningMetric, ...] = (
        PositioningMetric.PATENT,
        PositioningMetric.PRODUCT,
        PositioningMetric.NEWS,
    )
    basis_weight: float = 1.0

"""수집된 관측을 3C 포지셔닝 좌표로 확정한다.

이 러너는 새 값을 수집하지 않는다. 이미 저장된 관측 파일만 읽어 도메인 계산기에
넣고, 실행 단위로 어떤 지표를 실제로 측정했는지(basis)를 선언해 결과에 남긴다.

basis 는 시드마다 다르게 정하지 않는다. 한 시드에서만 특허가 있고 다른 시드에는
없다면 두 좌표는 서로 다른 축을 가진 셈이라 같은 지도에 올릴 수 없다. 따라서
모든 비교 대상 시드와 5개사 전부에서 사용 가능한 지표만 basis 에 포함한다.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from palgam_ai.application.trend.score_competitive_positioning import (  # noqa: E402
    METRIC_WEIGHTS,
    score_position,
)
from palgam_ai.domain.trend.competitive_positioning import (  # noqa: E402
    ActivityStatus,
    CompanyActivity,
    CompanySet,
    CompetitiveSeed,
    MetricObservation,
    PositioningBasis,
    PositioningMetric,
    PositioningScale,
    ScopeStatus,
)

SEEDS_CONFIG = ROOT / "config" / "competitive-sets-v2.json"
DATA_DIR = ROOT / "data" / "research" / "competitive-positioning"
USABLE = {ActivityStatus.COLLECTED, ActivityStatus.EMPTY}

UNMEASURED = MetricObservation(value=None, status=ActivityStatus.NOT_CONFIGURED)


def activity_status(raw: object) -> ActivityStatus:
    """저장된 상태 문자열을 상태 어휘 9종 그대로 읽는다.

    부분 매핑표를 두고 나머지를 FAILED 로 떨어뜨리면 새 상태가 생길 때마다 조용히
    실패로 뭉개진다. ALIAS_UNVERIFIED 가 그렇게 사라졌었다. 어휘 밖의 값은 읽는
    쪽이 해석할 수 있는 값이 아니므로 뭉개지 않고 실행을 멈춘다.

    상태 키가 아예 없는 것은 실패가 아니라 그 지표를 이 실행이 관측하지 않았다는
    뜻이므로 NOT_CONFIGURED 다.
    """

    if raw is None:
        return ActivityStatus.NOT_CONFIGURED
    try:
        return ActivityStatus(str(raw).upper())
    except ValueError:
        raise SystemExit("관측 상태 '" + str(raw) + "' 는 상태 어휘 9종이 아니다") from None


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def newest(pattern: str) -> Path | None:
    found = sorted(DATA_DIR.glob(pattern))
    return found[-1] if found else None


def percentile(values: list[float], fraction: float) -> float:
    """Linear interpolation, pinned so a normalization cap stays reproducible."""

    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = fraction * (len(ordered) - 1)
    low, high = math.floor(position), math.ceil(position)
    if low == high:
        return ordered[low]
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


ATTRIBUTION_FIELDS = {
    "strict": "count_attributed_strict",
    "token": "count_attributed",
    "loose": "count_attributed_loose",
}


def news_observation(record: dict, field: str) -> MetricObservation:
    """Category volume drives market activity; the feature reading drives the gap."""

    category = record.get("category") or {}
    feature = record.get("feature") or {}
    category_status = activity_status(category.get("status"))
    feature_status = activity_status(feature.get("status"))
    if category_status not in USABLE:
        return MetricObservation(value=None, status=category_status)
    if feature_status not in USABLE:
        # An activity reading alone cannot produce a deficit, so the metric stays
        # unusable instead of borrowing the category number for the gap.
        return MetricObservation(value=None, status=feature_status)
    return MetricObservation(
        value=int(category.get(field) or 0),
        status=category_status,
        gap_value=int(feature.get(field) or 0),
    )


def counted_observation(rows: dict, seed_id: str, company: str, *, binary: bool) -> MetricObservation:
    row = rows.get(seed_id + "|" + company)
    if not row:
        return UNMEASURED
    status = activity_status(row.get("status"))
    if status not in USABLE:
        return MetricObservation(value=None, status=status)
    value = int(row.get("value") or 0)
    return MetricObservation(value=1 if binary and value else value, status=status)


def build(args) -> int:
    seeds_config = load(SEEDS_CONFIG)
    news_path = args.news or newest("news-axis-v3-2*.json")
    if news_path is None:
        raise SystemExit("no news observation file found")
    news = load(news_path)
    field = ATTRIBUTION_FIELDS[args.attribution]
    missing = [
        seed["seed_id"]
        for seed in news["seeds"]
        if seed.get("status") != "NOT_COMPARABLE"
        for record in seed["companies"]
        if field not in (record.get("category") or {})
    ]
    if missing:
        raise SystemExit(
            "the news file predates this attribution rule; recollect before using --attribution "
            + args.attribution
        )
    news_rows = {
        (seed["seed_id"], record["company"]): record
        for seed in news["seeds"]
        if seed.get("status") != "NOT_COMPARABLE"
        for record in seed["companies"]
    }

    patent_path = args.patents or newest("patent-axis-v1-2*.json")
    patents = load(patent_path).get("observations", {}) if patent_path else {}
    product_path = args.products or newest("product-axis-v1-decisions-2*.json")
    products = load(product_path).get("decisions", {}) if product_path else {}

    comparable = [seed for seed in seeds_config["seeds"] if seed.get("status") != "NOT_COMPARABLE"]
    built: list[tuple[dict, CompetitiveSeed]] = []
    for seed in comparable:
        members = ["LG전자", *seed["competitors"]]
        activity = tuple(
            CompanyActivity(
                company,
                counted_observation(patents, seed["id"], company, binary=False),
                counted_observation(products, seed["id"], company, binary=True),
                news_observation(news_rows.get((seed["id"], company), {}), field),
            )
            for company in members
        )
        built.append(
            (
                seed,
                CompetitiveSeed(
                    seed_id=seed["id"],
                    title=seed["title"],
                    category=seed["category"],
                    companies=CompanySet(lg=members[0], competitors=tuple(members[1:])),
                    activity=activity,
                    scope_status=ScopeStatus.IN_SCOPE,
                ),
            )
        )

    # A metric joins the basis only when every comparable seed and every company
    # has a usable reading. A metric present for only some seeds would give those
    # seeds a different axis from the rest of the same map.
    available = tuple(
        metric
        for metric, attribute in (
            (PositioningMetric.PATENT, "patents"),
            (PositioningMetric.PRODUCT, "products"),
            (PositioningMetric.NEWS, "news"),
        )
        if all(getattr(item, attribute).status in USABLE for _seed, entity in built for item in entity.activity)
    )
    if not available:
        raise SystemExit("no metric is fully observed across the comparable seeds")
    basis = PositioningBasis(metrics=available)

    def competitor_totals(attribute: str) -> list[float]:
        return [
            float(
                sum(
                    getattr(item, attribute).value or 0
                    for item in entity.activity
                    if item.company != entity.companies.lg
                )
            )
            for _seed, entity in built
        ]

    scale = PositioningScale(
        patent=max(percentile(competitor_totals("patents"), 0.95), 1.0),
        news=max(percentile(competitor_totals("news"), 0.95), 1.0),
        minimum_market_activity=args.minimum_market_activity,
    )

    rows = []
    for seed, entity in built:
        score = score_position(entity, scale=scale, basis=basis)
        rows.append(
            {
                "seed_id": seed["id"],
                "title": seed["title"],
                "business_division": seed.get("division"),
                "status": str(score.status),
                "market_activity_x": score.market_activity_x,
                "lg_deficit_y": score.lg_deficit_y,
                "patent_activity": score.patent_activity,
                "product_activity": score.product_activity,
                "news_activity": score.news_activity,
                "patent_gap": score.patent_gap,
                "product_gap": score.product_gap,
                "news_gap": score.news_gap,
                "basis": [str(metric) for metric in score.basis],
                "basis_weight": score.basis_weight,
                "reason": score.reason,
            }
        )
    for seed in seeds_config["seeds"]:
        if seed.get("status") == "NOT_COMPARABLE":
            rows.append(
                {
                    "seed_id": seed["id"],
                    "title": seed["title"],
                    "business_division": seed.get("division"),
                    "status": "NOT_COMPARABLE",
                    "market_activity_x": None,
                    "lg_deficit_y": None,
                    "basis": [str(metric) for metric in basis.metrics],
                    "basis_weight": None,
                    "reason": seed.get("reason"),
                }
            )

    payload = {
        "formula_version": (
            "positioning-"
            + "-".join(str(metric).lower() for metric in basis.metrics)
            + "-attr-"
            + args.attribution
        ),
        "competitor_set_version": seeds_config["version"],
        "query_version": seeds_config["query_version"],
        "news_attribution": args.attribution,
        "news_attribution_note": (
            "strict 는 회사 별칭이 제목에 있고 지표 용어가 한 덩어리로 일치한 기사만 센다. "
            "loose 는 별칭이 제목이나 요약 어디든 있는 기사를 센다. 5개사에 같은 규칙을 "
            "적용하므로 상대 비교는 유지되며, 제목 표기 관행 차이가 특정 회사를 구조적으로 "
            "0으로 만드는 문제를 피한다."
        ),
        "basis": [str(metric) for metric in basis.metrics],
        "basis_weight": round(sum(weight for metric, weight in METRIC_WEIGHTS if basis.covers(metric)), 4),
        "basis_note": "basis 에 없는 지표는 이 실행이 수집하지 않은 지표다. 0건이 아니며 좌표에 반영되지 않는다.",
        "scale_patent": scale.patent,
        "scale_news": scale.news,
        "minimum_market_activity": scale.minimum_market_activity,
        "news_source": news_path.name,
        "patent_source": patent_path.name if patent_path else None,
        "product_source": product_path.name if product_path else None,
        "generated_utc": datetime.now(UTC).isoformat(),
        "rows": rows,
    }
    out = args.out or DATA_DIR / ("positioning-coordinates-" + datetime.now(UTC).strftime("%Y%m%d") + ".json")
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    print("basis=" + str(payload["basis"]) + " weight=" + str(payload["basis_weight"]))
    print("scale_news=" + format(scale.news, ".2f") + " scale_patent=" + format(scale.patent, ".2f"))
    header = "seed".ljust(26) + " " + "status".ljust(24) + " " + "X".rjust(7) + " " + "Y".rjust(7)
    print(header)
    for row in rows:
        x = "-" if row["market_activity_x"] is None else format(row["market_activity_x"], ".2f")
        y = "-" if row["lg_deficit_y"] is None else format(row["lg_deficit_y"], ".2f")
        print(row["seed_id"].ljust(26) + " " + row["status"].ljust(24) + " " + x.rjust(7) + " " + y.rjust(7))
    print("wrote " + str(out))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--news", type=Path, default=None)
    parser.add_argument("--patents", type=Path, default=None)
    parser.add_argument("--products", type=Path, default=None)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--minimum-market-activity", type=float, default=20.0)
    parser.add_argument(
        "--attribution",
        choices=sorted(ATTRIBUTION_FIELDS),
        default="loose",
        help="좌표 입력으로 쓸 회사 귀속 기준. 산식 버전에 포함된다.",
    )
    return build(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())

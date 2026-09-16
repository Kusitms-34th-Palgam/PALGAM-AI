"""3C 좌표 산출물을 PALGAM-BE 스키마에 넣을 적재 SQL 을 생성한다.

스키마 소유자는 BE 의 Flyway 다(V6). 이 스크립트는 DDL 을 만들지 않고 이미 존재하는
테이블에 맞춘 INSERT 만 만든다. 이 저장소는 DB 드라이버를 쓰지 않으며, 만들어진
파일을 운영자가 psql 로 실행한다.

재실행해도 행이 늘지 않도록 모든 문장이 멱등이다. 실행은 run_key, 회사는
company_key, Block 은 external_key 로 식별하고 나머지는 그 키를 거쳐 조인한다.

실행:
  uv run python scripts/build_positioning_load_sql.py
  psql "$PALGAM_DB_URL" -v ON_ERROR_STOP=1 -f data/research/competitive-positioning/load-positioning.sql

사전 점검(롤백 모드):
  uv run python scripts/build_positioning_load_sql.py --rollback
  psql "$PALGAM_DB_URL" -v ON_ERROR_STOP=1 -f data/research/competitive-positioning/load-positioning-rollback.sql
"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEEDS_CONFIG = ROOT / "config" / "competitive-sets-v2.json"
DATA_DIR = ROOT / "data" / "research" / "competitive-positioning"
EXTERNAL_KEY_PREFIX = "frontier-20260911/"

# 좌표 러너의 ATTRIBUTION_FIELDS 와 같은 표다. 좌표가 쓴 귀속 기준과 관측이 저장하는
# 값이 어긋나면 화면의 좌표와 그 근거 숫자가 서로 다른 것을 가리킨다.
ATTRIBUTION_FIELDS = {
    "strict": "count_attributed_strict",
    "token": "count_attributed",
    "loose": "count_attributed_loose",
}

# 뉴스 수집기가 실제로 쓴 중복 제거 기준이다. canonical URL 과 정규화 제목이 같으면
# 같은 기사로 보고, 발행일이 없는 행은 창 판정을 할 수 없어 제외한다.
DEDUP_METHOD = "canonical_url+normalized_title"

READY_STATUSES = {"READY", "READY_PARTIAL_BASIS"}
NO_COORDINATE_STATUSES = {"PARTIAL", "OUT_OF_SCOPE", "NOT_COMPARABLE"}
VALUED_STATUSES = {"COLLECTED", "EMPTY"}


def quote(value) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, int | float):
        return str(value)
    return "'" + str(value).replace("'", "''") + "'"


def typed(value, cast: str) -> str:
    """VALUES 의 열 타입은 첫 행이 결정한다. 어느 행이 먼저 오든 깨지지 않게 한다."""

    return quote(value) + "::" + cast


def jsonb(value) -> str:
    return quote(json.dumps(value, ensure_ascii=False)) + "::jsonb"


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def newest(pattern: str) -> Path | None:
    found = sorted(DATA_DIR.glob(pattern))
    return found[-1] if found else None


def run_values(coordinates: dict, run_key: str) -> dict:
    """실행 헤더. 산식·비교군·상한은 실행 단위로 하나다.

    scale_patent 은 basis 에 특허가 있을 때만 남긴다. 특허를 한 건도 측정하지 않은
    실행의 상한 1.0 은 측정된 상한이 아니라 러너가 0 으로 나누지 않으려고 둔 바닥값이며,
    그대로 저장하면 없는 정규화 기준이 있었던 것처럼 보인다.
    """

    basis = list(coordinates["basis"])
    if not basis:
        raise ValueError("basis 가 비어 있다. 아무 지표도 측정하지 않은 실행은 좌표가 성립하지 않는다")
    return {
        "run_key": run_key,
        "formula_version": coordinates["formula_version"],
        "competitor_set_version": coordinates["competitor_set_version"],
        "query_version": coordinates["query_version"],
        "news_attribution": coordinates["news_attribution"].upper(),
        "basis": basis,
        "basis_weight": coordinates["basis_weight"],
        "scale_patent": coordinates.get("scale_patent") if "PATENT" in basis else None,
        "scale_news": coordinates.get("scale_news") if "NEWS" in basis else None,
        "minimum_market_activity": coordinates["minimum_market_activity"],
        "generated_at": coordinates["generated_utc"],
    }


def company_values(config: dict, used: set[str]) -> list[dict]:
    """관측에 등장한 회사만 넣는다.

    company_key 는 설정의 aliases[].key 다. 바깥 이름은 표시명이라 표기가 바뀔 수 있고,
    그것을 키로 쓰면 표시명을 고치는 순간 같은 회사가 새 회사가 된다. 키가 없는 회사는
    임의로 만들어 내지 않고 설정을 고치게 한다.
    """

    rows = []
    for name in sorted(used):
        entry = config["aliases"].get(name)
        if entry is None:
            raise ValueError(f"{name}: 비교군 설정에 별칭이 없다")
        if not entry.get("key"):
            raise ValueError(f"{name}: company_key 가 설정에 없다. aliases[].key 를 먼저 정하라")
        rows.append(
            {
                "company_key": entry["key"],
                "display_name": name,
                "is_lg": name == "LG전자",
                "news_aliases": list(entry.get("news") or [name]),
                "patent_aliases": list(entry.get("patent") or []),
            }
        )
    return rows


def observation_values(news: dict, field: str) -> list[dict]:
    """뉴스 관측을 질의 계층별로 한 행씩 만든다.

    카테고리 질의와 기능 질의는 문자열도 건수도 다르므로 합치지 않는다. 관측 기간은
    행마다 저장되지 않고 파일 머리의 수집 시각과 창 길이로만 남아 있어 여기서 되살린다.
    """

    collected_at = news["collected_at"]
    window_end = datetime.fromisoformat(collected_at)
    window_start = window_end - timedelta(days=int(news["window_days"]))
    rows = []
    for seed in news["seeds"]:
        if seed.get("status") == "NOT_COMPARABLE":
            continue
        for record in seed["companies"]:
            for tier in news["tiers"]:
                outcome = record[tier]
                status = str(outcome["status"]).upper()
                measured = status in VALUED_STATUSES
                rows.append(
                    {
                        "external_key": EXTERNAL_KEY_PREFIX + seed["seed_id"],
                        "display_name": record["company"],
                        "metric": "NEWS",
                        "query_tier": tier.upper(),
                        "value": int(outcome[field]) if measured else None,
                        "status": status,
                        "window_start": window_start.isoformat() if measured else None,
                        "window_end": window_end.isoformat() if measured else None,
                        "query_string": outcome["query"],
                        "collected_at": collected_at,
                        "dedup_method": DEDUP_METHOD if measured else None,
                        "row_count_raw": int(outcome["count_raw"]),
                    }
                )
    return rows


def coordinate_values(coordinates: dict, seeds: dict) -> list[dict]:
    """좌표 행. scope_rationale 은 사람이 남기는 값이라 없으면 비워 둔다."""

    rows = []
    for row in coordinates["rows"]:
        seed = seeds.get(row["seed_id"], {})
        rows.append(
            {
                "external_key": EXTERNAL_KEY_PREFIX + row["seed_id"],
                "patent_activity": row.get("patent_activity"),
                "product_activity": row.get("product_activity"),
                "news_activity": row.get("news_activity"),
                "patent_gap": row.get("patent_gap"),
                "product_gap": row.get("product_gap"),
                "news_gap": row.get("news_gap"),
                "market_activity_x": row.get("market_activity_x"),
                "lg_deficit_y": row.get("lg_deficit_y"),
                "status": row["status"],
                "reason": row.get("reason"),
                "scope_rationale": seed.get("scope_rationale"),
            }
        )
    return rows


def validate(run: dict, observations: list[dict], coordinates: list[dict]) -> None:
    """psql 에 넘기기 전에 스키마 제약과 같은 규칙으로 먼저 거른다.

    DB 가 어차피 거부하지만, 거부는 운영자의 터미널에서 일어난다. 생성 단계에서 막으면
    무엇이 어긋났는지 시드와 회사 이름으로 말할 수 있다.
    """

    for row in observations:
        where = row["external_key"] + " " + row["display_name"] + " " + row["metric"] + "/" + row["query_tier"]
        if row["status"] in VALUED_STATUSES:
            if row["value"] is None:
                raise ValueError(f"{where}: 수집 성공 관측에 값이 없다")
            if row["status"] == "EMPTY" and row["value"] != 0:
                raise ValueError(f"{where}: EMPTY 는 질의 기준 0건이므로 값이 0이어야 한다")
            if not row["window_start"] or not row["window_end"] or not row["dedup_method"]:
                raise ValueError(f"{where}: 수집 성공 관측은 기간과 중복 제거 기준 없이 재현되지 않는다")
        elif row["value"] is not None:
            raise ValueError(f"{where}: 미수집 상태의 값은 0이 아니라 모름이므로 비어 있어야 한다")
        if row["row_count_raw"] is not None and row["value"] is not None and row["row_count_raw"] < row["value"]:
            raise ValueError(f"{where}: 중복 제거 전 행 수가 제거 후 값보다 작다")
        if row["metric"] != "NEWS" and row["query_tier"] != "CATEGORY":
            raise ValueError(f"{where}: 특허·제품은 질의 계층이 없어 CATEGORY 한 행만 가진다")

    measured = {row["metric"] for row in observations}
    missing = [metric for metric in run["basis"] if metric not in measured]
    if missing:
        raise ValueError("basis 가 " + ", ".join(missing) + " 를 측정했다고 선언했으나 관측이 없다")

    for row in coordinates:
        where = row["external_key"]
        has_x = row["market_activity_x"] is not None
        has_y = row["lg_deficit_y"] is not None
        if row["status"] in READY_STATUSES and not has_x:
            raise ValueError(f"{where}: {row['status']} 인데 X 가 없다")
        if row["status"] == "LOW_ACTIVITY" and (not has_x or has_y):
            raise ValueError(f"{where}: LOW_ACTIVITY 는 시장 미형성이지 LG 결핍이 아니므로 Y 를 남기지 않는다")
        if row["status"] in NO_COORDINATE_STATUSES and (has_x or has_y):
            raise ValueError(f"{where}: 좌표를 만들 수 없다고 판정한 행이 숫자를 들고 있다")


def render_rows(rows: list[str]) -> str:
    return ",\n".join(rows)


def evidence_section(rows: list[dict], run_key: str) -> str:
    if not rows:
        return (
            "-- 5) 관측 근거. 이번 산출물은 기사·공보 단위 URL 을 보존하지 않아 넣을 근거 행이 없다.\n"
            "--    근거 없는 URL 을 만들어 넣지 않는다. 제품 관측이 생기면 공식 제품 URL 이 여기로 온다."
        )
    values = render_rows(
        [
            "    ("
            + ", ".join(
                [
                    quote(row["external_key"]),
                    quote(row["company_key"]),
                    quote(row["metric"]),
                    quote(row["query_tier"]),
                    quote(row["evidence_type"]),
                    quote(row["url"]),
                    typed(row["captured_at"], "timestamptz"),
                    typed(row.get("note"), "text"),
                ]
            )
            + ")"
            for row in rows
        ]
    )
    return (
        "-- 5) 관측 근거. 이미 저장된 근거는 덮어쓰지 않는다.\n"
        "INSERT INTO competitive_observation_evidence (observation_id, evidence_type, url, captured_at, note)\n"
        "SELECT o.id, s.evidence_type, s.url, s.captured_at, s.note\n"
        "FROM (VALUES\n" + values + "\n"
        ") AS s(external_key, company_key, metric, query_tier, evidence_type, url, captured_at, note)\n"
        "JOIN competitive_positioning_run r ON r.run_key = " + quote(run_key) + "\n"
        "JOIN block b ON b.external_key = s.external_key\n"
        "JOIN competitive_company c ON c.company_key = s.company_key\n"
        "JOIN competitive_observation o\n"
        "    ON o.run_id = r.id AND o.block_id = b.id AND o.company_id = c.id\n"
        "   AND o.metric = s.metric AND o.query_tier = s.query_tier\n"
        "ON CONFLICT (observation_id, evidence_type, md5(url)) DO NOTHING;"
    )


TEMPLATE = """-- PALGAM 3C 경쟁 포지셔닝 좌표 적재
-- 생성 시각: {generated}
-- 실행 키: {run_key}
-- 입력: 좌표 {coordinates_source} / 관측 {news_source}
-- 산식 버전: {formula_version}  귀속 기준: {news_attribution}  basis: {basis} (가중치 {basis_weight})
--
-- 스키마 소유자는 PALGAM-BE 의 Flyway(V6) 다. 이 파일은 DDL 을 만들지 않는다.
-- 모든 문장이 멱등이므로 다시 실행해도 행이 늘지 않는다.
--
-- 실행:
--   psql "$PALGAM_DB_URL" -v ON_ERROR_STOP=1 -f {commit_filename}
--
-- 사전 점검(롤백 모드):
--   psql "$PALGAM_DB_URL" -v ON_ERROR_STOP=1 -f {rollback_filename}
--
-- 이 파일은 BEGIN/COMMIT 를 직접 소유한다. 바깥에서 BEGIN 을 한 번 더 열지 않는다.
--
-- 적재 대상: 실행 1건, 회사 {company_count}건, 관측 {observation_count}건,
--            근거 {evidence_count}건, 좌표 {coordinate_count}건
-- 선행 조건: Block 이 external_key '{external_key_prefix}...' 로 이미 적재돼 있어야 한다.
{notes}

BEGIN;

-- 0) 전제 조건. 3C 테이블은 BE V6 마이그레이션이 만든다.
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.tables WHERE table_name = 'competitive_positioning_run'
    ) THEN
        RAISE EXCEPTION 'competitive_positioning_run 이 없다. BE V6 마이그레이션을 먼저 적용하라.';
    END IF;
END $$;

-- 1) 실행 헤더. 산식·비교군·상한·귀속 기준은 실행 단위로 하나다.
INSERT INTO competitive_positioning_run
    (run_key, formula_version, competitor_set_version, query_version, news_attribution,
     basis, basis_weight, scale_patent, scale_news, minimum_market_activity, generated_at, created_at)
VALUES ({run_row}, now())
ON CONFLICT (run_key) DO UPDATE SET
    formula_version = EXCLUDED.formula_version,
    competitor_set_version = EXCLUDED.competitor_set_version,
    query_version = EXCLUDED.query_version,
    news_attribution = EXCLUDED.news_attribution,
    basis = EXCLUDED.basis,
    basis_weight = EXCLUDED.basis_weight,
    scale_patent = EXCLUDED.scale_patent,
    scale_news = EXCLUDED.scale_news,
    minimum_market_activity = EXCLUDED.minimum_market_activity,
    generated_at = EXCLUDED.generated_at;

-- 2) 회사. company_key 는 설정이 정한 안정 키이며 표시명이 아니다.
INSERT INTO competitive_company
    (company_key, display_name, is_lg, news_aliases, patent_aliases, created_at, updated_at)
SELECT s.company_key, s.display_name, s.is_lg, s.news_aliases, s.patent_aliases, now(), now()
FROM (VALUES
{companies}
) AS s(company_key, display_name, is_lg, news_aliases, patent_aliases)
ON CONFLICT (company_key) DO UPDATE SET
    display_name = EXCLUDED.display_name,
    is_lg = EXCLUDED.is_lg,
    news_aliases = EXCLUDED.news_aliases,
    patent_aliases = EXCLUDED.patent_aliases,
    updated_at = now();

-- 3) Block 존재 확인. 조인으로 조용히 버리면 좌표가 사라진 줄 모르고 커밋된다.
DO $$
DECLARE
    missing TEXT;
BEGIN
    SELECT string_agg(s.external_key, ', ' ORDER BY s.external_key) INTO missing
    FROM (VALUES
{external_keys}
    ) AS s(external_key)
    LEFT JOIN block b ON b.external_key = s.external_key
    WHERE b.id IS NULL;
    IF missing IS NOT NULL THEN
        RAISE EXCEPTION 'Block 행이 없는 시드가 있다: %. Block 적재를 먼저 실행하라.', missing;
    END IF;
END $$;

-- 4) 지표별 원시 관측. 뉴스는 카테고리 질의와 기능 질의가 각각 한 행이다.
--    value 가 NULL 인 것은 0 이 아니라 모름이며 집계 분모에 들어가지 않는다.
INSERT INTO competitive_observation
    (run_id, block_id, company_id, metric, query_tier, value, status,
     window_start, window_end, query_string, collected_at, dedup_method, row_count_raw)
SELECT r.id, b.id, c.id, s.metric, s.query_tier, s.value, s.status,
       s.window_start, s.window_end, s.query_string, s.collected_at, s.dedup_method, s.row_count_raw
FROM (VALUES
{observations}
) AS s(external_key, company_key, metric, query_tier, value, status,
       window_start, window_end, query_string, collected_at, dedup_method, row_count_raw)
JOIN competitive_positioning_run r ON r.run_key = {run_key_literal}
JOIN block b ON b.external_key = s.external_key
JOIN competitive_company c ON c.company_key = s.company_key
ON CONFLICT (run_id, block_id, company_id, metric, query_tier) DO UPDATE SET
    value = EXCLUDED.value,
    status = EXCLUDED.status,
    window_start = EXCLUDED.window_start,
    window_end = EXCLUDED.window_end,
    query_string = EXCLUDED.query_string,
    collected_at = EXCLUDED.collected_at,
    dedup_method = EXCLUDED.dedup_method,
    row_count_raw = EXCLUDED.row_count_raw;

{evidence}

-- 6) 실행별 계산 결과. 상태와 좌표 유무는 스키마가 함께 검사한다.
INSERT INTO competitive_positioning_coordinate
    (run_id, block_id, patent_activity, product_activity, news_activity,
     patent_gap, product_gap, news_gap, market_activity_x, lg_deficit_y, status, reason, scope_rationale)
SELECT r.id, b.id, s.patent_activity, s.product_activity, s.news_activity,
       s.patent_gap, s.product_gap, s.news_gap, s.market_activity_x, s.lg_deficit_y,
       s.status, s.reason, s.scope_rationale
FROM (VALUES
{coordinates}
) AS s(external_key, patent_activity, product_activity, news_activity,
       patent_gap, product_gap, news_gap, market_activity_x, lg_deficit_y, status, reason, scope_rationale)
JOIN competitive_positioning_run r ON r.run_key = {run_key_literal}
JOIN block b ON b.external_key = s.external_key
ON CONFLICT (run_id, block_id) DO UPDATE SET
    patent_activity = EXCLUDED.patent_activity,
    product_activity = EXCLUDED.product_activity,
    news_activity = EXCLUDED.news_activity,
    patent_gap = EXCLUDED.patent_gap,
    product_gap = EXCLUDED.product_gap,
    news_gap = EXCLUDED.news_gap,
    market_activity_x = EXCLUDED.market_activity_x,
    lg_deficit_y = EXCLUDED.lg_deficit_y,
    status = EXCLUDED.status,
    reason = EXCLUDED.reason,
    scope_rationale = EXCLUDED.scope_rationale;

-- 7) 제품 근거 계약. 행 사이의 관계라 CHECK 로 표현되지 않으므로 DB 함수가 검사한다.
--    이 호출을 빼면 공식 제품 근거 없는 제품 관측 1 이 그대로 커밋된다.
SELECT assert_competitive_product_evidence();

-- 8) 적재 검증. 기대치와 다르면 커밋하지 않는다.
DO $$
DECLARE
    observations INT;
    coordinates INT;
BEGIN
    SELECT COUNT(*) INTO observations
    FROM competitive_observation o
    JOIN competitive_positioning_run r ON r.id = o.run_id
    WHERE r.run_key = {run_key_literal};
    SELECT COUNT(*) INTO coordinates
    FROM competitive_positioning_coordinate x
    JOIN competitive_positioning_run r ON r.id = x.run_id
    WHERE r.run_key = {run_key_literal};
    IF observations <> {observation_count} OR coordinates <> {coordinate_count} THEN
        RAISE EXCEPTION '적재 개수 불일치: observation=% coordinate=%', observations, coordinates;
    END IF;
END $$;

{transaction_end};
"""


def render(
    *,
    run: dict,
    companies: list[dict],
    observations: list[dict],
    evidence: list[dict],
    coordinates: list[dict],
    notes: list[str],
    coordinates_source: str,
    news_source: str,
    rollback: bool,
) -> str:
    keys = sorted({row["external_key"] for row in observations} | {row["external_key"] for row in coordinates})
    by_name = {row["display_name"]: row["company_key"] for row in companies}
    return TEMPLATE.format(
        generated=datetime.now(UTC).isoformat(),
        run_key=run["run_key"],
        run_key_literal=quote(run["run_key"]),
        coordinates_source=coordinates_source,
        news_source=news_source,
        formula_version=run["formula_version"],
        news_attribution=run["news_attribution"],
        basis=", ".join(run["basis"]),
        basis_weight=run["basis_weight"],
        external_key_prefix=EXTERNAL_KEY_PREFIX,
        commit_filename="load-positioning.sql",
        rollback_filename="load-positioning-rollback.sql",
        company_count=len(companies),
        observation_count=len(observations),
        evidence_count=len(evidence),
        coordinate_count=len(coordinates),
        notes="\n".join("-- " + note for note in notes),
        run_row=", ".join(
            [
                quote(run["run_key"]),
                quote(run["formula_version"]),
                quote(run["competitor_set_version"]),
                quote(run["query_version"]),
                quote(run["news_attribution"]),
                jsonb(run["basis"]),
                typed(run["basis_weight"], "numeric"),
                typed(run["scale_patent"], "numeric"),
                typed(run["scale_news"], "numeric"),
                typed(run["minimum_market_activity"], "numeric"),
                typed(run["generated_at"], "timestamptz"),
            ]
        ),
        companies=render_rows(
            [
                "    ("
                + ", ".join(
                    [
                        quote(row["company_key"]),
                        quote(row["display_name"]),
                        quote(row["is_lg"]),
                        jsonb(row["news_aliases"]),
                        jsonb(row["patent_aliases"]),
                    ]
                )
                + ")"
                for row in companies
            ]
        ),
        external_keys=render_rows(["        (" + quote(key) + ")" for key in keys]),
        observations=render_rows(
            [
                "    ("
                + ", ".join(
                    [
                        quote(row["external_key"]),
                        quote(by_name[row["display_name"]]),
                        quote(row["metric"]),
                        quote(row["query_tier"]),
                        typed(row["value"], "int"),
                        quote(row["status"]),
                        typed(row["window_start"], "timestamptz"),
                        typed(row["window_end"], "timestamptz"),
                        quote(row["query_string"]),
                        typed(row["collected_at"], "timestamptz"),
                        typed(row["dedup_method"], "varchar"),
                        typed(row["row_count_raw"], "int"),
                    ]
                )
                + ")"
                for row in observations
            ]
        ),
        evidence=evidence_section(evidence, run["run_key"]),
        coordinates=render_rows(
            [
                "    ("
                + ", ".join(
                    [
                        quote(row["external_key"]),
                        typed(row["patent_activity"], "numeric"),
                        typed(row["product_activity"], "numeric"),
                        typed(row["news_activity"], "numeric"),
                        typed(row["patent_gap"], "numeric"),
                        typed(row["product_gap"], "numeric"),
                        typed(row["news_gap"], "numeric"),
                        typed(row["market_activity_x"], "numeric"),
                        typed(row["lg_deficit_y"], "numeric"),
                        quote(row["status"]),
                        typed(row["reason"], "text"),
                        typed(row["scope_rationale"], "text"),
                    ]
                )
                + ")"
                for row in coordinates
            ]
        ),
        transaction_end="ROLLBACK" if rollback else "COMMIT",
    )


def build(args) -> int:
    coordinates_path = args.coordinates or newest("positioning-coordinates-*.json")
    if coordinates_path is None:
        raise SystemExit("좌표 산출물이 없다. build_positioning_coordinates.py 를 먼저 실행하라")
    coordinates = load(coordinates_path)
    news_path = args.news or (coordinates_path.parent / coordinates["news_source"])
    if not news_path.is_file():
        raise SystemExit(f"{news_path.name}: 좌표가 참조한 관측 파일이 없다")
    news = load(news_path)
    config = load(args.config)

    # 귀속 기준은 좌표가 쓴 값을 그대로 따른다. 여기서 다시 고르게 하면 화면의 좌표와
    # 그 근거로 저장된 관측값이 서로 다른 기준을 가리킬 수 있다.
    field = ATTRIBUTION_FIELDS[coordinates["news_attribution"]]

    run_key = args.run_key or coordinates_path.stem
    run = run_values(coordinates, run_key)
    observations = observation_values(news, field)
    seeds = {seed["id"]: seed for seed in config["seeds"]}
    coordinate_rows = coordinate_values(coordinates, seeds)
    companies = company_values(config, {row["display_name"] for row in observations})
    # 기사·공보 단위 URL 은 현재 산출물에 없다. 근거 행을 만들어 내지 않는다.
    evidence: list[dict] = []
    validate(run, observations, coordinate_rows)

    notes = []
    unexplained = [row["external_key"] for row in coordinate_rows if not row["scope_rationale"]]
    if unexplained:
        notes.append(
            "scope_rationale 이 비어 있는 좌표 "
            + str(len(unexplained))
            + "건이 있다. 사업 영역 판정 근거는 사람이 확정하는 값이라 생성기가 채우지 않는다."
        )
    if not evidence:
        notes.append("관측 근거 행이 없다. 제품 관측이 생기면 공식 제품 URL 을 함께 적재해야 한다.")

    sql = render(
        run=run,
        companies=companies,
        observations=observations,
        evidence=evidence,
        coordinates=coordinate_rows,
        notes=notes,
        coordinates_source=coordinates_path.name,
        news_source=news_path.name,
        rollback=args.rollback,
    )
    name = "load-positioning-rollback.sql" if args.rollback else "load-positioning.sql"
    destination = args.out or coordinates_path.parent / name
    destination.write_text(sql, encoding="utf-8")
    print(
        json.dumps(
            {
                "run_key": run_key,
                "companies": len(companies),
                "observations": len(observations),
                "evidence": len(evidence),
                "coordinates": len(coordinate_rows),
                "missing_scope_rationale": len(unexplained),
                "out": str(destination),
            },
            ensure_ascii=False,
        )
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--coordinates", type=Path, default=None)
    parser.add_argument("--news", type=Path, default=None, help="기본값은 좌표가 기록한 관측 파일이다.")
    parser.add_argument("--config", type=Path, default=SEEDS_CONFIG)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--run-key", type=str, default=None, help="기본값은 좌표 산출물 파일 이름이다.")
    parser.add_argument(
        "--rollback",
        action="store_true",
        help="문법·FK·제약 사전 검증용 SQL 을 만든다. 모든 INSERT 뒤 ROLLBACK 한다.",
    )
    return build(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())

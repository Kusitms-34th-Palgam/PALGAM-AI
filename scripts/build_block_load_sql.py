"""현재 분석 산출물을 PALGAM-BE 스키마에 넣을 적재 SQL 을 생성한다.

스키마 소유자는 BE 의 Flyway 다. 이 스크립트는 DDL 을 만들지 않고, 이미 존재하는
테이블에 맞춘 INSERT 만 만든다.

재실행해도 Block·분석·축·근거가 중복되지 않도록 모든 문장이 멱등이다. Block 은
파이프라인 안정키 external_key 로 식별하고, 나머지는 그 키를 거쳐 조인한다.
"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEEDS_CONFIG = ROOT / "config" / "competitive-sets-v2.json"
EXTERNAL_KEY_PREFIX = "frontier-20260911/"
AXES = ("Pain", "Attention", "Product", "Technology", "Commitment")
CONTENT_LIMIT = 1200

# coverage 는 BE V4 마이그레이션 이후에만 존재한다. 컬럼이 없는 DB 에서
# 실행하면 PostgreSQL 기본 오류 대신 무엇을 먼저 올려야 하는지 알려준다.
COVERAGE_GUARD = """-- 0) 전제 조건. coverage 컬럼은 BE V4 마이그레이션이 만든다.
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'block_analysis' AND column_name = 'coverage'
    ) THEN
        RAISE EXCEPTION 'block_analysis.coverage 가 없다. BE V4 마이그레이션을 먼저 적용하라.';
    END IF;
END $$;
"""

# V2 채널 목록에는 제조사·판매처 페이지와 개인 블로그에 대응하는 코드가 없다.
# 임의의 코드로 대체하지 않고 가장 가까운 web_article 로 보존하며, 채널 보강이
# 필요하다는 사실은 명세의 "채널 코드 갭"에 남긴다.
DEFAULT_CHANNEL = "web_article"

# 확신이 있는 연결만 넣는다. 최대 2개이며, 애매한 시드는 비워 둔다.
MEGA_TRENDS: dict[str, tuple[str, ...]] = {
    "roborock-saros-z70": ("SMART_HOME",),
    "haier-leader-3drum": ("SMALL_SPACE",),
    "ome-smart-knob": ("SMART_HOME",),
    "hat-care-device": ("PREMIUM_CARE",),
    "sneaker-washer": ("PREMIUM_CARE",),
    "virtual-window-projector": ("WELLNESS",),
    "veilexor-bucket-washer": ("SMALL_SPACE", "SINGLE_PERSON"),
    "neakasa-vacuum-steamer": ("PREMIUM_CARE",),
    "switchbot-curtain": ("SMART_HOME",),
    "breville-oracle": ("PREMIUM_CARE",),
    "luffu-link": ("AGING", "WELLNESS"),
}


TEMPLATE = """-- PALGAM 발굴 후보 적재
-- 생성 시각: {generated}
-- 입력 실행: {run}  (산식 버전 {formula_version})
--
-- 스키마 소유자는 PALGAM-BE 의 Flyway 다. 이 파일은 DDL 을 만들지 않는다.
-- 모든 문장이 멱등이므로 다시 실행해도 행이 늘지 않는다.
--
-- 실행:
--   psql "$PALGAM_DB_URL" -v ON_ERROR_STOP=1 -f {commit_filename}
--
-- 사전 점검(롤백 모드):
--   psql "$PALGAM_DB_URL" -v ON_ERROR_STOP=1 -f {rollback_filename}
--
-- 이 파일은 BEGIN/COMMIT를 직접 소유한다. 바깥에서 BEGIN을 한 번 더 열지 않는다.
--
-- 적재 대상: Block {block_count}건, 분석 {block_count}건, 축 평가 {axis_count}건,
--            근거 {evidence_count}건, 메가트렌드 연결 {trend_count}건
-- 제외: {skipped}
--   3C 비교 불가 시드도 Block 노출 대상이다. 이들은 #20 분류에 따라
--   LIVING_SOLUTION으로 적재하며, 3C 좌표 생성에서만 NOT_COMPARABLE로 제외한다.

BEGIN;

{coverage_guard}
-- 1) Block. external_key 가 파이프라인 안정키이며 재실행 식별자다.
INSERT INTO block (external_key, title, summary, business_division, relation_type, keywords, created_at, updated_at)
SELECT s.external_key, s.title, s.summary, s.business_division, NULL, s.keywords, now(), now()
FROM (VALUES
{blocks}
) AS s(external_key, title, summary, business_division, keywords)
ON CONFLICT (external_key) WHERE external_key IS NOT NULL DO UPDATE SET
    title = EXCLUDED.title,
    summary = EXCLUDED.summary,
    business_division = EXCLUDED.business_division,
    keywords = EXCLUDED.keywords,
    updated_at = now();

-- 2) 분석 결과. overall_score 가 NULL 인 것은 0 점이 아니라 산출 불가다.
INSERT INTO block_analysis
    (block_id, version, overall_score{coverage_column}, lg_connection, why_trending, competitor_startup, analyzed_at)
SELECT b.id, s.version, s.overall_score{coverage_select}, NULL, s.why_trending, '[]'::jsonb, {analyzed_at_literal}
FROM (VALUES
{analyses}
) AS s(external_key, version, overall_score{coverage_column}, why_trending)
JOIN block b ON b.external_key = s.external_key
ON CONFLICT (block_id, version) DO UPDATE SET
    overall_score = EXCLUDED.overall_score,{coverage_update}
    why_trending = EXCLUDED.why_trending,
    analyzed_at = EXCLUDED.analyzed_at;

-- 3) 축 평가. 근거가 없는 축은 score NULL + UNASSESSED 이며 0 점이 아니다.
INSERT INTO block_axis_assessment (block_analysis_id, axis, score, status, rationale)
SELECT a.id, s.axis, s.score, s.status, s.rationale
FROM (VALUES
{axes}
) AS s(external_key, axis, score, status, rationale)
JOIN block b ON b.external_key = s.external_key
JOIN block_analysis a ON a.block_id = b.id AND a.version = {analysis_version}
ON CONFLICT (block_analysis_id, axis) DO UPDATE SET
    score = EXCLUDED.score,
    status = EXCLUDED.status,
    rationale = EXCLUDED.rationale;

-- 4) 근거. 같은 원문이 여러 축을 지지하면 한 행에 합쳐 보존한다.
--    이미 저장된 근거는 덮어쓰지 않는다.
INSERT INTO block_evidence
    (block_id, channel_id, source_title, source_url, source_type, content, published_at, collected_at)
SELECT b.id, c.id, s.source_title, s.source_url, 'ORIGINAL', s.content, NULL, s.collected_at::timestamptz
FROM (VALUES
{evidence}
) AS s(external_key, channel_code, source_title, source_url, content, collected_at)
JOIN block b ON b.external_key = s.external_key
JOIN channel c ON c.code = s.channel_code
ON CONFLICT (block_id, source_type, md5(source_url)) DO NOTHING;

-- 5) 메가트렌드 연결. 확신이 있는 시드만 넣고 최대 2개다.
INSERT INTO block_mega_trend (block_id, mega_trend_id, display_order)
SELECT b.id, m.id, s.display_order
FROM (VALUES
{trends}
) AS s(external_key, mega_trend_code, display_order)
JOIN block b ON b.external_key = s.external_key
JOIN mega_trend m ON m.code = s.mega_trend_code
ON CONFLICT (block_id, mega_trend_id) DO NOTHING;

-- 6) 적재 검증. 기대치와 다르면 커밋하지 않는다.
DO $$
DECLARE
    blocks INT;
    analyses INT;
    axes INT;
BEGIN
    SELECT COUNT(*) INTO blocks FROM block WHERE external_key LIKE 'frontier-20260911/%';
    SELECT COUNT(*) INTO analyses FROM block_analysis a
        JOIN block b ON b.id = a.block_id
        WHERE b.external_key LIKE 'frontier-20260911/%' AND a.version = {analysis_version};
    SELECT COUNT(*) INTO axes FROM block_axis_assessment x
        JOIN block_analysis a ON a.id = x.block_analysis_id
        JOIN block b ON b.id = a.block_id
        WHERE b.external_key LIKE 'frontier-20260911/%' AND a.version = {analysis_version};
    IF blocks <> {block_count} OR analyses <> {block_count} OR axes <> {axis_count} THEN
        RAISE EXCEPTION '적재 개수 불일치: block=% analysis=% axis=%', blocks, analyses, axes;
    END IF;
END $$;

{transaction_end};
"""

def quote(value) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, int | float):
        return str(value)
    return "'" + str(value).replace("'", "''") + "'"


def jsonb(value) -> str:
    return quote(json.dumps(value, ensure_ascii=False)) + "::jsonb"


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def summary_line(row: dict) -> str:
    """저장된 판정만으로 요약을 만든다. 근거 없는 서술을 새로 쓰지 않는다."""

    judged = [axis for axis in AXES if row["axes"][axis]["score"] is not None]
    overall = row["overall_score"]
    if not judged:
        return "검증된 축 점수는 아직 없으며, 발굴 후보로만 보존한다."
    head = "검증된 인용으로 " + ", ".join(judged) + " 축을 판정한 발굴 후보다."
    if overall is None:
        return head + " Pain 근거가 없어 조사 우선순위를 산출하지 않았다."
    return (
        head
        + " 조사 우선순위 "
        + format(overall, ".2f")
        + " (측정 가중치 "
        + format(row["coverage"], ".2f")
        + "). 완결된 사업성 점수가 아니다."
    )


def why_trending(row: dict, sources: dict[tuple[str, str], str]) -> list[dict]:
    """BE 조회 계약과 같은 모양으로 근거를 만든다.

    화면은 축 판정을 그대로 보여주지 않고 "왜 지금 주목하는가"를 읽는다. 그래서
    판정된 축마다 한 항목을 만들고, 그 판정을 만든 원문 URL 을 함께 둬서 사용자가
    근거를 직접 열어볼 수 있게 한다. 판정되지 않은 축은 항목을 만들지 않는다.
    빈 배열은 "근거를 아직 수집하지 못함"이며 null 과 구분한다.
    """

    items = []
    for axis in AXES:
        assessment = row["axes"][axis]
        if assessment["score"] is None:
            continue
        items.append(
            {
                "text": axis.upper()
                + " "
                + str(assessment["score"])
                + "/4 · "
                + assessment["rationale"],
                "sourceUrl": sources.get((row["id"], axis)),
            }
        )
    return items


def build(args) -> int:
    seeds = {seed["id"]: seed for seed in load(SEEDS_CONFIG)["seeds"]}
    assessment = load(args.run / "assessment.json")
    judgments = load(args.run / "judgments.json")["accepted"]
    generated = datetime.now(UTC).isoformat()
    analyzed_at = assessment["generated_utc"]
    # 분석 version 은 산식 버전과 1:1 로 대응한다. 산식이 바뀌면 새 version 으로
    # 적재되고, 이전 version 의 점수는 그대로 남아 비교 이력이 끊기지 않는다.
    analysis_version = int(assessment["formula_version"])

    # 축 판정을 만든 원문 URL. 독립 제3자 근거를 먼저 쓰고, 그것이 없으면
    # 이해관계자 근거라도 추적할 수 있게 남긴다.
    axis_sources: dict[tuple[str, str], str] = {}
    for judgment in judgments:
        if judgment["stance"] != "support":
            continue
        key = (judgment["entity"], judgment["axis"])
        independent = judgment["source_role"] == "third_party" and judgment["ad_status"] != "disclosed_sponsored"
        if key not in axis_sources or independent:
            axis_sources.setdefault(key, judgment["url"])
            if independent:
                axis_sources[key] = judgment["url"]

    loadable = []
    for row in assessment["results"]:
        seed = seeds[row["id"]]
        if not seed.get("division"):
            raise ValueError(f"{row['id']}: business division is required for Block loading")
        loadable.append((row, seed))

    blocks = []
    for row, seed in loadable:
        keywords = [seed["category"], *seed.get("feature_terms", [])]
        blocks.append(
            "    ("
            + ", ".join(
                [
                    quote(EXTERNAL_KEY_PREFIX + row["id"]),
                    quote(row["title"]),
                    quote(summary_line(row)),
                    quote(seed["division"]),
                    jsonb(keywords),
                ]
            )
            + ")"
        )

    analyses = []
    for row, _seed in loadable:
        analyses.append(
            "    ("
            + ", ".join(
                [
                    quote(EXTERNAL_KEY_PREFIX + row["id"]),
                    str(analysis_version) + "::int",
                    # VALUES 의 타입은 첫 행이 결정한다. 어느 행이 먼저 오든
                    # 깨지지 않도록 모든 행에 타입을 명시한다.
                    ("NULL" if row["overall_score"] is None else quote(row["overall_score"])) + "::numeric",
                    *(
                        [("NULL" if row["overall_score"] is None else quote(row["coverage"])) + "::numeric"]
                        if args.coverage
                        else []
                    ),
                    jsonb(why_trending(row, axis_sources)),
                ]
            )
            + ")"
        )

    axis_rows = []
    for row, _seed in loadable:
        for axis in AXES:
            item = row["axes"][axis]
            axis_rows.append(
                "    ("
                + ", ".join(
                    [
                        quote(EXTERNAL_KEY_PREFIX + row["id"]),
                        quote(axis.upper()),
                        ("NULL" if item["score"] is None else str(item["score"])) + "::smallint",
                        quote(item["status"]),
                        quote(item["rationale"]),
                    ]
                )
                + ")"
            )

    # 같은 원문이 여러 축을 지지하면 근거 행은 하나다. BE 의 고유 제약이
    # (block, source_type, url) 이므로 생성 단계에서 미리 합친다.
    scoreable = {row["id"] for row, _seed in loadable}
    merged: dict[tuple[str, str], dict] = {}
    for judgment in judgments:
        if judgment["entity"] not in scoreable:
            continue
        key = (judgment["entity"], judgment["url"])
        record = merged.setdefault(
            key,
            {"source_group": judgment["source_group"], "quotes": [], "collected_at": None},
        )
        record["quotes"].append(judgment["axis"].upper() + ": " + judgment["quote"])
        evidence_file = args.run / judgment["evidence"]
        if record["collected_at"] is None and evidence_file.is_file():
            record["collected_at"] = load(evidence_file).get("observed_utc")

    evidence_rows = []
    for (entity, url), record in sorted(merged.items()):
        content = " | ".join(record["quotes"])[:CONTENT_LIMIT]
        evidence_rows.append(
            "    ("
            + ", ".join(
                [
                    quote(EXTERNAL_KEY_PREFIX + entity),
                    quote(DEFAULT_CHANNEL),
                    quote(record["source_group"][:500]),
                    quote(url),
                    quote(content),
                    quote(record["collected_at"] or analyzed_at),
                ]
            )
            + ")"
        )

    trend_rows = []
    for row, _seed in loadable:
        for order, code in enumerate(MEGA_TRENDS.get(row["id"], ()), start=1):
            trend_rows.append(
                "    (" + quote(EXTERNAL_KEY_PREFIX + row["id"]) + ", " + quote(code) + ", " + str(order) + ")"
            )

    suffix = "-with-coverage" if args.coverage else ""
    rollback_suffix = "-rollback" if args.rollback else ""
    name = "load-blocks" + suffix + rollback_suffix + ".sql"
    commit_filename = "load-blocks" + suffix + ".sql"
    rollback_filename = "load-blocks" + suffix + "-rollback.sql"

    sql = TEMPLATE.format(
        generated=generated,
        run=args.run.name,
        formula_version=assessment["formula_version"],
        analysis_version=analysis_version,
        coverage_column=", coverage" if args.coverage else "",
        coverage_select=", s.coverage" if args.coverage else "",
        coverage_update="\n    coverage = EXCLUDED.coverage," if args.coverage else "",
        coverage_guard=COVERAGE_GUARD if args.coverage else "",
        transaction_end="ROLLBACK" if args.rollback else "COMMIT",
        commit_filename=commit_filename,
        rollback_filename=rollback_filename,
        analyzed_at_literal=quote(analyzed_at) + "::timestamptz",
        block_count=len(blocks),
        axis_count=len(axis_rows),
        evidence_count=len(evidence_rows),
        trend_count=len(trend_rows),
        skipped="없음",
        blocks=",\n".join(blocks),
        analyses=",\n".join(analyses),
        axes=",\n".join(axis_rows),
        evidence=",\n".join(evidence_rows),
        trends=",\n".join(trend_rows) if trend_rows else "",
    )
    destination = args.out or args.run / name
    destination.write_text(sql, encoding="utf-8")
    print(
        json.dumps(
            {
                "blocks": len(blocks),
                "analyses": len(analyses),
                "axis_assessments": len(axis_rows),
                "evidence": len(evidence_rows),
                "mega_trend_links": len(trend_rows),
                "skipped_no_division": [],
                "out": str(destination),
            },
            ensure_ascii=False,
        )
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument(
        "--coverage",
        action="store_true",
        default=True,
        help="하위 호환용 no-op. 최신 BE(V4+) 계약에서는 coverage를 항상 적재한다.",
    )
    parser.add_argument(
        "--rollback",
        action="store_true",
        help="문법·FK·제약 사전 검증용 SQL을 만든다. 모든 INSERT 뒤 ROLLBACK 한다.",
    )
    return build(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())

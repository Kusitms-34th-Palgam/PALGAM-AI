"""좌표 적재 SQL 생성기를 실제 DB 없이 고정 fixture 로 검증한다."""

from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "scripts" / "build_positioning_load_sql.py"
SPEC = importlib.util.spec_from_file_location("build_positioning_load_sql", SCRIPT)
assert SPEC and SPEC.loader
loader = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(loader)

CONFIG = {
    "version": "competitive-sets-test",
    "query_version": "queries-test",
    "aliases": {
        "LG전자": {"key": "lg-electronics", "news": ["LG전자"], "patent": ["엘지전자"]},
        "다이슨": {"key": "dyson", "news": ["다이슨", "Dyson"]},
    },
    "seeds": [
        {"id": "seed-a", "title": "시드 A", "competitors": ["다이슨"]},
        {"id": "seed-b", "title": "비교 불가", "status": "NOT_COMPARABLE"},
    ],
}

NEWS = {
    "collected_at": "2026-09-15T00:00:00+00:00",
    "window_days": 365,
    "tiers": ["category", "feature"],
    "seeds": [
        {
            "seed_id": "seed-a",
            "companies": [
                {
                    "company": "LG전자",
                    "category": {
                        "query": "LG전자 '따옴표' 청소기",
                        "status": "collected",
                        "count_attributed_loose": 10,
                        "count_raw": 40,
                    },
                    "feature": {
                        "query": "LG전자 청소기 로봇팔",
                        "status": "empty",
                        "count_attributed_loose": 0,
                        "count_raw": 0,
                    },
                },
                {
                    "company": "다이슨",
                    "category": {
                        "query": "다이슨 청소기",
                        "status": "collected",
                        "count_attributed_loose": 0,
                        "count_raw": 3,
                    },
                    "feature": {
                        "query": "다이슨 청소기 로봇팔",
                        "status": "rate_limited",
                        "count_attributed_loose": 0,
                        "count_raw": 0,
                    },
                },
            ],
        },
        {"seed_id": "seed-b", "status": "NOT_COMPARABLE", "companies": []},
    ],
}

COORDINATES = {
    "formula_version": "positioning-news-attr-loose",
    "competitor_set_version": "competitive-sets-test",
    "query_version": "queries-test",
    "news_attribution": "loose",
    "basis": ["NEWS"],
    "basis_weight": 0.35,
    "scale_patent": 1.0,
    "scale_news": 100.0,
    "minimum_market_activity": 20.0,
    "generated_utc": "2026-09-15T01:00:00+00:00",
    "news_source": "news.json",
    "rows": [
        {
            "seed_id": "seed-a",
            "status": "READY_PARTIAL_BASIS",
            "market_activity_x": 30.0,
            "lg_deficit_y": 0.0,
            "patent_activity": None,
            "product_activity": None,
            "news_activity": 30.0,
            "patent_gap": None,
            "product_gap": None,
            "news_gap": 0.0,
            "reason": None,
        },
        {
            "seed_id": "seed-b",
            "status": "NOT_COMPARABLE",
            "market_activity_x": None,
            "lg_deficit_y": None,
            "reason": "비교군이 성립하지 않음",
        },
    ],
}


def write(tmp_path: Path, coordinates: dict | None = None, news: dict | None = None) -> argparse.Namespace:
    (tmp_path / "news.json").write_text(json.dumps(news or NEWS, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "config.json").write_text(json.dumps(CONFIG, ensure_ascii=False), encoding="utf-8")
    name = tmp_path / "positioning-coordinates-20260915.json"
    name.write_text(json.dumps(coordinates or COORDINATES, ensure_ascii=False), encoding="utf-8")
    return argparse.Namespace(
        coordinates=name,
        news=None,
        config=tmp_path / "config.json",
        out=tmp_path / "load.sql",
        run_key=None,
        rollback=False,
    )


def generate(tmp_path: Path, **kwargs) -> str:
    args = write(tmp_path, **kwargs)
    loader.build(args)
    return args.out.read_text(encoding="utf-8")


def test_every_statement_is_idempotent_so_a_rerun_does_not_duplicate_a_run(tmp_path: Path) -> None:
    sql = generate(tmp_path)

    assert "ON CONFLICT (run_key) DO UPDATE" in sql
    assert "ON CONFLICT (company_key) DO UPDATE" in sql
    assert "ON CONFLICT (run_id, block_id, company_id, metric, query_tier) DO UPDATE" in sql
    assert "ON CONFLICT (run_id, block_id) DO UPDATE" in sql


def test_product_evidence_contract_is_checked_before_the_transaction_commits(tmp_path: Path) -> None:
    """이 호출이 없으면 공식 제품 근거 없는 제품 관측 1 이 그대로 커밋된다."""

    sql = generate(tmp_path)

    assert sql.index("SELECT assert_competitive_product_evidence();") < sql.index("COMMIT;")


def test_a_seed_without_a_block_row_stops_the_load_instead_of_vanishing(tmp_path: Path) -> None:
    sql = generate(tmp_path)

    assert "Block 행이 없는 시드가 있다" in sql
    assert "('frontier-20260911/seed-a')" in sql
    assert "('frontier-20260911/seed-b')" in sql


def test_rollback_mode_ends_without_committing(tmp_path: Path) -> None:
    args = write(tmp_path)
    args.rollback = True
    loader.build(args)

    sql = args.out.read_text(encoding="utf-8")

    assert sql.rstrip().endswith("ROLLBACK;")
    assert "\nCOMMIT;" not in sql


def test_news_keeps_one_row_per_query_tier_with_its_own_query_string(tmp_path: Path) -> None:
    sql = generate(tmp_path)

    assert "'NEWS', 'CATEGORY'" in sql
    assert "'NEWS', 'FEATURE'" in sql
    assert "'LG전자 ''따옴표'' 청소기'" in sql
    assert "'LG전자 청소기 로봇팔'" in sql


def test_a_collected_row_with_no_attributed_article_is_a_zero_that_keeps_its_raw_count() -> None:
    rows = loader.observation_values(NEWS, "count_attributed_loose")
    dyson = next(row for row in rows if row["display_name"] == "다이슨" and row["query_tier"] == "CATEGORY")

    assert dyson["status"] == "COLLECTED"
    assert dyson["value"] == 0
    assert dyson["row_count_raw"] == 3


def test_an_uncollected_row_carries_no_value_window_or_dedup_method() -> None:
    """비수집 상태의 0 은 값이 아니라 모름이다."""

    rows = loader.observation_values(NEWS, "count_attributed_loose")
    limited = next(row for row in rows if row["status"] == "RATE_LIMITED")

    assert limited["value"] is None
    assert limited["window_start"] is None
    assert limited["dedup_method"] is None


def test_company_key_comes_from_the_configured_key_not_the_display_name(tmp_path: Path) -> None:
    sql = generate(tmp_path)

    assert "('dyson', '다이슨', FALSE" in sql
    assert "('lg-electronics', 'LG전자', TRUE" in sql


def test_a_company_without_a_configured_key_is_not_given_an_invented_one() -> None:
    config = {"aliases": {"다이슨": {"news": ["다이슨"]}}, "seeds": []}

    with pytest.raises(ValueError, match="company_key"):
        loader.company_values(config, {"다이슨"})


def test_an_unmeasured_metric_leaves_its_normalization_cap_empty() -> None:
    """특허를 한 건도 재지 않은 실행의 상한 1.0 은 측정된 상한이 아니다."""

    run = loader.run_values(COORDINATES, "run-1")

    assert run["scale_patent"] is None
    assert run["scale_news"] == 100.0
    assert run["news_attribution"] == "LOOSE"


def test_a_basis_that_claims_an_unobserved_metric_is_refused() -> None:
    run = loader.run_values({**COORDINATES, "basis": ["NEWS", "PATENT"]}, "run-1")
    observations = loader.observation_values(NEWS, "count_attributed_loose")

    with pytest.raises(ValueError, match="PATENT"):
        loader.validate(run, observations, [])


def test_a_coordinate_whose_status_denies_a_coordinate_cannot_carry_numbers(tmp_path: Path) -> None:
    broken = json.loads(json.dumps(COORDINATES))
    broken["rows"][1]["market_activity_x"] = 10.0

    with pytest.raises(ValueError, match="숫자를 들고 있다"):
        generate(tmp_path, coordinates=broken)


def test_low_activity_never_publishes_a_deficit(tmp_path: Path) -> None:
    broken = json.loads(json.dumps(COORDINATES))
    broken["rows"][0]["status"] = "LOW_ACTIVITY"

    with pytest.raises(ValueError, match="LOW_ACTIVITY"):
        generate(tmp_path, coordinates=broken)


def test_an_empty_row_with_a_nonzero_count_is_refused_before_psql_sees_it(tmp_path: Path) -> None:
    broken = json.loads(json.dumps(NEWS))
    broken["seeds"][0]["companies"][0]["feature"]["count_attributed_loose"] = 4

    with pytest.raises(ValueError, match="EMPTY"):
        generate(tmp_path, news=broken)


def test_raw_count_below_the_deduplicated_value_is_refused(tmp_path: Path) -> None:
    broken = json.loads(json.dumps(NEWS))
    broken["seeds"][0]["companies"][0]["category"]["count_raw"] = 1

    with pytest.raises(ValueError, match="중복 제거"):
        generate(tmp_path, news=broken)

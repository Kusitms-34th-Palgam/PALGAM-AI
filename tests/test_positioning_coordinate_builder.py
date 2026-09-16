"""좌표 러너가 저장된 관측 상태를 어떻게 읽는지 고정한다."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from palgam_ai.domain.trend.competitive_positioning import ActivityStatus

SCRIPT = Path(__file__).parents[1] / "scripts" / "build_positioning_coordinates.py"
SPEC = importlib.util.spec_from_file_location("build_positioning_coordinates", SCRIPT)
assert SPEC and SPEC.loader
builder = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(builder)


def test_unverified_applicant_alias_is_not_rewritten_as_a_failure() -> None:
    assert builder.activity_status("ALIAS_UNVERIFIED") is ActivityStatus.ALIAS_UNVERIFIED


def test_every_status_word_survives_the_round_trip_in_either_casing() -> None:
    """상태 어휘 9종이 읽는 쪽에서 하나도 FAILED 로 접히지 않는다."""

    for status in ActivityStatus:
        assert builder.activity_status(status.value) is status
        assert builder.activity_status(status.value.lower()) is status


def test_a_word_outside_the_vocabulary_stops_the_run_instead_of_becoming_a_failure() -> None:
    with pytest.raises(SystemExit):
        builder.activity_status("mostly_ok")


def test_an_absent_status_is_unmeasured_rather_than_a_failed_call() -> None:
    assert builder.activity_status(None) is ActivityStatus.NOT_CONFIGURED


def test_collected_rows_with_no_attributed_article_stay_collected_zeros() -> None:
    """원문은 잡혔고 그 회사 기사만 없었던 관측은 미수집이 아니라 0이다."""

    record = {
        "category": {"status": "collected", "count_attributed_loose": 7, "count_raw": 41},
        "feature": {"status": "collected", "count_attributed_loose": 0, "count_raw": 3},
    }

    reading = builder.news_observation(record, "count_attributed_loose")

    assert reading.status is ActivityStatus.COLLECTED
    assert reading.value == 7
    assert reading.deficit_reading == 0


def test_a_query_that_returned_nothing_is_empty_rather_than_a_collected_zero() -> None:
    record = {
        "category": {"status": "empty", "count_attributed_loose": 0, "count_raw": 0},
        "feature": {"status": "empty", "count_attributed_loose": 0, "count_raw": 0},
    }

    reading = builder.news_observation(record, "count_attributed_loose")

    assert reading.status is ActivityStatus.EMPTY
    assert reading.value == 0

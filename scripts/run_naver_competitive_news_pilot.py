"""Create a reproducible Naver News activity pilot for the frontier research cards.

This is a bounded discovery measurement: each company/seed query retrieves one
date-sorted Naver News page (at most 50 results), then counts only unique rows
published within the configured window.  It is not a claim about all articles
on the web or a final competitive-positioning coordinate.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path

from palgam_ai.infrastructure.collection.public_api_collectors import collect_public_source

COMPANIES = ("LG전자", "삼성전자", "다이슨", "샤오미")
WINDOW_DAYS = 365
PAGE_SIZE = 100
MAX_PAGES = 5
SEEDS = (
    ("robot_arm_vacuum", "Roborock Saros Z70 기계팔 청소기", "로봇청소기 기계팔"),
    ("three_drum_washer", "Haier/Leader 3드럼 세탁기", "3드럼 세탁기"),
    ("smart_cookware_handle", "Ome Kitchen 스마트 손잡이", "스마트 조리기구 손잡이"),
    ("hat_care_device", "모자 전용 관리 기기", "모자 관리 기기"),
    ("commercial_sneaker_washer", "상업용 운동화 세척 기기", "운동화 세척 기기"),
    ("virtual_window_projector", "가상 창문용 침실 프로젝터", "침실 가상 창문 프로젝터"),
    ("bucket_washer", "Veilexor 양동이 세탁 장치", "양동이 세탁기"),
    ("vacuum_steamer", "Neakasa 흡입 스티머", "의류 흡입 스티머"),
    ("curtain_automation", "SwitchBot 기존 커튼 자동화", "커튼 자동화"),
    ("frozen_drink_maker", "Ninja SLUSHi 계열 냉동 음료", "냉동 음료 메이커"),
    ("coffee_automation", "Breville Oracle 커피 자동화", "커피 자동화 머신"),
    ("care_wearable", "Luffu Link 돌봄 웨어러블", "돌봄 웨어러블"),
    ("smart_key_holder", "TECH CYBOT 무한거울 키 보관대", "스마트 키 보관대"),
    ("art_vending_machine", "Inciardi 소액 아트 자판기", "아트 자판기"),
    ("personalized_3d_making", "Womp 3D 취향 물건 제작", "개인화 3D 제작"),
    ("sunday_reset_cleaning", "Sunday reset 청소 루틴", "일요일 청소 루틴"),
    ("hidden_mediawall_storage", "미디어월 숨김 수납", "미디어월 숨김 수납"),
)


@dataclass(frozen=True, slots=True)
class NewsObservation:
    company: str
    query: str
    status: str
    api_rows: int
    recent_unique_rows: int | None
    capped: bool


def main() -> None:
    credentials = {
        "NAVER_CLIENT_ID": os.environ.get("NAVER_CLIENT_ID", ""),
        "NAVER_CLIENT_SECRET": os.environ.get("NAVER_CLIENT_SECRET", ""),
    }
    if not all(credentials.values()):
        raise SystemExit("NAVER_CLIENT_ID and NAVER_CLIENT_SECRET are required")

    collected_at = datetime.now(UTC)
    cutoff = collected_at - timedelta(days=WINDOW_DAYS)
    output: list[dict[str, object]] = []
    for seed_id, title, keyword in SEEDS:
        observations = tuple(_collect(company, keyword, credentials, cutoff) for company in COMPANIES)
        output.append(
            {
                "seed_id": seed_id,
                "title": title,
                "keyword": keyword,
                "observations": [asdict(observation) for observation in observations],
            }
        )

    result = {
        "method_version": "naver-news-pilot-v1",
        "collected_at": collected_at.isoformat(),
        "window_start": cutoff.isoformat(),
        "window_days": WINDOW_DAYS,
        "companies": COMPANIES,
        "per_query_limit": PAGE_SIZE * MAX_PAGES,
        "caveat": "bounded Naver News observation, not total web article count",
        "seeds": output,
    }
    destination = Path("data/research/competitive-positioning/naver-news-pilot-20260914.json")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(destination)


def _collect(
    company: str, keyword: str, credentials: dict[str, str], cutoff: datetime
) -> NewsObservation:
    query = f"{company} {keyword}"
    result = collect_public_source(
        "naver_news", (query,), max_pages=MAX_PAGES, page_size=PAGE_SIZE, credentials=credentials
    )
    status = str(result["status"])
    rows = result["rows"]
    if status not in {"collected", "empty"}:
        return NewsObservation(company, query, status, len(rows), None, False)

    seen: set[tuple[str, str]] = set()
    for row in rows:
        published_at = _parse_date(row.get("published_at"))
        title = str(row.get("title") or "").casefold().strip()
        canonical_url = str(row.get("canonical_url") or row.get("url") or "").strip()
        if published_at is None or published_at < cutoff or not (canonical_url or title):
            continue
        seen.add((canonical_url, title))
    oldest = min((_parse_date(row.get("published_at")) for row in rows), default=None)
    capped = len(rows) == PAGE_SIZE * MAX_PAGES and (oldest is None or oldest >= cutoff)
    return NewsObservation(company, query, status, len(rows), len(seen), capped)


def _parse_date(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return parsedate_to_datetime(value).astimezone(UTC)
    except (TypeError, ValueError, IndexError):
        return None


if __name__ == "__main__":
    main()

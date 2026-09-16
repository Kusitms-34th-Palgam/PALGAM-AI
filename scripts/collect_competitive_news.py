"""경쟁사 뉴스 축 수집. 2단계 질의(카테고리/기능)와 귀속 필터 기준.

질의 문자열은 config/competitive-sets-v2.json 의 버전 관리 대상이다.
category_query / category_terms / feature_query / feature_terms / aliases[].news 를
바꾸면 config 의 query_version 을 올려야 하며, 이전 query_version 배치와 좌표를
섞어 비교하지 않는다.

사용:
  python3 scripts/collect_competitive_news.py            # 수집 + 분석
  python3 scripts/collect_competitive_news.py --analyze   # 최신 수집본만 재분석
"""

from __future__ import annotations

import json
import math
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from html import unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config" / "competitive-sets-v2.json"
OUT_DIR = ROOT / "data" / "research" / "competitive-positioning"
ENDPOINT = "https://naverapihub.apigw.ntruss.com/search/v1/news"
MAX_PAGES = 5
PAGE_SIZE = 100
WINDOW_DAYS = 365
PACE_SECONDS = 0.12
TIMEOUT = 15
TIERS = ("category", "feature")
OK_STATUSES = {"collected", "empty"}
MINIMUM_MARKET_ACTIVITY = 25.0


def load_env() -> dict[str, str]:
    env: dict[str, str] = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            env[key] = value
    return env


def normalize(raw: str) -> str:
    text = unescape(re.sub(r"<[^>]+>", "", raw))
    return re.sub(r"[^0-9a-z가-힣]+", "", text.lower())


def canonical(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def term_tokens(raw: str) -> list[str]:
    """Split a multi-word indicator before normalization strips the spaces.

    Normalizing a whole phrase turns it into one contiguous string, so an
    article that writes the same indicator with a particle or a different word
    order between the parts stops matching. Measuring each part separately keeps
    the indicator specific without demanding one exact surface form.
    """

    return [token for token in (normalize(part) for part in raw.split()) if token]


def phrase_hit(body: str, terms: list[str]) -> bool:
    return any(key in body for key in terms)


def token_hit(body: str, token_groups: list[list[str]]) -> bool:
    return any(tokens and all(token in body for token in tokens) for tokens in token_groups)


def fetch_page(query: str, start: int, headers: dict[str, str]) -> tuple[list[dict], int, str]:
    params = urllib.parse.urlencode(
        {"query": query, "display": PAGE_SIZE, "start": start, "sort": "date", "format": "json"}
    )
    request = urllib.request.Request(f"{ENDPOINT}?{params}", headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        if error.code in {400, 401, 403}:
            return [], 0, "auth_required"
        if error.code == 429:
            return [], 0, "rate_limited"
        return [], 0, "failed"
    except Exception:
        return [], 0, "failed"
    items = payload.get("items")
    if not isinstance(items, list):
        return [], 0, "failed"
    return items, int(payload.get("total") or 0), "collected"


def collect(query: str, aliases: list[str], terms: list[str], headers: dict[str, str]) -> dict:
    """1년 창 안의 중복 제거 기사를 세고, 회사 귀속 여부를 함께 기록한다.

    count_raw 는 질의가 돌려준 기사 수다. 네이버 뉴스는 두 단어를 본문 전체 AND 로
    매칭하므로 업계 종합 기사가 함께 잡힌다. 귀속은 세 가지 기준을 한 번에 센다.
    strict 는 회사 별칭이 제목에 있고 지표 용어가 한 덩어리로 일치한 기사,
    count_attributed 는 별칭이 제목에 있고 지표 용어의 각 부분이 모두 나타난 기사,
    loose 는 별칭이 제목이나 요약 어디든 있는 기사다. 어떤 기준을 좌표 입력으로
    쓸지는 좌표 러너가 선언하며, 기준을 바꿔도 다시 수집하지 않는다.
    """

    cutoff = datetime.now(UTC) - timedelta(days=WINDOW_DAYS)
    alias_keys = [normalize(item) for item in aliases if normalize(item)]
    term_keys = [normalize(item) for item in terms if normalize(item)]
    token_groups = [term_tokens(item) for item in terms if term_tokens(item)]
    seen: set[tuple[str, str]] = set()
    raw = 0
    attributed = 0
    strict = 0
    loose = 0
    api_total = 0
    pages = 0
    undated = 0
    status = "collected"
    exhausted_window = False
    for page in range(MAX_PAGES):
        items, total, page_status = fetch_page(query, page * PAGE_SIZE + 1, headers)
        pages += 1
        api_total = max(api_total, total)
        if page_status != "collected":
            status = "partial" if raw else page_status
            break
        if not items:
            exhausted_window = True
            break
        stop = False
        for item in items:
            raw_date = item.get("pubDate")
            if not raw_date:
                undated += 1
                continue
            try:
                published = parsedate_to_datetime(raw_date)
            except Exception:
                undated += 1
                continue
            if published < cutoff:
                stop = True
                continue
            url = item.get("originallink") or item.get("link") or ""
            title = normalize(str(item.get("title", "")))
            identity = (canonical(url), title)
            if identity in seen:
                continue
            seen.add(identity)
            raw += 1
            body = title + normalize(str(item.get("description", "")))
            alias_in_title = phrase_hit(title, alias_keys)
            alias_anywhere = alias_in_title or phrase_hit(body, alias_keys)
            phrase_term = not term_keys or phrase_hit(body, term_keys)
            token_term = not token_groups or token_hit(body, token_groups)
            # One pass records every attribution rule so the coordinate builder
            # can change which rule it trusts without refetching the window.
            if alias_in_title and phrase_term:
                strict += 1
            if alias_in_title and token_term:
                attributed += 1
            if alias_anywhere and token_term:
                loose += 1
        if stop or len(items) < PAGE_SIZE:
            exhausted_window = True
            break
        time.sleep(PACE_SECONDS)
    if status == "collected" and not raw:
        status = "empty"
    return {
        "query": query,
        "status": status,
        "count_attributed": attributed,
        "count_attributed_strict": strict,
        "count_attributed_loose": loose,
        "count_raw": raw,
        "api_total": api_total,
        "pages": pages,
        "undated": undated,
        "window_exhausted": exhausted_window,
        "page_cap_reached": pages == MAX_PAGES and not exhausted_window,
    }


def run_collection() -> Path:
    env = load_env()
    client_id = env.get("NAVER_CLIENT_ID")
    client_secret = env.get("NAVER_CLIENT_SECRET")
    if not client_id or not client_secret:
        raise SystemExit("naver credentials are not configured")
    headers = {"X-NCP-APIGW-API-KEY-ID": client_id, "X-NCP-APIGW-API-KEY": client_secret}
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    aliases = config["aliases"]
    results = []
    for seed in config["seeds"]:
        if seed.get("status") == "NOT_COMPARABLE":
            results.append(
                {
                    "seed_id": seed["id"],
                    "title": seed["title"],
                    "status": "NOT_COMPARABLE",
                    "reason": seed.get("reason"),
                    "companies": [],
                }
            )
            print(f"[skip] {seed['id']}: NOT_COMPARABLE", flush=True)
            continue
        observations = []
        for company in ["LG전자", *seed["competitors"]]:
            news_aliases = aliases.get(company, {}).get("news", [company])
            record: dict[str, object] = {"company": company}
            for tier in TIERS:
                outcome = collect(
                    f"{news_aliases[0]} {seed[f'{tier}_query']}",
                    news_aliases,
                    list(seed[f"{tier}_terms"]),
                    headers,
                )
                record[tier] = outcome
                print(
                    f"  {seed['id']:26} {company:12} {tier:8} {outcome['status']:12}"
                    f" attr={outcome['count_attributed']:4} raw={outcome['count_raw']:4}",
                    flush=True,
                )
                time.sleep(PACE_SECONDS)
            observations.append(record)
        results.append(
            {
                "seed_id": seed["id"],
                "title": seed["title"],
                "category": seed["category"],
                "division": seed["division"],
                "category_query": seed["category_query"],
                "feature_query": seed["feature_query"],
                "companies": observations,
            }
        )
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%d")
    out = OUT_DIR / f"news-axis-v3-{stamp}.json"
    out.write_text(
        json.dumps(
            {
                "config_version": config["version"],
                "query_version": config["query_version"],
                "window_days": WINDOW_DAYS,
                "max_pages": MAX_PAGES,
                "page_size": PAGE_SIZE,
                "tiers": list(TIERS),
                "coordinate_input": "count_attributed",
                "collected_at": datetime.now(UTC).isoformat(),
                "seeds": results,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"\nwrote {out}")
    return out


def percentile(values: list[float], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = fraction * (len(ordered) - 1)
    low = math.floor(position)
    high = math.ceil(position)
    if low == high:
        return ordered[low]
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def tier_sums(seed: dict, tier: str) -> tuple[int, int, bool]:
    lg = 0
    competitor = 0
    complete = True
    for record in seed["companies"]:
        outcome = record[tier]
        if outcome["status"] not in OK_STATUSES:
            complete = False
        value = int(outcome["count_attributed"])
        if record["company"] == "LG전자":
            lg = value
        else:
            competitor += value
    return lg, competitor, complete


def activity(total: int, cap: float) -> float:
    if cap <= 0:
        return 0.0
    return min(100.0, 100 * math.log1p(total) / math.log1p(cap))


def deficit(lg: int, competitor_total: int, competitor_count: int) -> float | None:
    if competitor_total == 0:
        return None
    average = competitor_total / competitor_count
    return round(100 * max(0.0, 1 - lg / average), 2)


def verdict(row: dict, x_tier: str, y_tier: str) -> str:
    if not row[f"{x_tier}_complete"] or not row[f"{y_tier}_complete"]:
        return "PARTIAL"
    if float(row[f"{x_tier}_x"]) < MINIMUM_MARKET_ACTIVITY:
        return "LOW_ACTIVITY"
    if row[f"{y_tier}_y"] is None:
        return "FEATURE_UNPROVEN"
    return "READY"


def analyze(path: Path) -> dict:
    payload = json.loads(path.read_text(encoding="utf-8"))
    comparable = [seed for seed in payload["seeds"] if seed.get("status") != "NOT_COMPARABLE"]
    caps = {tier: percentile([float(tier_sums(seed, tier)[1]) for seed in comparable], 0.95) for tier in TIERS}
    rows = []
    for seed in comparable:
        row: dict[str, object] = {"seed_id": seed["seed_id"], "title": seed["title"]}
        for tier in TIERS:
            lg, competitor, complete = tier_sums(seed, tier)
            row[f"{tier}_lg"] = lg
            row[f"{tier}_competitor_sum"] = competitor
            row[f"{tier}_complete"] = complete
            row[f"{tier}_x"] = round(activity(competitor, caps[tier]), 2)
            row[f"{tier}_y"] = deficit(lg, competitor, len(seed["companies"]) - 1)
        row["verdict_category_only"] = verdict(row, "category", "category")
        row["verdict_feature_only"] = verdict(row, "feature", "feature")
        row["verdict_split"] = verdict(row, "category", "feature")
        rows.append(row)
    return {
        "source": path.name,
        "query_version": payload.get("query_version"),
        "p95_competitor_news_sum": {tier: round(caps[tier], 2) for tier in TIERS},
        "minimum_market_activity": MINIMUM_MARKET_ACTIVITY,
        "rows": rows,
    }


def latest_collection() -> Path:
    candidates = sorted(OUT_DIR.glob("news-axis-v3-2*.json"))
    if not candidates:
        raise SystemExit("no v3 collection found; run without --analyze first")
    return candidates[-1]


def _fmt(value: float | None) -> str:
    return "-" if value is None else f"{value:.1f}"


def main(argv: list[str]) -> int:
    path = latest_collection() if "--analyze" in argv else run_collection()
    report = analyze(path)
    out = OUT_DIR / f"news-axis-v3-analysis-{datetime.now(UTC).strftime('%Y%m%d')}.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nP95 competitor news sum: {report['p95_competitor_news_sum']}")
    print(f"{'seed':26} {'catX':>6} {'catY':>6} {'featX':>6} {'featY':>6}  {'cat-only':14} {'feat-only':14} split")
    for row in report["rows"]:
        print(
            f"{row['seed_id']:26} {row['category_x']:6.1f} {_fmt(row['category_y']):>6}"
            f" {row['feature_x']:6.1f} {_fmt(row['feature_y']):>6}  "
            f"{row['verdict_category_only']:14} {row['verdict_feature_only']:14} {row['verdict_split']}"
        )
    print(f"\nwrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

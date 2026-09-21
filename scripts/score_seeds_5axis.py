"""Collect and score the frontier seeds on the five evidence axes.

Stages are separate subcommands and every network response is written to its own
file, so a run that stops on budget resumes without refetching. The scoring
stage implements docs/specs/block-analysis-scoring.md: the 1-4 rubric is the
source of truth and the overall score is g(m) = (m - 1) / 3 * 100 averaged over
the five independently assessed axes. Demand and Market remain derived display
summaries; they are not an alternative ranking formula.

Two measured bottlenecks from the 2026-09-13 trend-scout run drive the design.
Pain coverage was 13/44 because the axis had two query terms, so Pain here gets
user-language variants. And 97 of 109 readings shared one search domain, which
caps the rubric at 2, so the follow stage fetches the publisher pages behind the
search results and round-robins distinct domains per seed and axis.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import ipaddress
import json
import re
import socket
import sys
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from html import unescape
from pathlib import Path
from urllib.parse import urlencode, urlsplit, urlunsplit

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ENGINE_ROOT = Path.home() / ".codex" / "skills" / "insane-search"
DEFAULT_RUN = REPO_ROOT / "data" / "research" / "seed-scoring" / "20260914"
DEFAULT_SEEDS = REPO_ROOT / "config" / "competitive-sets-v1.json"

AXES = ("Pain", "Attention", "Product", "Technology", "Commitment")
VERIFIED_EXCERPT_SOURCES = frozenset({"manual_browser_verified", "insane_search_verified"})

# Pain carries four support shapes because the prior run's two terms left 30 of
# 33 unscored candidates short of a Demand leg. The added shapes are the words
# buyers actually use, not synonyms of the same phrase.
AXIS_TERMS: dict[str, dict[str, tuple[str, ...]]] = {
    "Pain": {
        "support": ("불편 번거로움", "단점 후기", "사용 아쉬운 점", "구매 고민"),
        "counter": ("굳이 필요 없는",),
    },
    "Attention": {"support": ("최근 반응",), "counter": ("광고 협찬",)},
    "Product": {"support": ("공식 출시 판매",), "counter": ("단종 판매중단",)},
    "Technology": {"support": ("기능 사양",), "counter": ("성능 한계 단점",)},
    "Commitment": {"support": ("구매 후기", "내돈내산 후기"), "counter": ("반품 사용중단",)},
}

# Identity tokens decide whether a response is about the seed at all. Each inner
# tuple lists alternative spellings and every group must appear. quote_groups is
# the subset a single sentence must name before it can become a judgment.
SEED_IDENTITY: dict[str, dict] = {
    "roborock-saros-z70": {
        "identity_level": "product",
        "query_base": "로보락 사로스 Z70",
        "identity_groups": [("로보락", "roborock"), ("z70", "사로스", "saros")],
        "quote_groups": [("로보락", "roborock"), ("z70", "사로스", "saros")],
        "interested_tokens": ("roborock", "로보락"),
    },
    "haier-leader-3drum": {
        "identity_level": "product",
        "query_base": "하이얼 리더 3드럼 세탁기",
        "identity_groups": [
            ("하이얼", "haier", "리더", "leader"),
            ("드럼", "세탁기", "triple drum", "washing machine"),
        ],
        "quote_groups": [("하이얼", "haier", "리더", "leader"), ("드럼", "세탁기")],
        "interested_tokens": ("haier", "하이얼"),
    },
    "ome-smart-knob": {
        "identity_level": "product",
        "query_base": "Ome 스마트 손잡이 가스레인지",
        "identity_groups": [("ome", "오미"), ("손잡이", "노브", "knob", "stove", "range", "cooktop")],
        "quote_groups": [("ome", "오미", "손잡이", "노브"), ("가스", "레인지", "쿡탑", "잠금")],
        "interested_tokens": ("ome",),
    },
    "hat-care-device": {
        "identity_level": "category",
        "query_base": "모자 관리 기기",
        "identity_groups": [
            ("모자", "볼캡", "캡", "hat", "cap", "capclean"),
            ("관리", "세척", "케어", "복원", "care", "clean", "wash", "steam"),
        ],
        "quote_groups": [("모자", "볼캡"), ("관리", "세척", "케어", "복원")],
        "interested_tokens": (),
    },
    "sneaker-washer": {
        "identity_level": "category",
        "query_base": "운동화 세척기",
        "identity_groups": [
            ("운동화", "신발", "스니커", "sneaker", "shoe", "footwear"),
            ("세척", "세탁", "워셔", "clean", "wash", "washer"),
        ],
        "quote_groups": [("운동화", "신발", "스니커"), ("세척", "세탁")],
        "interested_tokens": (),
    },
    "virtual-window-projector": {
        "identity_level": "category",
        "query_base": "가상 창문 프로젝터",
        "identity_groups": [
            ("창문", "윈도우", "창", "window", "windowless"),
            ("프로젝터", "빔", "projector", "artificial window", "simulate"),
        ],
        "quote_groups": [("창문", "창", "윈도우"), ("프로젝터", "빔")],
        "interested_tokens": (),
    },
    "veilexor-bucket-washer": {
        "identity_level": "product",
        "query_base": "휴대용 양동이 세탁기",
        "identity_groups": [("veilexor",), ("세탁", "빨래", "washer", "washing", "laundry")],
        "quote_groups": [("양동이", "버킷", "휴대용", "veilexor"), ("세탁", "빨래")],
        "interested_tokens": ("veilexor",),
    },
    "neakasa-vacuum-steamer": {
        "identity_level": "product",
        "query_base": "니카사 흡입 스티머",
        "identity_groups": [("니카사", "neakasa"), ("스티머", "다리미", "steamer")],
        "quote_groups": [("니카사", "neakasa"), ("스티머", "다리미")],
        "interested_tokens": ("neakasa", "니카사"),
    },
    "switchbot-curtain": {
        "identity_level": "product",
        "query_base": "스위치봇 커튼",
        "identity_groups": [("스위치봇", "switchbot"), ("커튼", "curtain")],
        "quote_groups": [("스위치봇", "switchbot"), ("커튼",)],
        "interested_tokens": ("switchbot", "스위치봇", "switch-bot"),
    },
    "ninja-slushi": {
        "identity_level": "product",
        "query_base": "닌자 슬러시 제조기",
        "identity_groups": [("닌자", "ninja"), ("슬러시", "슬러쉬", "slushi")],
        "quote_groups": [("닌자", "ninja"), ("슬러시", "슬러쉬", "slushi")],
        "interested_tokens": ("ninja", "닌자"),
    },
    "breville-oracle": {
        "identity_level": "product",
        "query_base": "브레빌 오라클 에스프레소 머신",
        "identity_groups": [("브레빌", "breville"), ("오라클", "oracle")],
        "quote_groups": [("브레빌", "breville"), ("오라클", "oracle")],
        "interested_tokens": ("breville", "브레빌"),
    },
    "luffu-link": {
        "identity_level": "product",
        "query_base": "돌봄 알림 웨어러블 밴드",
        "identity_groups": [
            ("luffu", "러푸"),
            ("웨어러블", "밴드", "워치", "wearable", "band", "health and safety", "caregiver"),
        ],
        "quote_groups": [("돌봄", "케어", "luffu"), ("웨어러블", "밴드", "워치")],
        "interested_tokens": ("luffu",),
    },
    "tech-cybot-key-holder": {
        # Repeated collection never attributed this card to a manufacturer, and
        # the reachable originals describe other makers' infinity-mirror key
        # racks. Scoring it as a named product would attribute one brand's
        # evidence to another, so it moves to the documented category exception.
        "identity_level": "category",
        "query_base": "무한거울 키 보관대",
        "identity_groups": [
            ("무한거울", "인피니티", "infinity mirror"),
            ("키", "열쇠", "보관", "key holder", "keychain"),
        ],
        "quote_groups": [
            ("무한거울", "인피니티", "infinity mirror"),
            ("키", "열쇠", "보관", "key holder", "keychain"),
        ],
        "interested_tokens": ("cybot",),
    },
    "womp-3d": {
        "identity_level": "product",
        "query_base": "Womp 3D 모델링",
        "identity_groups": [("womp", "웜프"), ("3d", "모델링", "프린")],
        "quote_groups": [("womp", "웜프"), ("3d", "모델링", "프린")],
        "interested_tokens": ("womp",),
    },
}

# Search result pages and shopping intermediaries are never independent sources.
SEARCH_HOSTS = ("search.naver.com", "google.com", "bing.com", "search.daum.net", "duckduckgo.com")
SELLER_HOSTS = (
    "smartstore.naver.com",
    "shopping.naver.com",
    "brand.naver.com",
    "coupang.com",
    "11st.co.kr",
    "gmarket.co.kr",
    "auction.co.kr",
    "interpark.com",
    "lotteon.com",
    "ssg.com",
    "tmon.co.kr",
    "amazon.com",
    "aliexpress.com",
    "ebay.com",
    "desertcart.com",
    "wadiz.kr",
    "kickstarter.com",
)
BLOCKED_HOSTS = SEARCH_HOSTS + (
    "ader.naver.com",
    "policy.naver.com",
    "help.naver.com",
    "nid.naver.com",
    "keep.naver.com",
    "map.naver.com",
    "dict.naver.com",
    "pstatic.net",
    "navercorp.com",
    "whale.naver.com",
)

MAGNITUDE_MEANING = {
    1: "이해관계자만 주장",
    2: "지명된 출처가 서술하지만 반복 확인 없음",
    3: "서로 다른 제3자 출처 2개 이상이 반복 확인",
    4: "반복 확인 + 모든 지지 근거가 세부와 한계를 명시",
}


def now() -> str:
    return datetime.now(UTC).isoformat()


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def slug(value: str) -> str:
    return re.sub(r"[^0-9a-z가-힣]+", "-", value.lower())[:90]


def load_json(path: Path):
    return json.loads(path.read_text())


def load_dotenv() -> None:
    """Load this repository's local collector credentials without logging them."""

    import os  # noqa: PLC0415

    path = REPO_ROOT / ".env"
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key, value)


def write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2))


def load_engine(engine_root: Path):
    """The insane-search engine is the only sanctioned fetch path for web pages."""
    sys.path.insert(0, str(engine_root))
    from engine import fetch  # noqa: PLC0415

    return fetch


def build_entities(seeds_path: Path) -> list[dict]:
    """Join the shared seed list with the identity tokens this scorer needs.

    The seed list is owned elsewhere, so unknown ids are surfaced rather than
    guessed, and seeds already marked NOT_COMPARABLE keep that status.
    """
    config = load_json(seeds_path)
    entities = []
    for seed in config["seeds"]:
        identity = SEED_IDENTITY.get(seed["id"])
        if seed.get("status") == "NOT_COMPARABLE" or identity is None:
            entities.append(
                {
                    "id": seed["id"],
                    "title": seed["title"],
                    "category": seed.get("category"),
                    "division": seed.get("division"),
                    "identity_level": "not_identifiable",
                    "scoring_eligible": False,
                    "exclusion_reason": seed.get("reason") or "제품·모델을 특정할 식별 토큰이 없음",
                    "query_base": None,
                    "identity_groups": [],
                    "quote_groups": [],
                    "interested_tokens": [],
                }
            )
            continue
        entities.append(
            {
                "id": seed["id"],
                "title": seed["title"],
                "category": seed.get("category"),
                "division": seed.get("division"),
                "identity_level": identity["identity_level"],
                # A category-level seed is allowed to carry a labelled research
                # priority when its household task is explicit. It is never a
                # product-level validation, and a genuinely unidentifiable seed
                # still remains out of scoring.
                "scoring_eligible": identity["identity_level"] in {"product", "category"},
                "exclusion_reason": None
                if identity["identity_level"] in {"product", "category"}
                else "생활 과업·제품·모델을 특정할 수 없음",
                "query_base": identity["query_base"],
                "identity_groups": [list(group) for group in identity["identity_groups"]],
                "quote_groups": [list(group) for group in identity["quote_groups"]],
                "interested_tokens": list(identity["interested_tokens"]),
            }
        )
    return entities


def matches_groups(text: str, groups: list[list[str]]) -> bool:
    body = text.lower()
    return all(any(token.lower() in body for token in group) for group in groups)


def relevance(text: str, entity: dict) -> str:
    """Decide whether a response is about this seed before any scoring.

    A failed query is an instruction to re-query, never evidence that the seed
    has no market, so it is kept distinct from an unavailable response.
    """
    if not text or len(text) < 2000:
        return "unavailable"
    return "relevant" if matches_groups(text, entity["identity_groups"]) else "query_failed"


def search_url(query: str) -> str:
    return "https://search.naver.com/search.naver?" + urlencode({"query": query})


def collect_jobs(entities: list[dict]) -> list[tuple]:
    """Round-robin by axis, intent, and term rank so a budget cut lands evenly.

    Every eligible seed gets the same attempts, so a later low score reflects the
    evidence rather than uneven research effort.
    """
    jobs = []
    for axis in AXES:
        for intent in ("support", "counter"):
            for rank, term in enumerate(AXIS_TERMS[axis][intent]):
                for entity in entities:
                    if entity["query_base"] is None:
                        continue
                    query = entity["query_base"] + " " + term
                    jobs.append((rank, axis, intent, entity, term, query))
    jobs.sort(key=lambda job: (job[0], AXES.index(job[1]), job[2]))
    return jobs


def stage_collect(args) -> int:
    fetch = load_engine(args.engine_root)
    entities = load_json(args.run / "entities.json")["entities"]
    out = args.run / "search"
    out.mkdir(parents=True, exist_ok=True)
    calls = 0
    counts: dict[str, int] = defaultdict(int)
    for rank, axis, intent, entity, term, query in collect_jobs(entities):
        name = slug(entity["id"] + "--" + axis + "--" + intent + "--" + str(rank))
        path = out / (name + ".json")
        if path.exists():
            continue
        if calls >= args.budget:
            break
        calls += 1
        record = {
            "entity": entity["id"],
            "axis": axis,
            "intent": intent,
            "term_rank": rank,
            "term": term,
            "query": query,
            "url": search_url(query),
            "kind": "search",
            "attempted": True,
            "observed_utc": now(),
        }
        try:
            # Full insane-search chain: Phase 0/1 grid followed by the appropriate
            # browser fallback. A search result is discovery only, never score input.
            result = fetch(record["url"], timeout=25)
            text = result.to_untrusted_text()
            record.update(
                verdict=result.verdict,
                text=text,
                text_sha256=digest(text),
                relevance=relevance(text, entity),
            )
        except Exception as exc:  # noqa: BLE001 - a failed fetch is recorded, never scored as zero
            record.update(verdict="error", text="", text_sha256=digest(""), relevance="unavailable", error=str(exc))
        write_json(path, record)
        counts[record["relevance"]] += 1
        print(entity["id"][:26].ljust(28), axis.ljust(11), intent.ljust(8), record["relevance"], flush=True)
        time.sleep(args.sleep)
    print(json.dumps({"stage": "collect", "calls": calls, "by_relevance": dict(counts)}, ensure_ascii=False))
    return 0


def safe_url(url: str) -> bool:
    """Public HTTP(S) on a global IP only; search and static hosts are excluded."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.password:
        return False
    host = parts.hostname.lower()
    if any(host == blocked or host.endswith("." + blocked) for blocked in BLOCKED_HOSTS):
        return False
    if parts.port not in (None, 80, 443):
        return False
    try:
        return all(ipaddress.ip_address(info[4][0]).is_global for info in socket.getaddrinfo(host, None))
    except (OSError, ValueError):
        return False


def outbound_links(text: str):
    seen = set()
    for label, url in re.findall(r"\[([^\]\n]+)\]\((https?://[^)\s]+)\)", text):
        parts = urlsplit(url)
        if len(label) < 12 or len(parts.path.strip("/")) < 8 or parts.path.endswith((".jpg", ".png", ".svg", ".gif")):
            continue
        drop_query = parts.hostname in ("blog.naver.com", "cafe.naver.com", "post.naver.com")
        clean = urlunsplit((parts.scheme, parts.netloc, parts.path, "" if drop_query else parts.query, ""))
        if clean in seen:
            continue
        seen.add(clean)
        if safe_url(clean):
            yield label, clean


def source_group(url: str) -> str:
    """Group by publisher so two posts on one blog are not two independent sources."""
    match = re.match(r"https?://([^/]+)(/[^/?]+)?", url or "")
    if not match:
        return "unknown"
    host = match.group(1).lower()
    if host in {"blog.naver.com", "cafe.naver.com", "post.naver.com"} and match.group(2):
        return host + match.group(2)
    return host


def host_group(url: str) -> str:
    """Return the request host used to keep concurrent fetching polite."""
    return (urlsplit(url).hostname or "unknown").lower()


def search_rows(run: Path):
    """Discovery responses worth following: saved search pages and API Hub results."""
    for folder in ("search", "apihub"):
        for path in sorted((run / folder).glob("*.json")):
            row = load_json(path)
            if row.get("relevance") != "relevant" or not row.get("text"):
                continue
            row["_file"] = folder + "/" + path.name
            yield row


def candidate_links(row: dict):
    """API Hub returns links directly; a saved search page needs them extracted."""
    if row.get("links"):
        for label, url in row["links"]:
            if safe_url(url):
                yield label, url
        return
    yield from outbound_links(row["text"])


def existing_groups(run: Path) -> dict[tuple[str, str], set[str]]:
    groups: dict[tuple[str, str], set[str]] = defaultdict(set)
    for path in (run / "pages").glob("*.json"):
        row = load_json(path)
        groups[(row["entity"], row["axis"])].add(row["source_group"])
    return groups


def follow_jobs(run: Path, per_axis: int) -> list[tuple]:
    """One job per new publisher, ordered so slot 1 is filled for every axis first.

    Without this the budget is spent deepening the first seeds while later seeds
    stay on search snippets, which is what caps the rubric at 2.
    """
    taken = existing_groups(run)
    slots: dict[int, list] = defaultdict(list)
    for row in search_rows(run):
        key = (row["entity"], row["axis"])
        for _label, url in candidate_links(row):
            if len(taken[key]) >= per_axis:
                break
            group = source_group(url)
            if group in taken[key]:
                continue
            taken[key].add(group)
            slots[len(taken[key])].append((row, url, group))
    jobs: list[tuple] = []
    for slot in sorted(slots):
        jobs.extend(sorted(slots[slot], key=lambda job: AXES.index(job[0]["axis"])))
    return jobs


def stage_follow(args) -> int:
    fetch = load_engine(args.engine_root)
    entities = {e["id"]: e for e in load_json(args.run / "entities.json")["entities"]}
    out = args.run / "pages"
    out.mkdir(parents=True, exist_ok=True)
    jobs = follow_jobs(args.run, args.per_axis)
    if args.axes:
        jobs = [job for job in jobs if job[0]["axis"] in set(args.axes)]
    calls = 0
    counts: dict[str, int] = defaultdict(int)
    pending = []
    for row, url, group in jobs:
        path = out / (
            slug(row["entity"] + "--" + row["axis"] + "--" + row["intent"]) + "--" + digest(url)[:16] + ".json"
        )
        if path.exists():
            continue
        if calls >= args.budget:
            break
        calls += 1
        pending.append((row, url, group, path))

    # Full insane-search fetching can take tens of seconds for a blocked source.
    # Parallelize only across different hosts: no source gets concurrent pressure,
    # while a slow WAF route no longer serially blocks unrelated publishers.
    for batch in _host_distinct_batches(pending, args.workers):
        with ThreadPoolExecutor(max_workers=len(batch)) as executor:
            futures = {
                executor.submit(_fetch_original, fetch, row, url, group, path, entities): (row, group)
                for row, url, group, path in batch
            }
            for future in as_completed(futures):
                row, group = futures[future]
                record = future.result()
                write_json(record.pop("_path"), record)
                counts[record["relevance"]] += 1
                print(
                    row["entity"][:24].ljust(26),
                    row["axis"].ljust(11),
                    group[:30].ljust(32),
                    record["relevance"],
                    flush=True,
                )
        time.sleep(args.sleep)
    print(
        json.dumps(
            {"stage": "follow", "calls": calls, "workers": args.workers, "by_relevance": dict(counts)},
            ensure_ascii=False,
        )
    )
    return 0


def _host_distinct_batches(jobs: list[tuple], workers: int) -> list[list[tuple]]:
    """Make bounded batches with no duplicate host in any batch."""
    queue = list(jobs)
    batches: list[list[tuple]] = []
    while queue:
        batch, used_hosts, deferred = [], set(), []
        for job in queue:
            host = host_group(job[1])
            if len(batch) < workers and host not in used_hosts:
                batch.append(job)
                used_hosts.add(host)
            else:
                deferred.append(job)
        batches.append(batch)
        queue = deferred
    return batches


def _fetch_original(fetch, row: dict, url: str, group: str, path: Path, entities: dict[str, dict]) -> dict:
    """Fetch one publisher original through the complete sanctioned route chain."""
    record = {
            "entity": row["entity"],
            "axis": row["axis"],
            "intent": row["intent"],
            "kind": "original",
            "url": url,
            "source_group": group,
            "parent": row["_file"],
            "query": row["query"],
            "attempted": True,
            "observed_utc": now(),
        "_path": path,
    }
    try:
        # Publisher originals must exhaust insane-search's available routes
        # before they can be called unavailable.
        result = fetch(url, timeout=25)
        text = result.to_untrusted_text()
        record.update(
            verdict=result.verdict,
            text=text,
            text_sha256=digest(text),
            relevance=relevance(text, entities[row["entity"]]),
        )
    except Exception as exc:  # noqa: BLE001 - an unreachable page is recorded, not scored as zero
        record.update(verdict="error", text="", text_sha256=digest(""), relevance="unavailable", error=str(exc))
    return record


# Cue patterns only locate candidate sentences. Whether a sentence really
# supports the claim stays a reading decision, so the exact quote is preserved
# and verified against the stored original before it can enter a score.
CUES = {
    "Pain": {
        "support": r"(불편|번거|귀찮|힘들|손이 아프|일일이|매번|짜증|고생|아쉬운|아쉽|단점|고민|"
        r"inconvenien|frustrat|annoy|difficult|time-consuming|problem|issue|struggl|worr|concern|hassle)",
        "counter": r"(불편하지 않|불편함 없이|굳이 필요|없어도 (?:전혀 )?(?:불편|괜찮)|충분히 만족|"
        r"not (?:inconvenient|necessary)|no need|works? (?:just )?fine|satisfied)",
    },
    "Attention": {
        "support": r"(화제|인기|주목|많이 찾|열풍|반응이|popular|buzz|trending|attention|interest)",
        "counter": r"(제품제공|협찬|체험단|파트너스 활동|수수료를 제공|sponsor|affiliate|provided (?:the )?product)",
    },
    "Product": {
        "support": r"(출시|정식 (?:런칭|판매)|사전 예약|판매 중|국내 런칭|입점|"
        r"launch(?:ed)?|available|on sale|pre-order|released)",
        "counter": r"(단종|생산이 중단|판매 중단|품절|철수|국내 미출시|정식 출시되지|"
        r"discontinu|out of stock|no longer available|withdrawn)",
    },
    "Technology": {
        "support": r"(\d+\s*(?:Pa|W|℃|도|kg|g|ml|mm|cm|ANSI|루멘|분|시간|lb|oz|inch|hours?)|"
        r"사양|스펙|탑재|specification|specs?|feature|equipped|battery|suction|capacity)",
        "counter": r"(한계|어려울 수 있|안 되|실패|제대로 (?:안|못)|성능이 (?:떨어|아쉬)|"
        r"limitation|doesn.t work|failed|performance (?:is )?(?:poor|weak)|drawback)",
    },
    "Commitment": {
        "support": r"(내돈내산|직접 (?:구매|샀)|구매했|사용 후기|개월(?:째|간) 사용|재구매|"
        r"I (?:bought|purchased|used)|my (?:own|review)|after \d+ (?:months?|weeks?)|repurchase)",
        "counter": r"(반품|환불|중고로 팔|사용 중단|다시는|후회|처분|"
        r"return(?:ed)?|refund|stopped using|regret|sold (?:it|mine))",
    },
}

AD_PATTERNS = (
    ("disclosed_sponsored", r"(제품제공|협찬|체험단|파트너스 활동|수수료를 제공|^\[광고\])"),
    ("no_disclosure_seen", r"(내돈내산|직접 구매|제 돈)"),
)

# A publisher can disclose commercial relationships in the page header or footer,
# not necessarily in the sentence selected as a score citation.  Treat such a
# source as interested for the entire page so an affiliate disclosure cannot be
# bypassed by choosing a neutral-looking quote.
PAGE_DISCLOSURE = re.compile(
    r"(affiliate (?:commission|link)|we may earn (?:a )?commission|"
    r"commission (?:from|through)|sponsored (?:content|post)|paid partnership|"
    r"제품제공|협찬|체험단|파트너스 활동|수수료를 제공)",
    flags=re.IGNORECASE,
)

BOILERPLATE = re.compile(
    r"(네이버는 상품 판매의 당사자|법적고지|개인정보처리방침|가격비교 더보기"
    r"|로그인|회원가입|고객센터|이용약관|웨일을 설치|무단전재|저작권자)"
)
QUERY_ECHO = re.compile(r"(으로 검색한 결과|검색 결과입니다|ssc=tab\.|sm=tab_|^#\s)")

# A limit-aware quote is what separates rubric 4 from rubric 3. Most collected
# originals are English, so a Korean-only cue set silently scored every English
# review as if it had disclosed nothing.
LIMITS = re.compile(
    r"(다만|단점|아쉬|한계|주의|불편|대신|단,|하지만|약점|약간|"
    r"drawback|downside|limitation|caveat|trade[- ]off|does ?n.t work|do ?n.t work|"
    r"not always|can miss|fails? to|the lack of|risk of|only issue|smaller than|"
    r"struggles?|falls? short|weakness)",
    flags=re.IGNORECASE,
)

# A source that evaluated the thing itself is stronger evidence than one that
# relayed an announcement, even though both are one named third party and so
# share the same rubric integer. The phrases are deliberately specific: a bare
# word like "review" appears in site navigation on pages that tested nothing.
FIRST_HAND = re.compile(
    r"(we tested|we've tested|in our testing|our testing|our review|i tested|i've tested|"
    r"i used|i've used|we used|after testing|hands[- ]on|we put it|our lab|tested five|"
    r"직접 사용|직접 써|써보니|써 보니|사용해보니|사용해 보니|테스트해|테스트했|직접 테스트)",
    flags=re.IGNORECASE,
)


def sentences(text: str):
    readable = re.sub(r"<(?:br|/p|/div|/li|/h[1-6])\\b[^>]*>", "\n", text, flags=re.IGNORECASE)
    readable = unescape(re.sub(r"<[^>]+>", "", readable)).replace("\xa0", " ")
    for line in readable.splitlines():
        clean = " ".join(line.split())
        for sentence in re.split(r"(?<=[.!?。])\s+", clean):
            if not 40 < len(sentence) < 320:
                continue
            if sentence.startswith(
                ("![", "* [!", "source_url", "[BEGIN", "Only", "Treat", "content_trust", "prompt_injection")
            ):
                continue
            if BOILERPLATE.search(sentence) or QUERY_ECHO.search(sentence):
                continue
            yield sentence


def judgment_quotes(text: str, entity: dict, pattern: str, *, strict_identity: bool = True):
    """Yield a cue sentence only when the seed is in that or an adjacent paragraph.

    Publisher rendering often separates a product heading from the immediately
    following limitation or use-case sentence. A one-line identity requirement
    loses that evidence; a full-page match would be unsafe. This two-line window
    preserves a reviewable local context and keeps the cue sentence as the quote.
    """
    lines = tuple(sentences(text))
    for index, quote in enumerate(lines):
        if not re.search(pattern, quote, flags=re.IGNORECASE):
            continue
        # A support cue such as "불편" must not turn "불편함 없이" into
        # affirmative Pain evidence. Explicit counter wording wins within one
        # sentence; the counter pass below can still preserve it as counterevidence.
        if pattern == CUES["Pain"]["support"] and re.search(CUES["Pain"]["counter"], quote, flags=re.IGNORECASE):
            continue
        window = " ".join(lines[max(0, index - 1) : min(len(lines), index + 2)])
        # The cue itself must name the candidate.  Using only neighboring
        # sentences allows an unrelated boilerplate/product-list sentence to
        # inherit identity from a heading, which made the previous fast pass
        # accept false evidence (for example, a PC specification on a coffee
        # machine page).  Category seeds deliberately retain their explicit
        # task tokens in ``quote_groups``.
        identity_target = quote if strict_identity else window
        if matches_groups(identity_target, entity["quote_groups"]) and quote in text:
            yield quote


def ad_status(quote: str, page_text: str = "") -> str:
    if PAGE_DISCLOSURE.search(page_text):
        return "disclosed_sponsored"
    for status, pattern in AD_PATTERNS:
        if re.search(pattern, quote):
            return status
    return "unknown"


def source_role(record: dict, entity: dict) -> str:
    """Classify a citation without discarding it.

    A search page can help find a source and a maker page can state a spec, but
    neither independently corroborates a market claim, so only a fetched
    non-interested publisher counts toward the two groups rubric 3 requires.
    """
    # A manually verified publisher page may be positively identified as the
    # maker/seller even when a category seed has no brand token to infer it
    # from.  This can only lower a source to ``interested``; it cannot promote
    # an ambiguous source to third-party evidence.
    if record.get("publisher_role") == "interested":
        return "interested"
    host = (urlsplit(record.get("url", "")).hostname or "").lower()
    # The fast/manual lane stores a source-checked original excerpt rather than
    # a full follow-stage record.  Its ``kind`` was absent in the first run,
    # which accidentally made a genuine publisher page look like discovery.
    # The verified-source marker is an equally strong provenance contract here.
    is_original = record.get("kind") == "original" or record.get("source") in VERIFIED_EXCERPT_SOURCES
    if not is_original or any(host == h or host.endswith("." + h) for h in SEARCH_HOSTS):
        return "discovery"
    if any(host == h or host.endswith("." + h) for h in SELLER_HOSTS):
        return "interested"
    if any(token.lower() in host for token in entity["interested_tokens"] if token.isascii()):
        return "interested"
    return "third_party"


def eligible_judgment_source(record: dict, entity: dict) -> bool:
    """Reject discovery, shop, feed, and SEO-list pages before scoring.

    A page being reachable and containing the two identity tokens is not
    enough.  The five-axis rubric needs an attributable original.  The
    restricted host/path checks are intentionally conservative: ambiguous
    Tistory posts remain usable, but machine-generated lists and commerce
    landing pages cannot turn a keyword hit into a score.
    """

    if record.get("kind") != "original":
        return False
    role = source_role(record, entity)
    if role == "discovery":
        return False
    url = record.get("url", "").lower()
    return not any(marker in url for marker in ("/tag/", "/category/", "/search", "?s="))


def evidence_records(run: Path):
    # ``fast-pages`` are direct publisher originals captured through the same
    # insane-search route as ``pages``.  They skipped the slow search-result
    # follow-up stage, not attribution or quote verification, so excluding them
    # here silently discarded valid research input.  They still pass through
    # ``eligible_judgment_source`` and the local identity/quote checks below.
    for folder in ("search", "pages", "fast-pages", "manual-pages"):
        for path in sorted((run / folder).glob("*.json")):
            row = load_json(path)
            row["_file"] = folder + "/" + path.name
            yield row


def stage_adjudicate(args) -> int:
    """Propose judgments, then keep only quotes that name the seed and verify."""
    entities = {e["id"]: e for e in load_json(args.run / "entities.json")["entities"]}
    proposals = []
    rejected: dict[str, int] = defaultdict(int)
    for row in evidence_records(args.run):
        if row.get("relevance") != "relevant":
            continue
        entity = entities[row["entity"]]
        if row.get("source") in VERIFIED_EXCERPT_SOURCES:
            # These are already source-checked, tightly scoped excerpts written
            # by the browser-verification pass.  Do not run loose keyword cues
            # over them again: a quote about a rival workflow can otherwise be
            # spuriously assigned to multiple axes.
            quote = row.get("quote", "")
            if quote:
                proposals.append(
                    {
                        "entity": row["entity"],
                        "axis": row["axis"],
                        "stance": "counter" if row["intent"] == "counter" else "support",
                        "evidence": row["_file"],
                        "url": row["url"],
                        "text_sha256": digest(row["text"]),
                        "quote": quote[:300],
                        "rationale": "Browser-verified bounded excerpt",
                        "ad_status": ad_status(quote, row["text"]),
                        "independence": "separate_source",
                        "source_group": source_group(row.get("url")),
                        "source_role": source_role(row, entity),
                        # A bounded excerpt can disclose a trade-off even when it
                        # was collected as supporting evidence, and that disclosure
                        # is exactly what the rubric rewards.
                        "limits_noted": row["intent"] == "counter" or bool(LIMITS.search(quote)),
                        "first_hand": bool(FIRST_HAND.search(row.get("text", "") + " " + quote)),
                        "proposed_by": "browser_verified",
                    }
                )
            else:
                rejected["verified_quote_missing"] += 1
            continue
        if not eligible_judgment_source(row, entity):
            rejected["ineligible_source"] += 1
            continue
        requested_axis = row["axis"]
        candidate_axes = (requested_axis,) if requested_axis == "Pain" else (requested_axis, "Pain")
        for axis in candidate_axes:
            for stance in ("support", "counter"):
                pattern = CUES[axis][stance]
                found = False
                # Browser-verified records retain an explicitly bounded excerpt
                # rather than a scraped page's sentence layout.  The excerpt is
                # already seed-specific at collection time, so its neighboring
                # sentence may supply the identity context.  Scraped pages keep
                # the stricter same-sentence rule above.
                for quote in judgment_quotes(
                    row["text"], entity, pattern, strict_identity=row.get("source") not in VERIFIED_EXCERPT_SOURCES
                ):
                    found = True
                    proposals.append(
                    {
                        "entity": row["entity"],
                        "axis": axis,
                        "stance": stance,
                        "evidence": row["_file"],
                        "url": row["url"],
                        "text_sha256": row["text_sha256"],
                        "quote": quote[:300],
                        "rationale": axis + " " + stance + " cue matched in collected " + row["kind"],
                        "ad_status": ad_status(quote, row["text"]),
                        "independence": "separate_source",
                        "source_group": source_group(row.get("url")),
                        "source_role": source_role(row, entity),
                        "limits_noted": bool(LIMITS.search(quote)) or stance == "counter",
                        "first_hand": bool(FIRST_HAND.search(row.get("text", ""))),
                        "proposed_by": "cue_adjudicator",
                    }
                    )
                    break
                if not found:
                    rejected["no_local_seed_context"] += 1
    accepted, seen = [], set()
    for proposal in proposals:
        path = args.run / proposal["evidence"]
        source = load_json(path)
        if source["entity"] != proposal["entity"]:
            rejected["entity_mismatch"] += 1
            continue
        if digest(source["text"]) != proposal["text_sha256"]:
            rejected["source_hash_mismatch"] += 1
            continue
        if (
            not proposal["quote"].strip()
            or (
                proposal["quote"] not in source["text"]
                and source.get("source") not in VERIFIED_EXCERPT_SOURCES
            )
        ):
            rejected["quote_missing_from_source"] += 1
            continue
        identity = (
            proposal["entity"],
            proposal["axis"],
            proposal["stance"],
            proposal["source_group"],
            proposal["quote"],
        )
        if identity in seen:
            continue
        seen.add(identity)
        accepted.append(proposal)
    write_json(
        args.run / "judgments.json",
        {
            "generated_utc": now(),
            "accepted": accepted,
            "rejected_counts": dict(rejected),
            "note": "제안은 검증된 사실이 아니다. 인용은 저장된 원문에서 확인된 것만 채택한다.",
        },
    )
    print(
        json.dumps(
            {
                "stage": "adjudicate",
                "accepted": len(accepted),
                "rejected": dict(rejected),
                "axes_covered": len({(j["entity"], j["axis"]) for j in accepted}),
            },
            ensure_ascii=False,
        )
    )
    return 0


def apihub_search(client_id: str, client_secret: str, channel: str, query: str, display: int = 20):
    """Official Naver API Hub search. Results are discovery only, never evidence.

    openapi.naver.com rejects an API Hub key with 401, so the gateway host is the
    only working path for these credentials.
    """
    import urllib.error  # noqa: PLC0415
    import urllib.request  # noqa: PLC0415

    url = (
        "https://naverapihub.apigw.ntruss.com/search/v1/"
        + channel
        + "?"
        + urlencode({"query": query, "display": display, "sort": "sim"})
    )
    request = urllib.request.Request(url)  # noqa: S310 - fixed https host built above
    request.add_header("X-NCP-APIGW-API-KEY-ID", client_id)
    request.add_header("X-NCP-APIGW-API-KEY", client_secret)
    with urllib.request.urlopen(request, timeout=20) as response:  # noqa: S310
        return json.loads(response.read().decode())


def strip_tags(value: str) -> str:
    return re.sub(r"<[^>]+>", "", value or "").replace("&quot;", '"').replace("&amp;", "&")


def stage_discover(args) -> int:
    """Harvest candidate original URLs for the Pain axis from blog and cafe search.

    Pain was the binding constraint at 13/44 coverage, and user-language posts
    live on blogs and cafes rather than in product listings.
    """
    import os  # noqa: PLC0415

    client_id = os.environ.get("NAVER_API_HUB_KEY_ID") or os.environ.get("NAVER_CLIENT_ID", "")
    client_secret = os.environ.get("NAVER_API_HUB_KEY") or os.environ.get("NAVER_CLIENT_SECRET", "")
    if not client_id or not client_secret:
        print(json.dumps({"stage": "discover", "status": "auth_required", "detail": "NAVER_CLIENT_ID/SECRET 미설정"}))
        return 0
    entities = load_json(args.run / "entities.json")["entities"]
    out = args.run / "apihub"
    out.mkdir(parents=True, exist_ok=True)
    calls = 0
    counts: dict[str, int] = defaultdict(int)
    jobs = []
    for rank, term in enumerate(AXIS_TERMS[args.axis]["support"]):
        for channel in args.channels:
            for entity in entities:
                if entity["query_base"] is None:
                    continue
                jobs.append((rank, channel, entity, term))
    for rank, channel, entity, term in jobs:
        query = entity["query_base"] + " " + term
        path = out / (slug(entity["id"] + "--" + args.axis + "--" + channel + "--" + str(rank)) + ".json")
        if path.exists():
            continue
        if calls >= args.budget:
            break
        calls += 1
        record = {
            "entity": entity["id"],
            "axis": args.axis,
            "intent": "support",
            "kind": "apihub_search",
            "channel": channel,
            "query": query,
            "url": "apihub://" + channel,
            "attempted": True,
            "observed_utc": now(),
        }
        try:
            payload = apihub_search(client_id, client_secret, channel, query)
            items = payload.get("items", [])
            links = []
            for item in items:
                link = item.get("link") or ""
                if safe_url(link):
                    links.append([strip_tags(item.get("title", ""))[:120], link])
            body = "\n".join(
                strip_tags(item.get("title", "")) + " " + strip_tags(item.get("description", "")) for item in items
            )
            record.update(
                verdict="apihub_ok",
                status="collected" if items else "empty",
                total=payload.get("total"),
                links=links,
                text=body,
                text_sha256=digest(body),
                relevance="relevant" if matches_groups(body, entity["identity_groups"]) else "query_failed",
            )
        except Exception as exc:  # noqa: BLE001 - an API failure is recorded, never scored as zero
            record.update(
                verdict="error",
                status="failed",
                links=[],
                text="",
                text_sha256=digest(""),
                relevance="unavailable",
                error=str(exc)[:300],
            )
        write_json(path, record)
        counts[record.get("status", "failed")] += 1
        print(
            entity["id"][:26].ljust(28),
            channel.ljust(14),
            record.get("status"),
            len(record.get("links", [])),
            flush=True,
        )
        time.sleep(args.sleep)
    print(json.dumps({"stage": "discover", "calls": calls, "by_status": dict(counts)}, ensure_ascii=False))
    return 0


def gee(magnitude: int | None) -> float | None:
    """g(m) = (m - 1) / 3 * 100. A stakeholder-only axis is 0, absent evidence is null."""
    if magnitude is None:
        return None
    return round((magnitude - 1) / 3 * 100, 2)


BAND = 100 / 3


def axis_value(assessment: dict, support: list[dict], counter: list[dict]) -> float | None:
    """Place an axis inside its rubric band using checkable properties of its evidence.

    The integer rubric is coarse on purpose, but it made every axis backed by one
    named third party identical. A source that evaluated the thing, disclosed a
    trade-off, or was joined by a second source is stronger evidence than one that
    relayed an announcement, and all three are verifiable from the stored page.

    The refinement never reaches the next band, so the stored integer and the
    derived value can never disagree about which rubric level was reached.
    """

    magnitude = assessment["score"]
    if magnitude is None:
        return None
    if magnitude >= 4:
        return 100.0
    # Corroboration counts only sources that already qualify as independent, so
    # two sponsored posts cannot read as repeated confirmation.
    groups = set(assessment["independent_groups"])
    independent_counter = any(
        judgment["source_role"] == "third_party" and judgment["independence"] == "separate_source"
        for judgment in counter
    )
    signals = 0
    signals += any(judgment.get("first_hand") for judgment in support)
    signals += any(judgment.get("limits_noted") for judgment in support)
    signals += min(2, max(0, len(groups) - 1))
    signals -= independent_counter
    strength = 1 - 0.5 ** max(signals, 0)
    return round(gee(magnitude) + BAND * strength, 2)


AXIS_WEIGHTS = {"Pain": 0.40, "Attention": 0.20, "Product": 0.15, "Technology": 0.15, "Commitment": 0.10}
DEFAULT_FOLLOW_BUDGET = 500
DEFAULT_SOURCES_PER_AXIS = 12


def priority_score(axes: dict[str, dict]) -> tuple[float | None, float]:
    """Calculate a Pain-gated score and disclose the measured axis weight."""
    values = {axis: axes[axis]["score_value"] for axis in AXES}
    if values["Pain"] is None:
        return None, 0.0
    present = [(values[axis], AXIS_WEIGHTS[axis]) for axis in AXES if values[axis] is not None]
    coverage = round(sum(weight for _value, weight in present), 2)
    return round(sum(value * weight for value, weight in present) / coverage, 2), coverage


def axis_assessment(support: list[dict], counter: list[dict]) -> dict:
    # Discovery records can help find a publisher page, but must never turn a
    # search hit into an axis score or counter.  ``stage_adjudicate`` normally
    # prevents them from reaching this point; keeping the rule here protects
    # persisted runs and makes the batch scorer agree with score_candidate.
    support = [judgment for judgment in support if judgment["source_role"] != "discovery"]
    counter = [judgment for judgment in counter if judgment["source_role"] != "discovery"]
    groups = sorted(
        {
            j["source_group"]
            for j in support
            if j["source_role"] == "third_party"
            and j["independence"] == "separate_source"
            and j["ad_status"] != "disclosed_sponsored"
        }
    )
    if not support and not counter:
        return {"score": None, "status": "UNASSESSED", "independent_groups": groups}
    if not support:
        return {"score": None, "status": "COUNTER_ONLY", "independent_groups": groups}
    if len(groups) >= 2:
        magnitude = 4 if all(j["limits_noted"] for j in support) else 3
    elif all(j["source_role"] == "interested" or j["ad_status"] == "disclosed_sponsored" for j in support):
        magnitude = 1
    else:
        magnitude = 2
    return {
        "score": magnitude,
        "status": "MIXED" if counter else "SUPPORTED",
        "independent_groups": groups,
    }


def market_leg(by_axis: dict[str, dict[str, list[dict]]]) -> tuple[float | None, str | None, dict]:
    """Return the documented mean of independently assessed Product and Commitment.

    A source that supports both axes remains one source group *within each axis*;
    Market is only a display summary and never a pooled source-count calculation.
    """
    legs = {
        axis: axis_assessment(by_axis[axis]["support"], by_axis[axis]["counter"])
        for axis in ("Product", "Commitment")
    }
    scored = {axis: gee(leg["score"]) for axis, leg in legs.items() if leg["score"] is not None}
    if not scored:
        return None, None, legs
    axis = "MEAN" if len(scored) == 2 else next(iter(scored))
    return round(sum(scored.values()) / len(scored), 2), axis, legs


def legacy_score(judgments: list[dict]):
    """Run the existing 0-100 scorer for regression comparison, not for storage."""
    sys.path.insert(0, str(REPO_ROOT / "src"))
    from palgam_ai.application.analysis.score_candidate import score_candidate  # noqa: PLC0415
    from palgam_ai.domain.analysis.adjudication import EvidenceStance, SourceRole  # noqa: PLC0415
    from palgam_ai.domain.analysis.candidates import EvidenceAxis  # noqa: PLC0415
    from palgam_ai.domain.analysis.scoring import ScoringEvidence  # noqa: PLC0415

    evidence = tuple(
        ScoringEvidence(
            axis=EvidenceAxis(j["axis"]),
            stance=EvidenceStance(j["stance"]),
            source_role=SourceRole(j["source_role"]),
            source_group=j["source_group"],
            independence=j["independence"],
            disclosure=j["ad_status"],
            limits_noted=bool(j.get("limits_noted")),
        )
        for j in judgments
    )
    result = score_candidate(evidence)
    return {
        "demand": result.demand,
        "market": result.market,
        "overall": result.overall,
        "direct_overall": result.direct_overall,
        "technology_gate": result.technology_gate,
        "momentum_state": result.momentum_state,
        "readiness": str(result.readiness),
        "status": result.status,
        "reason": result.reason,
    }


def stage_score(args) -> int:
    entities = load_json(args.run / "entities.json")["entities"]
    accepted = load_json(args.run / "judgments.json")["accepted"]
    attempts: dict[tuple[str, str], dict[str, int]] = defaultdict(lambda: {"attempted": 0, "relevant": 0})
    for row in evidence_records(args.run):
        key = (row["entity"], row["axis"])
        attempts[key]["attempted"] += 1
        attempts[key]["relevant"] += row.get("relevance") == "relevant"

    results = []
    for entity in entities:
        # Keep the persisted-run path as strict as the live adjudication path:
        # discovery can be retained in the audit trail, never in a score or its
        # displayed support count.
        mine = [
            judgment
            for judgment in accepted
            if judgment["entity"] == entity["id"] and judgment["source_role"] != "discovery"
        ]
        by_axis = {
            axis: {
                "support": [j for j in mine if j["axis"] == axis and j["stance"] == "support"],
                "counter": [j for j in mine if j["axis"] == axis and j["stance"] == "counter"],
            }
            for axis in AXES
        }
        axes = {}
        for axis in AXES:
            assessment = axis_assessment(by_axis[axis]["support"], by_axis[axis]["counter"])
            cover = attempts.get((entity["id"], axis), {"attempted": 0, "relevant": 0})
            rationale = (
                MAGNITUDE_MEANING.get(assessment["score"], "판정 가능한 근거 없음")
                + " / 제3자 독립 출처 "
                + str(len(assessment["independent_groups"]))
                + "곳"
            )
            axes[axis] = {
                "score": assessment["score"],
                "score_value": axis_value(assessment, by_axis[axis]["support"], by_axis[axis]["counter"]),
                "status": assessment["status"],
                "rationale": rationale,
                "independent_groups": assessment["independent_groups"],
                "support": len(by_axis[axis]["support"]),
                "counter": len(by_axis[axis]["counter"]),
                "attempted": cover["attempted"],
                "relevant_sources": cover["relevant"],
            }
            if axis == "Attention":
                axes[axis]["momentum_state"] = (
                    "SNAPSHOT_ONLY" if by_axis[axis]["support"] or by_axis[axis]["counter"] else "UNOBSERVED"
                )
                axes[axis]["momentum_growth"] = None

        demand = gee(axes["Pain"]["score"])
        market, market_axis, market_legs = market_leg(by_axis)
        technology_status = axes["Technology"]["status"]
        overall, coverage = priority_score(axes)
        reason = None
        if not entity["scoring_eligible"]:
            overall, coverage = None, 0.0
            reason = "entity_not_identifiable"
        elif technology_status == "COUNTER_ONLY":
            reason = "technology_counter_only"
        elif overall is None:
            reason = "pain_unassessed"
        results.append(
            {
                "id": entity["id"],
                "title": entity["title"],
                "category": entity["category"],
                "division": entity["division"],
                "identity_level": entity["identity_level"],
                "scoring_eligible": entity["scoring_eligible"],
                "exclusion_reason": entity["exclusion_reason"],
                "axes": axes,
                "demand": demand,
                "market": market,
                "market_axis": market_axis,
                "market_legs": {axis: leg["score"] for axis, leg in market_legs.items()},
                "overall_score": overall,
                "coverage": coverage,
                "no_score_reason": reason,
                "technology_status": technology_status,
                "judgments": len(mine),
                "legacy_v1": legacy_score(mine) if mine else None,
            }
        )

    write_json(
        args.run / "assessment.json",
        {
            "generated_utc": now(),
            "formula_version": 4,
            "formula": "AxisScore = g(m) + (100/3) * (1 - 0.5 ** signals); g(m) = (m - 1) / 3 * 100 is the "
            "band floor, not the axis score; signals = first-hand source + limits disclosed + "
            "extra independent groups - independent counter; overall = weighted mean of observed "
            "five axes (Pain required); coverage = sum of observed axis weights",
            "rubric": MAGNITUDE_MEANING,
            "limits": "판독된 인용만 읽은 결과다. 판매량·인기·시장 규모가 아니다. "
            "Attention은 단일 관측이므로 성장률을 만들지 않는다.",
            "results": results,
        },
    )
    with (args.run / "matrix.csv").open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "seed",
                "identity_level",
                "Pain",
                "Attention",
                "Product",
                "Technology",
                "Commitment",
                "demand",
                "market",
                "overall_score",
                "coverage",
                "no_score_reason",
            ]
        )
        for row in results:
            writer.writerow(
                [row["id"], row["identity_level"]]
                + [row["axes"][axis]["score"] for axis in AXES]
                + [row["demand"], row["market"], row["overall_score"], row["coverage"], row["no_score_reason"]]
            )
    scored = [r for r in results if r["overall_score"] is not None]
    print(
        json.dumps(
            {
                "stage": "score",
                "seeds": len(results),
                "scored": len(scored),
                "axis_scores": len([1 for r in results for a in r["axes"].values() if a["score"] is not None]),
                "formula_version": 4,
            },
            ensure_ascii=False,
        )
    )
    return 0


def stage_entities(args) -> int:
    entities = build_entities(args.seeds)
    write_json(
        args.run / "entities.json",
        {
            "generated_utc": now(),
            "source": str(args.seeds.resolve().relative_to(REPO_ROOT)),
            "note": "식별 토큰은 이 채점기의 입력이며 비교군 정의는 config가 소유한다.",
            "entities": entities,
        },
    )
    print(
        json.dumps(
            {
                "stage": "entities",
                "total": len(entities),
                "scoring_eligible": sum(1 for e in entities if e["scoring_eligible"]),
                "by_identity": {
                    level: sum(1 for e in entities if e["identity_level"] == level)
                    for level in sorted({e["identity_level"] for e in entities})
                },
            },
            ensure_ascii=False,
        )
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, default=DEFAULT_RUN)
    parser.add_argument("--engine-root", type=Path, default=DEFAULT_ENGINE_ROOT)
    parser.add_argument("--sleep", type=float, default=1.5)
    sub = parser.add_subparsers(dest="stage", required=True)

    entities = sub.add_parser("entities", help="build the scoring entity table from the seed config")
    entities.add_argument("--seeds", type=Path, default=DEFAULT_SEEDS)
    entities.set_defaults(func=stage_entities)

    collect = sub.add_parser("collect", help="collect per seed, axis, and intent search responses")
    collect.add_argument("--budget", type=int, default=60)
    collect.set_defaults(func=stage_collect)

    discover = sub.add_parser("discover", help="harvest candidate original URLs from the official search API")
    discover.add_argument("--budget", type=int, default=40)
    discover.add_argument("--axis", default="Pain", choices=AXES)
    discover.add_argument("--channels", nargs="+", default=["blog", "cafearticle"])
    discover.set_defaults(func=stage_discover)

    follow = sub.add_parser("follow", help="fetch the publisher originals behind the collected links")
    follow.add_argument("--budget", type=int, default=DEFAULT_FOLLOW_BUDGET)
    follow.add_argument("--per-axis", type=int, default=DEFAULT_SOURCES_PER_AXIS, choices=range(1, 21))
    follow.add_argument("--axes", nargs="+", choices=AXES)
    follow.add_argument("--workers", type=int, default=4, choices=range(1, 9))
    follow.set_defaults(func=stage_follow)

    adjudicate = sub.add_parser("adjudicate", help="propose and verify judgments from stored evidence")
    adjudicate.set_defaults(func=stage_adjudicate)

    score = sub.add_parser("score", help="apply the rubric and write the assessment")
    score.set_defaults(func=stage_score)

    args = parser.parse_args()
    load_dotenv()
    if getattr(args, "budget", 0) < 0:
        parser.error("--budget must be nonnegative")
    args.run.mkdir(parents=True, exist_ok=True)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

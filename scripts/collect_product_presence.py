"""제품 축(공식 라인업 존재 여부 0/1) 수집기.

insane-search 엔진으로 제조사 공식 카탈로그/카테고리 페이지를 수집하고,
시드별 기능 키워드 매칭 신호를 증분 저장한다. 최종 0/1 판정은 signals 를 근거로
별도 판정 파일에 기록한다. 검색 결과나 판매처 목록은 근거로 쓰지 않는다.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config" / "competitive-sets-v1.json"
OUT_DIR = ROOT / "data" / "research" / "competitive-positioning"
ENGINE_HOME = Path(os.environ.get("INSANE_SEARCH_HOME", Path.home() / ".codex" / "skills" / "insane-search"))
CACHE_DIR = Path(os.environ.get("PALGAM_PRODUCT_CACHE", Path.home() / ".insane-search" / "cache-palgam-product"))
EXCERPT_CHARS = 320
MAX_EXCERPTS = 3
PACE_SECONDS = 1.0

COMPANIES = ["LG전자", "삼성전자", "다이슨", "샤오미", "로보락"]

# 회사별 공식 라인업 근거 페이지. anchor 는 라인업 전체 목록이며 0(미보유) 판정의 근거가 된다.
SOURCES: dict[str, list[dict[str, str]]] = {
    "LG전자": [
        {"role": "anchor", "url": "https://www.lge.co.kr/sitemap"},
        {"role": "anchor", "url": "https://www.lge.co.kr/superCategory"},
        {"role": "category", "url": "https://www.lge.co.kr/vacuum-cleaners"},
        {"role": "category", "url": "https://www.lge.co.kr/washing-machines"},
        {"role": "category", "url": "https://www.lge.co.kr/wash-combo"},
        {"role": "category", "url": "https://www.lge.co.kr/lg-styler"},
        {"role": "category", "url": "https://www.lge.co.kr/shoe-care"},
        {"role": "category", "url": "https://www.lge.co.kr/system-ironing"},
        {"role": "category", "url": "https://www.lge.co.kr/electric-ranges"},
        {"role": "category", "url": "https://www.lge.co.kr/projectors"},
        {"role": "category", "url": "https://www.lge.co.kr/home-iot-product"},
        {"role": "category", "url": "https://www.lge.co.kr/lg-thinq"},
    ],
    "삼성전자": [
        {"role": "anchor", "url": "https://www.samsung.com/sec/info/sitemap/"},
        {"role": "anchor", "url": "https://www.samsung.com/sec/ai-products/"},
        {"role": "category", "url": "https://www.samsung.com/sec/vacuum-cleaners/all-vacuum-cleaners/"},
        {"role": "category", "url": "https://www.samsung.com/sec/washers-and-dryers/all-washers-and-dryers/"},
        {"role": "category", "url": "https://www.samsung.com/sec/airdressers-and-shoedressers/all-airdressers-and-shoedressers/"},
        {"role": "category", "url": "https://www.samsung.com/sec/electric-range/all-electric-range/"},
        {"role": "category", "url": "https://www.samsung.com/sec/projectors/all-projectors/"},
        {"role": "category", "url": "https://www.samsung.com/sec/smartthings-accessories/all-smartthings-accessories/"},
        {"role": "category", "url": "https://www.samsung.com/sec/watches/all-watches/"},
    ],
    "다이슨": [
        {"role": "anchor", "url": "https://www.dyson.co.kr/products"},
        {"role": "category", "url": "https://www.dyson.co.kr/products/cord-free"},
        {"role": "category", "url": "https://www.dyson.co.kr/products/air-quality"},
        {"role": "category", "url": "https://www.dyson.co.kr/products/hair-care"},
        {"role": "category", "url": "https://www.dyson.co.kr/products/lighting"},
        {"role": "category", "url": "https://www.dyson.co.kr/products/oral-care"},
        {"role": "category", "url": "https://www.dyson.co.kr/products/headphones"},
    ],
    "샤오미": [
        {"role": "anchor", "url": "https://www.mi.com/kr/product-list/"},
        {"role": "anchor", "url": "https://www.mi.com/global/product-list/"},
        {"role": "category", "url": "https://www.mi.com/kr/smart-home/"},
        {"role": "category", "url": "https://www.mi.com/kr/wearables/"},
        {"role": "category", "url": "https://www.mi.com/kr/life-style/"},
        {"role": "category", "url": "https://www.mi.com/global/smart-home/"},
        {"role": "category", "url": "https://www.mi.com/global/life-style/"},
    ],
    "로보락": [
        {"role": "anchor", "url": "https://global.roborock.com/collections/all"},
        {"role": "category", "url": "https://global.roborock.com/pages/robot-vacuums"},
        {"role": "category", "url": "https://global.roborock.com/pages/wet-dry-vacuums"},
        {"role": "category", "url": "https://global.roborock.com/pages/cordless-vacuum-cleaners"},
        {"role": "category", "url": "https://global.roborock.com/pages/washer-dryer-compare"},
        {"role": "category", "url": "https://global.roborock.com/pages/roborock-saros-z70"},
    ],
}

# 시드별 기능 키워드. base 는 상위 카테고리 보유 신호, feature 는 해당 기능 고유 신호다.
MATCHERS: dict[str, dict[str, list[str]]] = {
    "roborock-saros-z70": {
        "base": ["로봇청소기", "robot vacuum"],
        "feature": ["기계팔", "로봇팔", "robotic arm", "omnigrip", "flexiarm"],
    },
    "haier-leader-3drum": {
        "base": ["세탁기", "washer", "washing machine"],
        "feature": ["3드럼", "트리플 드럼", "triple drum", "분리세탁", "미니워시", "twinwash"],
    },
    "ome-smart-knob": {
        "base": ["전기레인지", "가스레인지", "cooktop"],
        "feature": ["스마트 손잡이", "자동 잠금", "잠금 노브", "smart knob", "안전 손잡이", "차일드록"],
    },
    "hat-care-device": {
        "base": ["의류관리기", "스타일러", "styler", "airdresser"],
        "feature": ["모자 관리", "모자 전용", "모자 케어", "hat care", "cap care"],
    },
    "sneaker-washer": {
        "base": ["슈케어", "슈드레서", "shoe care", "shoe dresser"],
        "feature": ["운동화 세척", "신발 세탁", "shoe washer", "sneaker wash", "세척기"],
    },
    "virtual-window-projector": {
        "base": ["프로젝터", "projector", "시네빔", "cinebeam", "freestyle"],
        "feature": ["가상 창문", "virtual window", "창문 모드", "앰비언트", "ambient mode"],
    },
    "veilexor-bucket-washer": {
        "base": ["세탁기", "washer", "washing machine"],
        "feature": ["양동이", "휴대용 세탁", "미니 세탁기", "portable washer", "bucket wash"],
    },
    "neakasa-vacuum-steamer": {
        "base": ["스티머", "steamer", "의류관리"],
        "feature": ["흡입 스티머", "vacuum steamer", "suction steam", "진공 스팀"],
    },
    "switchbot-curtain": {
        "base": ["스마트홈", "smart home", "smartthings", "thinq"],
        "feature": ["커튼", "curtain", "블라인드", "blind"],
    },
    "ninja-slushi": {
        "base": ["주방가전", "kitchen appliance", "life style"],
        "feature": ["슬러시", "slush", "frozen drink", "빙수"],
    },
    "breville-oracle": {
        "base": ["주방가전", "kitchen appliance", "life style"],
        "feature": ["에스프레소", "espresso", "커피머신", "coffee machine", "coffee maker"],
    },
    "luffu-link": {
        "base": ["워치", "watch", "밴드", "band", "wearable"],
        "feature": ["낙상", "fall detection", "sos", "긴급", "emergency"],
    },
    "tech-cybot-key-holder": {
        "base": ["인테리어", "interior", "life style"],
        "feature": ["무한거울", "infinity mirror", "키 보관", "key holder"],
    },
    "womp-3d": {
        "base": ["프린터", "printer"],
        "feature": ["3d 프린터", "3d printer", "3d printing"],
    },
}


def load_seeds() -> list[dict]:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    return [s for s in config["seeds"] if s.get("status") != "NOT_COMPARABLE"]


def cache_path(url: str) -> Path:
    key = re.sub(r"[^0-9a-zA-Z]+", "_", url).strip("_")[:120]
    return CACHE_DIR / f"{key}.json"


def classify(stop_reason: str | None, verdict: str | None) -> str:
    reason = (stop_reason or "").lower()
    if reason in {"auth_required", "paywall"}:
        return "auth_required"
    if reason in {"challenge", "blocked", "bot_detection", "forbidden"}:
        return "access_blocked"
    if reason in {"not_found", "404"}:
        return "not_found"
    if verdict in {"strong_ok", "weak_ok"}:
        return "collected"
    return "failed"


def fetch_source(url: str, refresh: bool = False) -> dict:
    path = cache_path(url)
    if path.exists() and not refresh:
        return json.loads(path.read_text(encoding="utf-8"))
    if str(ENGINE_HOME) not in sys.path:
        sys.path.insert(0, str(ENGINE_HOME))
    from engine import fetch

    started = datetime.now(UTC)
    try:
        result = fetch(url, enable_markdown=True)
        record = {
            "url": url,
            "final_url": result.final_url,
            "ok": bool(result.ok),
            "verdict": result.verdict,
            "stop_reason": result.stop_reason,
            "must_invoke_playwright_mcp": bool(getattr(result, "must_invoke_playwright_mcp", False)),
            "untried_routes": list(getattr(result, "untried_routes", []) or []),
            "text": (result.content or "") if result.ok else "",
            "content_length": len(result.content or ""),
        }
    except Exception as error:
        record = {
            "url": url,
            "final_url": url,
            "ok": False,
            "verdict": None,
            "stop_reason": f"exception:{type(error).__name__}",
            "must_invoke_playwright_mcp": False,
            "untried_routes": [],
            "text": "",
            "content_length": 0,
        }
    record["status"] = classify(record["stop_reason"], record["verdict"])
    record["fetched_at"] = started.isoformat()
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
    return record


def find_terms(text: str, terms: list[str]) -> list[dict]:
    lowered = text.lower()
    hits: list[dict] = []
    for term in terms:
        start = lowered.find(term.lower())
        if start < 0:
            continue
        left = max(0, start - EXCERPT_CHARS // 2)
        excerpt = re.sub(r"\s+", " ", text[left : left + EXCERPT_CHARS]).strip()
        hits.append({"term": term, "excerpt": excerpt})
        if len(hits) >= MAX_EXCERPTS:
            break
    return hits


def build_signals(seeds: list[dict], company: str, fetched: list[dict]) -> list[dict]:
    anchors = [p for p in fetched if p["role"] == "anchor"]
    signals: list[dict] = []
    for seed in seeds:
        matcher = MATCHERS[seed["id"]]
        base_hits: list[dict] = []
        feature_hits: list[dict] = []
        for page in fetched:
            text = page.get("text") or ""
            if not text:
                continue
            for hit in find_terms(text, matcher["base"]):
                base_hits.append({**hit, "url": page["final_url"], "role": page["role"]})
            for hit in find_terms(text, matcher["feature"]):
                feature_hits.append({**hit, "url": page["final_url"], "role": page["role"]})
        signals.append(
            {
                "seed_id": seed["id"],
                "company": company,
                "anchor_status": [{"url": p["final_url"], "status": p["status"]} for p in anchors],
                "pages_collected": sum(1 for p in fetched if p["status"] == "collected"),
                "pages_total": len(fetched),
                "base_hits": base_hits[:MAX_EXCERPTS],
                "feature_hits": feature_hits[:MAX_EXCERPTS],
            }
        )
    return signals


def collect(refresh: bool = False) -> dict:
    seeds = load_seeds()
    pages: dict[str, list[dict]] = {}
    signals: list[dict] = []
    stamp = datetime.now(UTC).strftime("%Y%m%d")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_DIR / f"product-signals-{stamp}.json"
    for company in COMPANIES:
        fetched: list[dict] = []
        for source in SOURCES[company]:
            record = fetch_source(source["url"], refresh=refresh)
            fetched.append({**source, **record})
            line = f"  {company:8} {record['status']:14} {record['content_length']:8} {source['url']}"
            print(line, flush=True)
            time.sleep(PACE_SECONDS)
        pages[company] = fetched
        signals.extend(build_signals(seeds, company, fetched))
        payload = {
            "version": "product-axis-v1",
            "collected_at": datetime.now(UTC).isoformat(),
            "companies_done": list(pages),
            "pages": {
                name: [{k: v for k, v in page.items() if k != "text"} for page in records]
                for name, records in pages.items()
            },
            "signals": signals,
        }
        out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[checkpoint] {company} -> {out_path}", flush=True)
    return {"path": str(out_path), "signals": len(signals)}


def main() -> int:
    parser = argparse.ArgumentParser(description="제품 축 라인업 존재 여부 수집")
    parser.add_argument("--refresh", action="store_true", help="캐시를 무시하고 다시 수집")
    args = parser.parse_args()
    summary = collect(refresh=args.refresh)
    print(f"wrote {summary['path']} ({summary['signals']} signals)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

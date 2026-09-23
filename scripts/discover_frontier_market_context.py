"""Discover market-context originals for every identifiable frozen frontier seed.

The output is a resumable discovery record, not an automatic claim about a
product's TAM.  A later normalizer must retain the source's definition, region,
currency, date, and exact values before a provisional market score is possible.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from datetime import UTC, datetime
from html import unescape
from pathlib import Path
from urllib.parse import unquote, urlencode, urlsplit

from palgam_ai.infrastructure.collection.insane_search_evidence import InsaneSearchEvidenceCollector

TAXONOMY_RULES = (
    # Dyson's official Spot+Scrub Ai page describes a wet-and-dry robot vacuum, not a
    # fabric/spot or steam cleaner, so it belongs to the robotic vacuum market.
    (
        re.compile(r"(roborock|deebot|360 vis nav|l20 ultra|q7b|spot\+scrub)", re.IGNORECASE),
        "robotic vacuum cleaner",
        "direct",
    ),
    (re.compile(r"(wandvac|v12s|v15|powerdetect|powerpro|rocket|rotator)", re.IGNORECASE), "vacuum cleaner", "direct"),
    (re.compile(r"air purifier|ac0920", re.IGNORECASE), "air purifier", "direct"),
    (re.compile(r"(oura|apple watch)", re.IGNORECASE), "wearable technology", "adjacent"),
    (re.compile(r"(hue|curtain)", re.IGNORECASE), "smart home", "adjacent"),
    (re.compile(r"(instant pot|ninja foodi)", re.IGNORECASE), "small kitchen appliances", "adjacent"),
    (re.compile(r"(besta|billy|havsta|ivar|vedding[eé])", re.IGNORECASE), "home furniture", "adjacent"),
    # Echo Show is a smart display; smart speaker reports are the nearest published parent market.
    (re.compile(r"echo show", re.IGNORECASE), "smart speaker", "adjacent"),
    (re.compile(r"apple tv", re.IGNORECASE), "streaming media device", "adjacent"),
    (re.compile(r"vision", re.IGNORECASE), "augmented reality headset", "direct"),
    (re.compile(r"anker prime", re.IGNORECASE), "consumer charging equipment", "adjacent"),
    (re.compile(r"pocket neo", re.IGNORECASE), "hair dryer", "direct"),
    (re.compile(r"sc 2 easyfix", re.IGNORECASE), "steam cleaner", "direct"),
    (re.compile(r"scalgo|washing machine", re.IGNORECASE), "washing machine", "adjacent"),
    (re.compile(r"dust mite", re.IGNORECASE), "vacuum cleaner", "adjacent"),
)
QUERY_SUFFIXES = ("market size forecast CAGR", "market report regional outlook")
SEARCH_ENDPOINT = "https://search.yahoo.com/search?"
LINK_RE = re.compile(r"\[([^\]\n]{4,})\]\((https?://[^)\s]+)\)")
# The engine may return the raw search HTML instead of markdown; only organic
# ("algo") result anchors are publisher originals.
HTML_ALGO_LINK_RE = re.compile(r'<a\b[^>]*\bdata-matarget="algo"[^>]*\bhref="(https?://[^"\s]+)"', re.IGNORECASE)


def market_mapping(title: str) -> tuple[str | None, str]:
    """Map a product name to an explicit conservative market scope."""

    for pattern, taxonomy, level in TAXONOMY_RULES:
        if pattern.search(title):
            return taxonomy, level
    return None, "unresolved"


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _slug(value: str) -> str:
    return re.sub(r"[^0-9a-z가-힣]+", "-", value.casefold()).strip("-")[:90]


def _write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _load_engine(engine_root: Path):
    sys.path.insert(0, str(engine_root))
    from engine import fetch  # noqa: PLC0415

    return fetch


def original_url(raw_url: str) -> str | None:
    """Unwrap a Yahoo result redirect without using its snippet as market evidence."""

    parsed = urlsplit(raw_url)
    host = (parsed.hostname or "").casefold()
    if host == "r.search.yahoo.com":
        match = re.search(r"/RU=([^/]+)/RK=", parsed.path)
        if match is None:
            return None
        raw_url = unquote(match.group(1))
        parsed = urlsplit(raw_url)
    if parsed.scheme != "https" or not parsed.hostname or not parsed.path.strip("/"):
        return None
    if parsed.hostname.casefold().endswith("yahoo.com"):
        return None
    return raw_url


def market_links(text: str) -> tuple[tuple[str, str], ...]:
    """Return unique publisher originals discovered in an engine-collected search page."""

    links = []
    seen = set()
    found = [*LINK_RE.findall(text)]
    found.extend(
        (urlsplit(raw).hostname or raw, raw) for raw in (unescape(item) for item in HTML_ALGO_LINK_RE.findall(text))
    )
    for label, raw_url in found:
        url = original_url(raw_url)
        if url is None or url in seen:
            continue
        seen.add(url)
        links.append((label, url))
    return tuple(links)


def discover(run: Path, *, engine_root: Path, sleep: float) -> int:
    """Save discovery-only market searches for every product/model entity."""

    entities = json.loads((run / "entities.json").read_text(encoding="utf-8"))["entities"]
    fetch = _load_engine(engine_root)
    calls = 0
    for entity in sorted(entities, key=lambda item: item["id"]):
        if not entity.get("scoring_eligible"):
            continue
        taxonomy, level = market_mapping(entity["title"])
        if taxonomy is None:
            continue
        for suffix in QUERY_SUFFIXES:
            path = run / "market-context-discovery" / f"{_slug(entity['id'])}--{_slug(suffix)}.json"
            if path.exists():
                continue
            query = f'"{taxonomy}" {suffix}'
            calls += 1
            record = {
                "kind": "market_discovery",
                "candidate_id": entity["id"],
                "candidate_title": entity["title"],
                "market_taxonomy": taxonomy,
                "mapping_level": level,
                "query": query,
                "url": SEARCH_ENDPOINT + urlencode({"q": query}),
                "attempted": True,
                "observed_utc": _now(),
            }
            try:
                result = fetch(record["url"], timeout=25)
                text = result.to_untrusted_text()
                record.update(verdict=result.verdict, text=text, text_sha256=_digest(text))
            except Exception as error:  # noqa: BLE001 - preserve failure for bounded resume
                record.update(verdict="error", text="", text_sha256=_digest(""), error_category=type(error).__name__)
            _write(path, record)
            print(f"{entity['id'][:35]:37} {taxonomy:30} {record['verdict']}", flush=True)
            time.sleep(sleep)
    print(json.dumps({"stage": "market_discover", "calls": calls}, ensure_ascii=False))
    return 0


def plan(run: Path, *, output_name: str) -> Path:
    """Build an all-source market-original plan from saved discovery responses."""

    by_candidate: dict[str, dict] = {}
    for path in sorted((run / "market-context-discovery").glob("*.json")):
        row = json.loads(path.read_text(encoding="utf-8"))
        candidate_id = row.get("candidate_id")
        if not candidate_id or not isinstance(row.get("text"), str):
            continue
        candidate = by_candidate.setdefault(
            candidate_id,
            {
                "candidate_id": candidate_id,
                "candidate_title": row["candidate_title"],
                "market_taxonomy": row["market_taxonomy"],
                "mapping_level": row["mapping_level"],
                "sources": [],
            },
        )
        known = {source["url"] for source in candidate["sources"]}
        for label, url in market_links(row["text"]):
            if url not in known:
                candidate["sources"].append({"label": label, "url": url})
                known.add(url)
    output = run / output_name
    if not output.exists():
        _write(
            output,
            {
                "schema": "palgam_ai.frontier_market_source_plan.v1",
                "source_run": str(run),
                "seeds": [by_candidate[candidate_id] for candidate_id in sorted(by_candidate)],
            },
        )
    print(output)
    return output


def collect(run: Path, *, engine_root: Path, plan_name: str, sleep: float) -> int:
    """Fetch every planned market publisher original through insane-search only."""

    fetch = _load_engine(engine_root)
    collector = InsaneSearchEvidenceCollector(fetch)
    plan_payload = json.loads((run / plan_name).read_text(encoding="utf-8"))
    calls = 0
    for seed in plan_payload["seeds"]:
        taxonomy = seed["market_taxonomy"]
        taxonomy_tokens = tuple(token for token in re.split(r"\W+", taxonomy.casefold()) if token)
        for source in seed["sources"]:
            path = run / "market-context-pages" / f"{_slug(seed['candidate_id'])}--{_digest(source['url'])[:16]}.json"
            if path.exists():
                continue
            calls += 1
            outcome = collector.collect_original(source["url"])
            text = outcome.text or ""
            record = {
                "kind": "market_original",
                "candidate_id": seed["candidate_id"],
                "candidate_title": seed["candidate_title"],
                "market_taxonomy": taxonomy,
                "mapping_level": seed["mapping_level"],
                "url": source["url"],
                "label": source["label"],
                "attempted": True,
                "observed_utc": _now(),
                "status": outcome.status.value,
                "engine_stop_reason": outcome.engine_stop_reason,
                "error_category": outcome.error_category,
                "text": text,
                "text_sha256": outcome.content_sha256 or _digest(text),
                "relevance": "relevant"
                if text and all(token in text.casefold() for token in taxonomy_tokens)
                else "query_failed",
            }
            _write(path, record)
            host = urlsplit(source["url"]).hostname or "unknown"
            print(f"{seed['candidate_id'][:35]:37} {host:34} {record['relevance']}", flush=True)
            time.sleep(sleep)
    print(json.dumps({"stage": "market_collect", "calls": calls}, ensure_ascii=False))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--engine-root", type=Path, default=Path.home() / ".codex" / "skills" / "insane-search")
    parser.add_argument("--sleep", type=float, default=0.2)
    parser.add_argument("--plan-output-name", default="frontier-market-source-plan-v1.json")
    parser.add_argument("--plan", action="store_true")
    parser.add_argument("--collect", action="store_true")
    parser.add_argument("--plan-name", default="frontier-market-source-plan-v1.json")
    args = parser.parse_args()
    if args.sleep < 0:
        parser.error("--sleep must be nonnegative")
    if args.plan:
        plan(args.run, output_name=args.plan_output_name)
        return 0
    if args.collect:
        return collect(args.run, engine_root=args.engine_root, plan_name=args.plan_name, sleep=args.sleep)
    return discover(args.run, engine_root=args.engine_root, sleep=args.sleep)


if __name__ == "__main__":
    raise SystemExit(main())

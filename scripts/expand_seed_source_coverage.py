"""Expand a frozen seed cohort to source-diverse, quote-ready citation coverage.

Discovery results are never citations.  The script records every engine response,
then follows only distinct, non-commerce publisher groups.  It is resumable: a
saved discovery response or original is never overwritten.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlencode, urlsplit, urlunsplit

from palgam_ai.application.analysis.adjudicate_evidence import _contains_alias
from palgam_ai.application.analysis.run_five_axis_evidence_batch import (
    SELLER_HOSTS,
    SPONSORED_RE,
    classify_source_role,
)
from palgam_ai.domain.analysis.candidates import CandidateEntity, CandidateMention
from palgam_ai.infrastructure.collection.insane_search_evidence import InsaneSearchEvidenceCollector

DISCOVERY_PROVIDERS = {
    "duckduckgo": "https://html.duckduckgo.com/html/?",
    "naver": "https://search.naver.com/search.naver?",
}
QUERY_SHAPES = (
    "review",
    "hands on",
    "user experience",
    "long term review",
    "buyer experience",
    "problems",
    "comparison",
    "testing",
    "forum discussion",
    "expert opinion",
    "후기",
    "사용기",
)
NAVER_QUERY_SHAPES = ("후기", "사용기", "리뷰", "장단점", "문제", "비교", "실사용", "테스트", "불편")
MANUAL_OR_AGGREGATOR_HOSTS = frozenset(
    {
        "manuals.plus",
        "manualslib.com",
        "manualzz.com",
        "accio.com",
        "price.com",
        "enuri.com",
        "danawa.com",
        "yellowit.co.kr",
    }
)
SOCIAL_HOSTS = frozenset({"youtube.com", "youtu.be", "tiktok.com", "instagram.com", "facebook.com"})
DISCOVERY_OR_REDIRECT_HOSTS = frozenset(
    {
        "search.naver.com",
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
        "in.naver.com",
        "search.11st.co.kr",
        "search.shopping.naver.com",
        "cr3.shopping.naver.com",
        "perplexity.ai",
        "yoda.wiki",
        "thewiki.kr",
    }
)
RETAILER_HOSTS = frozenset(
    {
        "freeship.co.kr",
        "sakurajapan.co.kr",
        "japansale.co.kr",
        "japanpost.co.kr",
        "onjapan.co.kr",
        "nishida.co.kr",
        "flygood.co.kr",
        "amazon.co.jp",
        "amazon.com",
        "esall.co.kr",
        "yes24.com",
        "tradeinn.com",
        "shop.kt.com",
    }
)
MARKDOWN_LINK_RE = re.compile(r"\[([^\]\n]{4,})\]\((https?://[^)\s]+)\)")
COMMERCE_CONTENT_RE = re.compile(
    r"(add to (?:cart|basket)|buy now|shop now|checkout|\bprice\s*:\s*[$₩€£]|"
    r"장바구니|구매하기|바로 구매|결제하기|판매가\s*[:：]|할인 쿠폰|제휴 링크)",
    flags=re.IGNORECASE,
)


def now() -> str:
    return datetime.now(UTC).isoformat()


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def slug(value: str) -> str:
    return re.sub(r"[^0-9a-z가-힣]+", "-", value.casefold()).strip("-")[:90]


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_engine(engine_root: Path):
    """Load the user-required insane-search engine as the sole network path."""

    sys.path.insert(0, str(engine_root))
    from engine import fetch  # noqa: PLC0415

    return fetch


def source_group(url: str) -> str:
    parsed = urlsplit(url)
    host = (parsed.hostname or "unknown").casefold().rstrip(".")
    first_path = next((part for part in parsed.path.split("/") if part), "")
    if host in {"blog.naver.com", "cafe.naver.com", "post.naver.com"} and first_path:
        return f"{host}/{first_path}"
    return host


def candidate_entity(entity: dict, url: str = "") -> CandidateEntity:
    return CandidateEntity(
        candidate_id=entity["id"],
        brand=entity["brand"],
        product_or_model=entity["product_or_model"],
        household_tasks=(entity.get("category") or entity["title"],),
        mentions=(CandidateMention("source_coverage", url or "https://source.invalid", entity["title"], None),),
    )


def is_eligible_source(url: str, entity: dict) -> bool:
    """Keep editorial, official, and attributable user sources; reject known filler."""

    parsed = urlsplit(url)
    host = (parsed.hostname or "").casefold().rstrip(".")
    if parsed.scheme != "https" or not host or not parsed.path.strip("/"):
        return False
    if host in SOCIAL_HOSTS or any(host.endswith(f".{social}") for social in SOCIAL_HOSTS):
        return False
    if host.endswith("naver.com") and host not in {"blog.naver.com", "cafe.naver.com", "post.naver.com"}:
        return False
    if any(host == blocked or host.endswith(f".{blocked}") for blocked in DISCOVERY_OR_REDIRECT_HOSTS):
        return False
    if any(host == seller or host.endswith(f".{seller}") for seller in SELLER_HOSTS):
        return False
    if any(host == retailer or host.endswith(f".{retailer}") for retailer in RETAILER_HOSTS):
        return False
    if any(host == excluded or host.endswith(f".{excluded}") for excluded in MANUAL_OR_AGGREGATOR_HOSTS):
        return False
    if any(marker in parsed.path.casefold() for marker in ("/tag/", "/category/", "/search", "?s=")):
        return False
    return bool(entity.get("identity_groups"))


def extract_links(text: str, entity: dict) -> tuple[tuple[str, str], ...]:
    """Extract clean result links without treating discovery text as evidence."""

    found: list[tuple[str, str]] = []
    seen: set[str] = set()
    for label, raw_url in MARKDOWN_LINK_RE.findall(text):
        parsed = urlsplit(raw_url)
        clean = urlunsplit(("https", parsed.netloc, parsed.path, parsed.query, ""))
        if clean in seen or not is_eligible_source(clean, entity):
            continue
        seen.add(clean)
        found.append((label, clean))
    return tuple(found)


def rank_link(label: str, url: str) -> tuple[int, str]:
    """Prefer identified reviews and accountable publishers before generic pages."""

    value = f"{label} {url}".casefold()
    review_tokens = ("review", "hands-on", "hands on", "tested", "테스트", "후기", "사용기")
    score = sum(token in value for token in review_tokens) * 5
    score += sum(token in value for token in ("problem", "issue", "단점", "문제", "comparison", "비교")) * 2
    if ".edu" in url or ".gov" in url:
        score += 3
    return (-score, url)


def select_distinct_sources(
    links: list[tuple[str, str]], *, existing_groups: set[str], limit: int | None
) -> tuple[tuple[str, str, str], ...]:
    selected: list[tuple[str, str, str]] = []
    seen = set(existing_groups)
    for label, url in sorted(links, key=lambda item: rank_link(*item)):
        group = source_group(url)
        if group in seen:
            continue
        seen.add(group)
        selected.append((label, url, group))
        if limit is not None and len(selected) == limit:
            break
    return tuple(selected)


def _discovery_path(run: Path, candidate_id: str, provider: str, shape: str) -> Path:
    return run / "source-coverage-discovery" / f"{slug(candidate_id)}--{provider}--{slug(shape)}.json"


def discovery_url(provider: str, endpoint: str, query: str) -> str:
    if provider == "naver":
        return endpoint + urlencode({"where": "web", "query": query})
    return endpoint + urlencode({"q": query})


def _citation_counts(run: Path, ledger_name: str) -> dict[str, int]:
    ledger = run / ledger_name
    if not ledger.is_file():
        return {}
    return {seed["candidate_id"]: int(seed["citation_count"]) for seed in read_json(ledger)["seeds"]}


def discover(run: Path, *, engine_root: Path, sleep: float, only_below: int | None, ledger_name: str) -> int:
    """Collect query-only discovery records through the engine, with no citation claim."""

    fetch = load_engine(engine_root)
    entities = {entity["id"]: entity for entity in read_json(run / "entities.json")["entities"]}
    coverage = _citation_counts(run, ledger_name)
    selected = sorted(
        entity_id
        for entity_id, entity in entities.items()
        if entity.get("scoring_eligible") and (only_below is None or coverage.get(entity_id, 0) < only_below)
    )
    calls = 0
    limited_providers = {
        row.get("provider")
        for path in (run / "source-coverage-discovery").glob("*.json")
        if (row := read_json(path)).get("verdict") == "rate_limited" and row.get("provider")
    }
    for candidate_id in selected:
        entity = entities[candidate_id]
        for provider, endpoint in DISCOVERY_PROVIDERS.items():
            if provider in limited_providers:
                continue
            shapes = NAVER_QUERY_SHAPES if provider == "naver" else QUERY_SHAPES
            for shape in shapes:
                path = _discovery_path(run, candidate_id, provider, shape)
                if path.exists():
                    continue
                query = f'"{entity["title"]}" {shape}'
                url = discovery_url(provider, endpoint, query)
                calls += 1
                record = {
                    "kind": "discovery",
                    "entity": candidate_id,
                    "provider": provider,
                    "query_shape": shape,
                    "query": query,
                    "url": url,
                    "attempted": True,
                    "observed_utc": now(),
                }
                try:
                    result = fetch(url, timeout=25)
                    text = result.to_untrusted_text()
                    record.update(verdict=result.verdict, text=text, text_sha256=digest(text))
                except Exception as error:  # noqa: BLE001 - preserve a failed query for later resume
                    record.update(verdict="error", text="", text_sha256=digest(""), error_category=type(error).__name__)
                write_json(path, record)
                print(f"{candidate_id[:32]:34} {provider:5} {shape:16} {record['verdict']}", flush=True)
                if record["verdict"] == "rate_limited":
                    limited_providers.add(provider)
                    break
                time.sleep(sleep)
    print(
        json.dumps(
            {"stage": "discover", "calls": calls, "rate_limited_providers": sorted(limited_providers)},
            ensure_ascii=False,
        )
    )
    return 0


def _existing_citation_groups(run: Path) -> dict[str, set[str]]:
    groups: dict[str, set[str]] = defaultdict(set)
    ledger = run / "evidence-ready-seed-citations-v1.json"
    if ledger.is_file():
        for seed in read_json(ledger)["seeds"]:
            groups[seed["candidate_id"]].update(citation["source_group"] for citation in seed["citations"])
    for folder in ("pages", "fast-pages", "manual-pages"):
        for path in (run / folder).glob("*.json"):
            row = read_json(path)
            candidate_id, group = row.get("entity"), row.get("source_group")
            if candidate_id and group:
                groups[candidate_id].add(group)
    return groups


def _discovery_links(run: Path, entities: dict[str, dict]) -> dict[str, list[tuple[str, str]]]:
    links: dict[str, list[tuple[str, str]]] = defaultdict(list)
    # The five-axis search snapshots were already collected through insane-search.
    # Reuse their discovery links instead of discarding successful responses when
    # a later search provider is rate-limited. They remain discovery-only here.
    for path in sorted((run / "search").glob("*.json")):
        row = read_json(path)
        candidate_id = row.get("entity")
        if candidate_id in entities and isinstance(row.get("text"), str):
            links[candidate_id].extend(extract_links(row["text"], entities[candidate_id]))
    for path in sorted((run / "source-coverage-discovery").glob("*.json")):
        row = read_json(path)
        candidate_id = row.get("entity")
        if (
            row.get("provider") not in DISCOVERY_PROVIDERS
            or candidate_id not in entities
            or not isinstance(row.get("text"), str)
        ):
            continue
        links[candidate_id].extend(extract_links(row["text"], entities[candidate_id]))
    return links


def plan(run: Path, *, per_seed: int | None, output_name: str) -> Path:
    """Select every eligible unique publisher original ahead of collection."""

    entities = {entity["id"]: entity for entity in read_json(run / "entities.json")["entities"]}
    citation_groups = _existing_citation_groups(run)
    links = _discovery_links(run, entities)
    selected = sorted(entity_id for entity_id, entity in entities.items() if entity.get("scoring_eligible"))
    seeds = []
    for candidate_id in selected:
        planned = select_distinct_sources(
            links[candidate_id],
            existing_groups=citation_groups[candidate_id],
            limit=per_seed,
        )
        seeds.append(
            {
                "candidate_id": candidate_id,
                "existing_distinct_source_groups": len(citation_groups[candidate_id]),
                "planned_distinct_source_groups": len(planned),
                "sources": [
                    {"label": label, "url": url, "source_group": group}
                    for label, url, group in planned
                ],
            }
        )
    path = run / output_name
    if not path.exists():
        write_json(
            path,
            {
                "schema": "palgam_ai.seed_source_coverage_plan.v1",
                "source_run": str(run),
                "per_seed": per_seed,
                "seeds": seeds,
            },
        )
    print(path)
    return path


def _page_path(run: Path, candidate_id: str, url: str) -> Path:
    return run / "source-coverage-pages" / f"{slug(candidate_id)}--{digest(url)[:16]}.json"


def _fetch_original(collector: InsaneSearchEvidenceCollector, entity: dict, source: dict, path: Path) -> dict:
    outcome = collector.collect_original(source["url"])
    text = outcome.text or ""
    identity_groups = entity["identity_groups"]
    relevant = bool(text) and all(any(_contains_alias(text, token) for token in group) for group in identity_groups)
    return {
        "entity": entity["id"],
        "kind": "original",
        "source_coverage": True,
        "url": source["url"],
        "source_group": source["source_group"],
        "label": source["label"],
        "attempted": True,
        "observed_utc": now(),
        "status": outcome.status.value,
        "engine_stop_reason": outcome.engine_stop_reason,
        "error_category": outcome.error_category,
        "text": text,
        "text_sha256": outcome.content_sha256 or digest(text),
        "relevance": "relevant" if relevant else "query_failed",
        "source_role": classify_source_role(source["url"], candidate_entity(entity, source["url"])).value,
        "_path": path,
    }


def _host_distinct_batches(jobs: list[tuple[dict, dict, Path]], workers: int) -> list[list[tuple[dict, dict, Path]]]:
    queue = list(jobs)
    batches = []
    while queue:
        batch, seen, deferred = [], set(), []
        for job in queue:
            host = (urlsplit(job[1]["url"]).hostname or "unknown").casefold()
            if len(batch) < workers and host not in seen:
                batch.append(job)
                seen.add(host)
            else:
                deferred.append(job)
        batches.append(batch)
        queue = deferred
    return batches


def round_robin_jobs(by_seed: dict[str, list[tuple[dict, dict, Path]]]) -> list[tuple[dict, dict, Path]]:
    """Give every seed its next publisher attempt before deepening any one seed."""

    pending = {candidate_id: list(jobs) for candidate_id, jobs in by_seed.items()}
    ordered = []
    while pending:
        for candidate_id in sorted(tuple(pending)):
            ordered.append(pending[candidate_id].pop(0))
            if not pending[candidate_id]:
                del pending[candidate_id]
    return ordered


def collect(run: Path, *, engine_root: Path, plan_name: str, workers: int, sleep: float) -> int:
    """Follow planned originals only through insane-search, continuing after failures."""

    fetch = load_engine(engine_root)
    collector = InsaneSearchEvidenceCollector(fetch)
    entities = {entity["id"]: entity for entity in read_json(run / "entities.json")["entities"]}
    plan_payload = read_json(run / plan_name)
    by_seed: dict[str, list[tuple[dict, dict, Path]]] = defaultdict(list)
    for seed in plan_payload["seeds"]:
        entity = entities[seed["candidate_id"]]
        for source in seed["sources"]:
            path = _page_path(run, entity["id"], source["url"])
            if not path.exists():
                by_seed[entity["id"]].append((entity, source, path))
    jobs = round_robin_jobs(by_seed)
    counts: dict[str, int] = defaultdict(int)
    for batch in _host_distinct_batches(jobs, workers):
        with ThreadPoolExecutor(max_workers=len(batch)) as executor:
            futures = {
                executor.submit(_fetch_original, collector, entity, source, path): source
                for entity, source, path in batch
            }
            for future in as_completed(futures):
                record = future.result()
                path = record.pop("_path")
                write_json(path, record)
                counts[record["relevance"]] += 1
                print(f"{record['entity'][:32]:34} {record['source_group'][:36]:38} {record['relevance']}", flush=True)
        time.sleep(sleep)
    print(json.dumps({"stage": "collect", "calls": len(jobs), "by_relevance": dict(counts)}, ensure_ascii=False))
    return 0


def _quote(text: str, groups: list[list[str]]) -> str | None:
    lines = tuple(line.strip() for line in text.splitlines() if line.strip())
    choices = []
    for index, line in enumerate(lines):
        if not 20 <= len(line) <= 500 or line.startswith(("#", "*", "[", "!")) or "http" in line:
            continue
        window = " ".join(lines[max(0, index - 1) : min(len(lines), index + 2)])
        if all(any(_contains_alias(window, token) for token in group) for group in groups):
            choices.append(line)
    return max(choices, key=len, default=None)


def citation_is_eligible(row: dict, quote: str | None) -> bool:
    """Accept attributable non-commercial originals only; discovery remains excluded."""

    if row.get("source_role") != "third_party" or quote is None:
        return False
    text = row.get("text")
    if not isinstance(text, str):
        return False
    return SPONSORED_RE.search(text) is None and COMMERCE_CONTENT_RE.search(text) is None


def build_ledger(run: Path, *, minimum: int, output_name: str) -> Path:
    """Write a truthful source-coverage ledger; missing coverage stays explicit."""

    entities = {entity["id"]: entity for entity in read_json(run / "entities.json")["entities"]}
    baseline_payload = read_json(run / "evidence-ready-seed-citations-v1.json")
    baseline = {seed["candidate_id"]: seed for seed in baseline_payload["seeds"]}
    citations: dict[str, list[dict]] = defaultdict(list)
    seen: dict[str, set[str]] = defaultdict(set)
    for candidate_id, seed in baseline.items():
        for citation in seed["citations"]:
            seen[candidate_id].add(citation["source_group"])
            citations[candidate_id].append(citation)
    for path in sorted((run / "source-coverage-pages").glob("*.json")):
        row = read_json(path)
        candidate_id = row.get("entity")
        entity = entities.get(candidate_id)
        if entity is None or row.get("status") != "collected" or row.get("relevance") != "relevant":
            continue
        group = row.get("source_group")
        quote = _quote(row.get("text", ""), entity["identity_groups"])
        if not group or group in seen[candidate_id] or not citation_is_eligible(row, quote):
            continue
        seen[candidate_id].add(group)
        citations[candidate_id].append(
            {
                "quote": quote,
                "url": row["url"],
                "source_group": group,
                "source_role": row["source_role"],
                "document_sha256": row["text_sha256"],
                "document_path": str(path.relative_to(run)),
                "scoring_input": False,
            }
        )
    seeds = []
    for candidate_id in sorted(entity_id for entity_id, entity in entities.items() if entity.get("scoring_eligible")):
        seed = baseline.get(candidate_id, {"title": entities[candidate_id]["title"]})
        # `minimum` is a readiness threshold, never a storage ceiling.  Keeping
        # every passing source lets later audits choose a context-appropriate
        # subset without silently losing already collected evidence.
        seed_citations = citations[candidate_id]
        seeds.append(
            {
                "candidate_id": candidate_id,
                "title": seed["title"],
                "citation_count": len(seed_citations),
                "coverage_status": "ready" if len(seed_citations) >= minimum else "insufficient",
                "citations": seed_citations,
            }
        )
    ready = all(seed["coverage_status"] == "ready" for seed in seeds)
    output = run / output_name
    if not output.exists():
        write_json(
            output,
            {
                "schema": "palgam_ai.seed_source_coverage_ledger.v2",
                "source_run": str(run),
                "cohort_status": "EVIDENCE_READY_NOT_HUMAN_APPROVED" if ready else "INSUFFICIENT_SOURCE_COVERAGE",
                "minimum_distinct_citations_per_seed": minimum,
                "detail": (
                    "Citations are exact quotes from non-commercial third-party originals and "
                    "preserve provenance only; they are not automatic scores or market inputs."
                ),
                "seeds": seeds,
            },
        )
    print(output)
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--engine-root", type=Path, default=Path.home() / ".codex" / "skills" / "insane-search")
    parser.add_argument("--sleep", type=float, default=0.4)
    sub = parser.add_subparsers(dest="stage", required=True)
    discover_parser = sub.add_parser("discover")
    discover_parser.add_argument(
        "--only-below",
        type=int,
        default=None,
        help="Only expand seeds below this existing citation-count threshold; never a citation ceiling.",
    )
    discover_parser.add_argument("--ledger-name", default="seed-source-coverage-ledger-v2.json")
    discover_parser.set_defaults(
        func=lambda args: discover(
            args.run,
            engine_root=args.engine_root,
            sleep=args.sleep,
            only_below=args.only_below,
            ledger_name=args.ledger_name,
        )
    )
    plan_parser = sub.add_parser("plan")
    plan_parser.add_argument(
        "--per-seed",
        type=int,
        default=0,
        help="Optional per-seed ceiling; 0 (the default) collects every eligible distinct publisher.",
    )
    plan_parser.add_argument("--output-name", default="seed-source-coverage-plan-v1.json")
    plan_parser.set_defaults(
        func=lambda args: plan(
            args.run,
            per_seed=None if args.per_seed == 0 else args.per_seed,
            output_name=args.output_name,
        )
        and 0
    )
    collect_parser = sub.add_parser("collect")
    collect_parser.add_argument("--plan-name", default="seed-source-coverage-plan-v1.json")
    collect_parser.add_argument("--workers", type=int, choices=range(1, 7), default=4)
    collect_parser.set_defaults(
        func=lambda args: collect(
            args.run,
            engine_root=args.engine_root,
            plan_name=args.plan_name,
            workers=args.workers,
            sleep=args.sleep,
        )
    )
    ledger_parser = sub.add_parser("ledger")
    ledger_parser.add_argument("--minimum", type=int, default=20)
    ledger_parser.add_argument("--output-name", default="seed-source-coverage-ledger-v1.json")
    ledger_parser.set_defaults(
        func=lambda args: build_ledger(
            args.run,
            minimum=args.minimum,
            output_name=args.output_name,
        )
        and 0
    )
    args = parser.parse_args()
    if args.sleep < 0:
        parser.error("--sleep must be nonnegative")
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

"""Run the bounded public-API seed batch in parallel source lanes.

The batch deliberately uses one product-level query per operational seed.  It
does not turn an empty response, a rate limit, or an authentication failure
into an activity zero.  Each seed/source/query gets its own JSON artifact so a
later category/feature query round can be added without overwriting this run.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from palgam_ai.infrastructure.collection.public_api_collectors import collect_public_source

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "competitive-sets-v2.json"
ENTITY_PATH = ROOT / "data" / "research" / "seed-scoring" / "20260915" / "entities.json"
OUTPUT_DIR = ROOT / "data" / "research" / "seed-scoring" / "20260915" / "public-api"
SOURCES = ("hn", "github", "arxiv", "youtube")
MAX_PAGES = 1
PAGE_SIZE = 30
ARXIV_PACE_SECONDS = 1.1
BATCH_VERSION = "public-api-product-v1"


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


def load_product_seeds() -> list[dict[str, Any]]:
    """Join v2 seed metadata with the persisted product identity list."""

    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    config_by_id = {seed["id"]: seed for seed in config["seeds"]}
    entities = json.loads(ENTITY_PATH.read_text(encoding="utf-8"))["entities"]
    products: list[dict[str, Any]] = []
    for entity in entities:
        if not entity.get("scoring_eligible") or entity.get("identity_level") != "product":
            continue
        config_seed = config_by_id.get(entity["id"])
        if not config_seed:
            raise ValueError(f"seed {entity['id']} is missing from competitive-sets-v2")
        query = str(entity.get("query_base") or "").strip()
        if not query:
            raise ValueError(f"product seed {entity['id']} has no query_base")
        products.append(
            {
                "id": entity["id"],
                "title": entity.get("title"),
                "category": config_seed.get("category"),
                "division": config_seed.get("division"),
                "identity_level": entity.get("identity_level"),
                "scoring_eligible": bool(entity.get("scoring_eligible")),
                "query": query,
                "query_kind": "product",
                "query_version": config.get("query_version"),
                "config_version": config.get("version"),
            }
        )
    if len(products) != 11:
        raise ValueError(f"expected 11 product seeds, found {len(products)}")
    return products


def _safe_exception_detail(_source: str) -> str:
    """Return a stable failure detail without leaking URLs or credentials."""

    return "collector exception"


def collect_source_lane(source: str, seeds: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Collect every seed for one source; source lanes run concurrently."""

    if source not in SOURCES:
        raise ValueError(f"unsupported lane: {source}")
    rows: list[dict[str, Any]] = []
    last_arxiv_request = 0.0
    credentials = {}
    if source == "github" and os.getenv("GITHUB_TOKEN"):
        credentials["GITHUB_TOKEN"] = os.environ["GITHUB_TOKEN"]
    if source == "youtube" and os.getenv("YOUTUBE_API_KEY"):
        credentials["YOUTUBE_API_KEY"] = os.environ["YOUTUBE_API_KEY"]

    for seed in seeds:
        if source == "arxiv":
            elapsed = time.monotonic() - last_arxiv_request
            if last_arxiv_request and elapsed < ARXIV_PACE_SECONDS:
                time.sleep(ARXIV_PACE_SECONDS - elapsed)
        started_at = utc_now()
        query = seed["query"]
        try:
            result = collect_public_source(
                source,
                (query,),
                max_pages=MAX_PAGES,
                page_size=PAGE_SIZE,
                credentials=credentials,
            )
            if source == "arxiv":
                last_arxiv_request = time.monotonic()
            query_run = result.get("query_runs", [{}])[0]
            if not isinstance(query_run, dict):
                query_run = {}
            status = str(result.get("status", "failed"))
            detail = str(result.get("detail") or "")
            source_rows = result.get("rows", [])
            if not isinstance(source_rows, list):
                source_rows = []
        except Exception:
            status = "failed"
            detail = _safe_exception_detail(source)
            query_run = {"query": query, "query_index": 0, "status": status, "row_count": 0, "pages": []}
            source_rows = []
        completed_at = utc_now()
        rows.append(
            {
                "batch_version": BATCH_VERSION,
                "seed_id": seed["id"],
                "seed_title": seed["title"],
                "category": seed["category"],
                "division": seed["division"],
                "identity_level": seed["identity_level"],
                "scoring_eligible": seed["scoring_eligible"],
                "source": source,
                "query": query,
                "query_kind": seed["query_kind"],
                "query_version": seed["query_version"],
                "config_version": seed["config_version"],
                "query_index": 0,
                "status": status,
                "detail": detail,
                "started_at": started_at,
                "collected_at": completed_at,
                "query_run": query_run,
                "rows": source_rows,
                "row_count": len(source_rows),
            }
        )
    return rows


def _artifact_name(record: dict[str, Any]) -> str:
    digest = hashlib.sha256(str(record["query"]).encode("utf-8")).hexdigest()[:10]
    return f"{record['seed_id']}__{record['source']}__q{record['query_index']}-{digest}.json"


def main() -> None:
    seeds = load_product_seeds()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    collected: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=len(SOURCES), thread_name_prefix="public-api") as executor:
        futures = {executor.submit(collect_source_lane, source, seeds): source for source in SOURCES}
        for future in as_completed(futures):
            source = futures[future]
            try:
                collected.extend(future.result())
            except Exception:
                # Keep the seed x source matrix complete even if a lane crashes.
                for seed in seeds:
                    now = utc_now()
                    collected.append(
                        {
                            "batch_version": BATCH_VERSION,
                            "seed_id": seed["id"],
                            "seed_title": seed["title"],
                            "category": seed["category"],
                            "division": seed["division"],
                            "identity_level": seed["identity_level"],
                            "scoring_eligible": seed["scoring_eligible"],
                            "source": source,
                            "query": seed["query"],
                            "query_kind": seed["query_kind"],
                            "query_version": seed["query_version"],
                            "config_version": seed["config_version"],
                            "query_index": 0,
                            "status": "failed",
                            "detail": "source lane exception",
                            "started_at": now,
                            "collected_at": now,
                            "query_run": {
                                "query": seed["query"],
                                "query_index": 0,
                                "status": "failed",
                                "row_count": 0,
                                "pages": [],
                            },
                            "rows": [],
                            "row_count": 0,
                        }
                    )

    collected.sort(key=lambda record: (record["seed_id"], record["source"], record["query_index"]))
    manifest_records: list[dict[str, Any]] = []
    for record in collected:
        path = OUTPUT_DIR / _artifact_name(record)
        path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        manifest_records.append(
            {
                "path": str(path.relative_to(ROOT)),
                "seed_id": record["seed_id"],
                "source": record["source"],
                "query": record["query"],
                "query_kind": record["query_kind"],
                "status": record["status"],
                "row_count": record["row_count"],
                "collected_at": record["collected_at"],
            }
        )
    status_counts = Counter(record["status"] for record in collected)
    source_status_counts = Counter((record["source"], record["status"]) for record in collected)
    manifest = {
        "batch_version": BATCH_VERSION,
        "generated_at": utc_now(),
        "query_kind": "product",
        "query_source": str(ENTITY_PATH.relative_to(ROOT)),
        "config_source": str(CONFIG_PATH.relative_to(ROOT)),
        "product_seed_count": len(seeds),
        "category_only_seed_count_excluded": 3,
        "sources": list(SOURCES),
        "max_pages": MAX_PAGES,
        "page_size": PAGE_SIZE,
        "parallelism": "one lane per source; arxiv requests paced serially within its lane",
        "status_counts": dict(sorted(status_counts.items())),
        "source_status_counts": {
            f"{source}:{status}": count
            for (source, status), count in sorted(source_status_counts.items())
        },
        "record_count": len(manifest_records),
        "records": manifest_records,
    }
    (OUTPUT_DIR / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {"output_dir": str(OUTPUT_DIR), "record_count": len(collected), "status_counts": dict(status_counts)}
        )
    )


if __name__ == "__main__":
    main()

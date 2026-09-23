"""Re-fetch prototype sources through insane-search and save a compact audit.

Every host has at most one in-flight request. External text remains untrusted;
the audit stores hashes and expected-token checks instead of the full body.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit


def _load_fetch(engine_root: Path) -> Any:
    sys.path.insert(0, str(engine_root))
    from engine import fetch

    return fetch


def _audit_host(fetch: Any, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    audited: list[dict[str, Any]] = []
    for row in rows:
        result = fetch(row["url"], timeout=25, max_attempts=None)
        content_folded = result.content.casefold()
        tokens = [str(token) for token in row.get("expectedTokens", [])]
        audited.append(
            {
                "id": row["id"],
                "field": row["field"],
                "url": row["url"],
                "ok": result.ok,
                "verdict": result.verdict,
                "extractionSource": result.extraction_source,
                "contentSha256": hashlib.sha256(result.content.encode()).hexdigest() if result.content else None,
                "contentLength": len(result.content),
                "expectedTokens": tokens,
                "matchedTokens": [token for token in tokens if token.casefold() in content_folded],
                "tokenCheckApplicable": bool(tokens),
                "allExpectedTokensMatched": (
                    all(token.casefold() in content_folded for token in tokens) if tokens else None
                ),
                "stopReason": result.stop_reason,
                "gridExhausted": result.grid_exhausted,
                "untriedRoutes": result.untried_routes,
                "mustInvokePlaywrightMcp": result.must_invoke_playwright_mcp,
                "summary": result.summary,
            }
        )
    return audited


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--engine-root", type=Path, default=Path.home() / ".codex" / "skills" / "insane-search"
    )
    args = parser.parse_args()

    fetch = _load_fetch(args.engine_root)
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    by_host: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in manifest["sources"]:
        by_host[urlsplit(row["url"]).netloc].append(row)

    audited: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=min(6, len(by_host))) as executor:
        futures = [executor.submit(_audit_host, fetch, rows) for rows in by_host.values()]
        for future in as_completed(futures):
            audited.extend(future.result())

    audited.sort(key=lambda row: row["id"])
    output = {
        "version": "block-detail-source-audit-v1",
        "engine": "insane-search",
        "parallelism": "different hosts parallel; same host sequential",
        "sources": audited,
        "summary": {
            "total": len(audited),
            "accessible": sum(row["ok"] for row in audited),
            "tokenChecksPassed": sum(row["allExpectedTokensMatched"] is True for row in audited),
            "requiresPlaywrightMcp": sum(row["mustInvokePlaywrightMcp"] for row in audited),
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(output["summary"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

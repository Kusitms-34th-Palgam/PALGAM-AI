"""Re-collect the legacy comparison cohort's market originals for the V10 contract.

The 2026-09-18 legacy cohort stored only normalized market numbers, so the V10
load contract (which requires a definition/value quote for every stored market
value) cannot be satisfied from the saved artifacts. This script re-fetches only
the already-recorded source URLs through the approved insane-search engine and
preserves the raw original in a new, append-only run directory.

It never re-scores M and never invents a value: it captures the original text and
the exact source line that carries each previously recorded number so a reviewer
can confirm or reject the mapping.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

SKILL_HOME = Path.home() / ".codex" / "skills" / "insane-search"
USD_YEAR_RE = re.compile(
    r"USD\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*(?:billion|bn)",
    flags=re.IGNORECASE,
)
CAGR_RE = re.compile(
    r"CAGR\s*(?:of)?\s*([0-9]+(?:\.[0-9]+)?)\s*%",
    flags=re.IGNORECASE,
)


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _fetch(url: str):
    """Import the approved engine lazily so the module stays importable in CI."""

    sys.path.insert(0, str(SKILL_HOME))
    from engine import fetch as engine_fetch  # noqa: PLC0415

    return engine_fetch(url)


def _candidate_lines(text: str, taxonomy: str) -> list[str]:
    """Return the source lines that mention both USD/billion and the taxonomy."""

    tokens = tuple(token for token in re.split(r"\W+", taxonomy.casefold()) if len(token) > 1)
    found: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or len(line) > 4_000:
            continue
        lowered = line.casefold()
        if "usd" not in lowered:
            continue
        if not USD_YEAR_RE.search(line):
            continue
        if tokens and not all(token in lowered for token in tokens):
            continue
        found.append(line)
    return found


def _cagr_lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip() and CAGR_RE.search(line)][:20]


def collect_one(candidate_id: str, target: dict) -> dict:
    url = target["url"]
    try:
        result = _fetch(url)
    except Exception as error:  # noqa: BLE001 - recorded as a collection status
        return {
            "candidate_id": candidate_id,
            "url": url,
            "publisher": target["publisher"],
            "collection_status": "failed",
            "failure": f"{type(error).__name__}: {error}",
        }
    content = result.to_untrusted_text() if hasattr(result, "to_untrusted_text") else str(result)
    ok = bool(getattr(result, "ok", False))
    digest = hashlib.sha256(content.encode()).hexdigest()
    return {
        "candidate_id": candidate_id,
        "url": url,
        "publisher": target["publisher"],
        "market_taxonomy": target["taxonomy"],
        "collection_status": "collected" if ok and content else "empty",
        "retrieved_at": datetime.now(UTC).isoformat(),
        "content_sha256": digest,
        "content_length": len(content),
        "recorded": {
            "current_size": target["current_size"],
            "current_year": target["current_year"],
            "previous_size": target["previous_size"],
            "previous_year": target["previous_year"],
            "forecast_cagr": target["forecast_cagr"],
        },
        "candidate_value_lines": _candidate_lines(content, target["taxonomy"]),
        "candidate_cagr_lines": _cagr_lines(content),
        "content": content,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--pace-seconds", type=float, default=1.0)
    parser.add_argument("--force", action="store_true", help="re-fetch even when a result file exists")
    args = parser.parse_args()

    plan = _load(args.plan)["targets"]
    args.out_dir.mkdir(parents=True, exist_ok=True)

    results = []
    for index, (candidate_id, target) in enumerate(sorted(plan.items()), 1):
        # 분리 실행이 중간에 끊겨도 이어서 끝낼 수 있게 이미 받은 파일은 재사용한다.
        existing = args.out_dir / f"{candidate_id}.json"
        if existing.is_file() and not args.force:
            row = _load(existing)
            results.append(row)
            print(f"[{index}/{len(plan)}] {candidate_id}: reused ({row['collection_status']})", flush=True)
            continue
        row = collect_one(candidate_id, target)
        results.append(row)
        print(
            f"[{index}/{len(plan)}] {candidate_id}: {row['collection_status']} "
            f"({row.get('content_length', 0)} chars, {len(row.get('candidate_value_lines', []))} value lines)",
            flush=True,
        )
        _write(args.out_dir / f"{candidate_id}.json", row)
        if index < len(plan):
            time.sleep(args.pace_seconds)

    _write(
        args.out_dir / "collection-summary.json",
        {
            "schema": "palgam_ai.legacy_market_recollect.v1",
            "plan": str(args.plan),
            "generated_at": datetime.now(UTC).isoformat(),
            "total": len(results),
            "collected": sum(row["collection_status"] == "collected" for row in results),
            "rows": [{k: v for k, v in row.items() if k != "content"} for row in results],
        },
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

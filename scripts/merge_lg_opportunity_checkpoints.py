"""Merge append-only LG opportunity checkpoints for a later review pass."""

from __future__ import annotations

import argparse
import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any


def merge_checkpoints(checkpoints: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Prefer the newest collected page for each candidate/company pair."""

    selected: dict[tuple[str, str], dict[str, Any]] = {}
    for checkpoint in checkpoints:
        for page in checkpoint.get("pages", []):
            key = (str(page["candidate_id"]), str(page["company_key"]))
            current = selected.get(key)
            if current is None or _rank(page) > _rank(current):
                selected[key] = page
    return {
        "schema": "palgam_ai.lg_opportunity_collection_checkpoint_merged.v1",
        "pages": sorted(selected.values(), key=lambda page: (page["candidate_id"], page["company_key"])),
    }


def _rank(page: dict[str, Any]) -> tuple[int, str]:
    return (int(page.get("collection_status") == "collected"), str(page.get("retrieved_at", "")))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("checkpoints", nargs="+", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite merged checkpoint: {args.output}")
    merged = merge_checkpoints(json.loads(path.read_text(encoding="utf-8")) for path in args.checkpoints)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(merged, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"pages": len(merged["pages"]), "output": str(args.output)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

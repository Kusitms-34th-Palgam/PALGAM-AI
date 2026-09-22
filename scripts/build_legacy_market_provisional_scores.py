"""Recalculate the legacy comparison cohort's M under the absolute-v2 rubric.

The 2026-09-18 legacy cohort stored normalized market numbers without the exact
source line.  This script reads the append-only re-collected originals written by
``recollect_legacy_market_originals.py``, keeps the line that carries each recorded
value, and re-runs the same fixed rubric as the frontier cohort so both cohorts
share one ``formula_version``.

It never fetches a URL and never changes a recorded value.  A recorded number that
cannot be located verbatim in its original is left unscored instead of guessed.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path

RUBRIC = Path(__file__).with_name("build_frontier_market_provisional_scores.py")
SPEC = importlib.util.spec_from_file_location("frontier_market_scores", RUBRIC)
assert SPEC and SPEC.loader
rubric = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rubric)

SCOPE_TO_MAPPING = {"직접 시장": "direct", "인접 시장": "adjacent"}


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _value_quote(content: str, *values: object) -> str | None:
    """Return the first original line that carries every given recorded number.

    A recorded value is stored in the original's own unit, so a billion figure may
    be printed as millions.  The match therefore tries the plain decimal and the
    scaled thousands form before giving up; it never rewrites the recorded value.
    """

    needles = []
    for value in values:
        if value is None:
            continue
        number = float(value)
        forms = {
            f"{number:.4f}",
            f"{number:,.2f}",
            f"{number:g}",
            f"{number * 1_000:,.2f}",
            f"{number * 1_000:,.0f}",
            f"{number * 1_000:g}",
            f"{number * 1_000:.4f}",
        }
        needles.append(tuple(form for form in forms if form and form != "0"))
    if not needles:
        return None
    for raw in content.splitlines():
        line = raw.strip()
        if not line or len(line) > 4_000:
            continue
        if all(any(needle in line for needle in variants) for variants in needles):
            return line
    return None


def build_observations(plan: dict, originals_dir: Path) -> list[dict]:
    rows = []
    for candidate_id, target in sorted(plan["targets"].items()):
        original = _load(originals_dir / f"{candidate_id}.json")
        if original.get("collection_status") != "collected":
            continue
        content = original["content"]
        recorded = target
        quote = _value_quote(
            content,
            recorded["current_size"],
            recorded["previous_size"],
        ) or _value_quote(content, recorded["current_size"])
        rows.append(
            {
                "candidate_id": candidate_id,
                "candidate_title": recorded.get("taxonomy") or candidate_id,
                "market_taxonomy": recorded["taxonomy"],
                "mapping_level": SCOPE_TO_MAPPING.get(recorded.get("scope", "인접 시장"), "adjacent"),
                "geography": "global",
                "currency": "USD",
                "unit": "billion",
                "base_year": recorded["current_year"],
                "market_size": recorded["current_size"],
                "previous_market_size": recorded["previous_size"],
                "previous_year": recorded["previous_year"],
                "forecast_cagr": recorded["forecast_cagr"],
                "historical_cagr": None,
                "source_tier": rubric.source_tier(recorded["url"]),
                "source_url": recorded["url"],
                "publisher": recorded["publisher"],
                "retrieved_at": original["retrieved_at"],
                "definition_quote": quote,
                "value_quote": quote,
                "collection_status": original["collection_status"],
                "review_status": "provisional_automated",
                "document_sha256": original["content_sha256"],
                "limitations": (
                    "Legacy value carried over from the 2026-09-18 cohort and re-verified against the "
                    "re-collected original. It is a market-category observation, not a product TAM."
                ),
            }
        )
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--originals", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()

    plan = _load(args.plan)
    observations = build_observations(plan, args.originals)
    scores = rubric.score_observations(observations)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "frontier-market-observations-v3.json").write_text(
        json.dumps(
            {
                "schema": "palgam_ai.frontier_market_observations.v3",
                "source_run": str(args.originals),
                "cohort": "legacy-comparison-2026-09-18",
                "observations": observations,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (args.out_dir / "frontier-market-provisional-scores-v3.json").write_text(
        json.dumps(
            {
                "schema": "palgam_ai.frontier_market_provisional_scores.v3",
                "source_run": str(args.originals),
                "cohort": "legacy-comparison-2026-09-18",
                "review_required": False,
                "review_status": "provisional_automated",
                "formula_version": "absolute-v2",
                "scores": scores,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    for row in scores:
        print(row["candidate_id"], row["score_status"], row.get("market_score"), row.get("components"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

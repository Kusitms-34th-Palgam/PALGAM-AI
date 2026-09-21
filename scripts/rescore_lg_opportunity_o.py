"""Re-score saved LG opportunity reviews with the current public-O formula.

Collection checkpoints and review verdicts stay immutable.  This script writes
only a new derived result, so an O-formula change never overwrites provenance.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

from palgam_ai.application.analysis.build_lg_opportunity_evidence import build_lg_opportunity_evidence


def rescore_review(review: dict[str, Any]) -> dict[str, Any]:
    """Rebuild one opportunity result from its frozen reviewed observations."""

    opportunity = build_lg_opportunity_evidence(
        str(review["candidate_id"]),
        review.get("observations", []),
        expected_competitor_keys=review.get("expected_competitor_keys", []),
        scope_status=str(review.get("scopeStatus", "IN_SCOPE")),
    )
    return {
        "candidate_id": opportunity["candidate_id"],
        "scopeStatus": opportunity["scopeStatus"],
        "publicOpportunityScore": opportunity["publicOpportunityScore"],
        "publicOpportunityFormulaVersion": opportunity["publicOpportunityFormulaVersion"],
        "competitorGap": opportunity["competitorGap"],
        "competitorCapabilityCoverage": opportunity["competitorCapabilityCoverage"],
        "lgAdjacency": opportunity["lgAdjacency"],
        "scoreStatus": opportunity["scoreStatus"],
        "evidenceCoverage": opportunity["evidenceCoverage"],
    }


def build_report(reviews: list[dict[str, Any]]) -> dict[str, Any]:
    rows = sorted((rescore_review(review) for review in reviews), key=lambda row: row["candidate_id"])
    return {
        "schema": "palgam_ai.lg_opportunity_public_o_rescore.v2",
        "formula_version": "competitor-capability-coverage-v2",
        "review_count": len(rows),
        "summary": {
            "score_status": dict(sorted(Counter(row["scoreStatus"] for row in rows).items())),
            "scored": sum(row["publicOpportunityScore"] is not None for row in rows),
            "unscored": sum(row["publicOpportunityScore"] is None for row in rows),
        },
        "reviews": rows,
    }


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("docs/research/lg-opportunity-o-v2-2026-09-21/results.json"),
    )
    args = parser.parse_args()
    legacy_reviews = [
        _load(path)
        for path in sorted(Path("data/2026-09-21").glob("lg-opportunity-evidence-*/*-public-opportunity.json"))
    ]
    frontier_batch = _load(
        Path("data/2026-09-21/lg-opportunity-frontier-evidence-20260921-01/reviewed-01.json")
    )
    report = build_report([*legacy_reviews, *frontier_batch["reviews"]])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

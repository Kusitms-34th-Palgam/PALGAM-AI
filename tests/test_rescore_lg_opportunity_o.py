from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from rescore_lg_opportunity_o import build_report


def _observation(company_key: str, capability_match: bool) -> dict[str, object]:
    return {
        "candidate_id": "candidate",
        "capability_taxonomy": "cleaning/example",
        "company_key": company_key,
        "kind": "product",
        "name": company_key,
        "status": "CONFIRMED",
        "capability_match": capability_match,
        "url": f"https://example.test/{company_key}",
        "retrieved_at": "2026-09-21T00:00:00+00:00",
        "document_sha256": "a" * 64,
        "review_version": "review-v1",
    }


def test_rescore_uses_competitor_capability_coverage_not_the_retired_70_30_mix() -> None:
    report = build_report(
        [
            {
                "candidate_id": "candidate",
                "expected_competitor_keys": ["a", "b", "c", "d"],
                "observations": [
                    _observation("lg", False),
                    _observation("a", True),
                    _observation("b", True),
                    _observation("c", False),
                    _observation("d", False),
                ],
            }
        ]
    )

    row = report["reviews"][0]
    assert row["competitorCapabilityCoverage"] == 50.0
    assert row["publicOpportunityScore"] == 50.0
    assert row["publicOpportunityFormulaVersion"] == "competitor-capability-coverage-v2"

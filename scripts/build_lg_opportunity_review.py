"""Turn a saved LG/competitor checkpoint into a reviewed, scored-safe record."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from palgam_ai.application.analysis.build_lg_opportunity_evidence import build_lg_opportunity_evidence


def build_review(checkpoint: dict[str, Any], review: dict[str, Any]) -> dict[str, Any]:
    """Attach explicit review verdicts without replacing collection provenance."""

    candidate_id = review.get("candidate_id")
    competitors = tuple(review.get("expected_competitor_keys", ()))
    verdicts = review.get("verdicts")
    scope_status = review.get("scope_status", "IN_SCOPE")
    if not isinstance(candidate_id, str) or not candidate_id:
        raise ValueError("review requires candidate_id")
    if not isinstance(verdicts, list):
        raise ValueError("review requires verdicts")
    pages = {
        page["company_key"]: page
        for page in checkpoint.get("pages", [])
        if page.get("candidate_id") == candidate_id
    }
    observations = []
    for verdict in verdicts:
        company_key = verdict.get("company_key")
        page = pages.get(company_key)
        if page is None:
            raise ValueError(f"reviewed company has no checkpoint page: {company_key}")
        status = verdict.get("status")
        capability_match = verdict.get("capability_match")
        if status not in {"CONFIRMED", "UNKNOWN"}:
            raise ValueError("review status must be CONFIRMED or UNKNOWN")
        if status == "CONFIRMED" and page["collection_status"] != "collected":
            raise ValueError("a failed checkpoint cannot be confirmed")
        if status == "CONFIRMED" and not isinstance(capability_match, bool):
            raise ValueError("confirmed review requires a boolean capability_match")
        if status == "UNKNOWN" and capability_match is not None:
            raise ValueError("unknown review must not claim a capability match")
        observations.append(
            {
                "candidate_id": candidate_id,
                "capability_taxonomy": page["capability_taxonomy"],
                "company_key": company_key,
                "kind": page["kind"],
                "name": page["name"],
                "status": status,
                "capability_match": capability_match,
                "url": page["url"],
                "retrieved_at": page["retrieved_at"],
                "document_sha256": page["document_sha256"],
                "review_version": page["review_version"],
                "quote": verdict.get("quote"),
                "source_role": page["source_role"],
            }
        )
    opportunity = build_lg_opportunity_evidence(
        candidate_id,
        observations,
        expected_competitor_keys=competitors,
        scope_status=str(scope_status),
    )
    return {
        "schema": "palgam_ai.lg_opportunity_review.v1",
        "candidate_id": candidate_id,
        "scopeStatus": scope_status,
        "expected_competitor_keys": list(competitors),
        "observations": observations,
        "opportunity": opportunity,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("review", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite existing review: {args.output}")
    checkpoint = json.loads(args.checkpoint.read_text(encoding="utf-8"))
    review = json.loads(args.review.read_text(encoding="utf-8"))
    output = build_review(checkpoint, review)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"candidate_id": output["candidate_id"], "gapStatus": output["opportunity"]["gapStatus"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

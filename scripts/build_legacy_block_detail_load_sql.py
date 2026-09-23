"""Assemble the legacy comparison cohort into a V10+V11 block-detail load.

The 14 legacy seeds already own operating Blocks, so this reuses the mature
``assemble_bundle`` boundary instead of creating Blocks.  It replaces only the
market and opportunity scores with the ``absolute-v2`` /
``competitor-capability-coverage-v2`` results and keeps every other reviewed
field from the frozen 2026-09-18 input bundle.

It never fetches a URL, never re-scores E5, and never invents a missing value.
"""

from __future__ import annotations

import argparse
import json
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from palgam_ai.application.analysis.build_block_detail_v11_load_sql import (
    assemble_bundle,
    combine_lg_reviews,
    render_sql,
)
from palgam_ai.application.analysis.build_block_market_v10_load import build_load_input
from palgam_ai.application.analysis.build_lg_opportunity_evidence import build_lg_opportunity_evidence
from palgam_ai.application.analysis.load_enrichment import TEXT_FIELDS, digest, read_enrichment, validate_enrichment

DATASET_VERSION = "legacy-2026-09-22-absolute-v2"
ANALYZED_AT = "2026-09-22T00:00:00+00:00"

# 관측 kind는 제품·기술 둘 중 하나로만 저장한다. 레거시 수집기는 공식 카탈로그를
# 'catalogue'로 표시했으므로 제품 근거로 보존한다.
KIND_TO_SUBJECT = {"product": "PRODUCT", "catalogue": "PRODUCT", "technology": "TECHNOLOGY"}

COMPANY_NAMES = {
    "lg": "LG",
    "samsung-electronics": "Samsung Electronics",
    "roborock": "Roborock",
    "dreame": "Dreame",
    "ecovacs": "ECOVACS",
    "haier": "Haier",
    "midea": "Midea",
    "electrolux": "Electrolux",
    "ge-appliances": "GE Appliances",
    "bosch": "Bosch",
    "ome-kitchen": "Ome Kitchen",
    "coway": "Coway",
    "winix": "Winix",
    "xiaomi": "Xiaomi",
    "switchbot": "SwitchBot",
    "aqara": "Aqara",
    "apple": "Apple",
    "garmin": "Garmin",
    "oura": "Oura",
    "ikea": "IKEA",
    "philips": "Philips",
    "bambu-lab": "Bambu Lab",
    "creality": "Creality",
    "prusa": "Prusa",
    "shinil-electronics": "Shinil Electronics",
    "epson": "Epson",
    "anker": "Anker",
    "dyson": "Dyson",
    "neakasa": "Neakasa",
    "tineco": "Tineco",
    "ninja": "Ninja",
    "cuckoo": "CUCKOO",
    "breville": "Breville",
    "delonghi": "De'Longhi",
}


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _excerpt(content: str | None, limit: int = 900) -> str | None:
    if not content:
        return None
    marker = "[BEGIN UNTRUSTED WEB CONTENT]"
    body = content.split(marker, 1)[1] if marker in content else content
    flat = " ".join(line.strip() for line in body.splitlines() if line.strip())
    return flat[:limit].strip() or None


def _review_artifacts(root: Path) -> dict[str, tuple[Path, dict]]:
    """Return the first reviewed artifact per candidate in stable path order."""

    found: dict[str, tuple[Path, dict]] = {}
    for path in sorted((root / "data/2026-09-21").glob("lg-opportunity-evidence-20260921-*/*-reviewed.json")):
        payload = _load(path)
        candidate_id = payload.get("candidate_id")
        if isinstance(candidate_id, str) and candidate_id not in found:
            found[candidate_id] = (path, payload)
    return found


def _checkpoint_pages(root: Path, source_run: str, candidate_id: str) -> dict[str, dict]:
    """Return the stored original per company from one collection checkpoint.

    The re-judge record names the checkpoint file itself, not always its directory.
    """

    checkpoint = root / source_run
    if checkpoint.is_dir():
        checkpoint = checkpoint / "collection-checkpoint.json"
    if not checkpoint.is_file():
        return {}
    pages = [page for page in _load(checkpoint).get("pages", []) if page.get("candidate_id") == candidate_id]
    by_company: dict[str, dict] = {}
    for page in pages:
        by_company.setdefault(page["company_key"], page)
    return by_company


def _rejudged_review(case: dict, root: Path) -> dict:
    """Rebuild observations from a stored checkpoint and the re-judged verdicts.

    The original reviewed artifact recorded ``UNKNOWN`` for every company when the
    collection was blocked.  The re-judge pass re-reads only those stored originals
    whose document hash is preserved, so no observation is recollected here.
    """

    candidate_id = case["candidate_id"]
    pages = _checkpoint_pages(root, case["source_run"], candidate_id)
    verdicts = {row["company_key"]: row for row in case["verdicts"]}
    absent = sorted(set(verdicts) - set(pages))
    if absent:
        raise ValueError(f"{candidate_id}: re-judged companies lack a stored original: {absent}")
    observations = []
    for company_key, verdict in verdicts.items():
        page = pages[company_key]
        status = verdict["observation_status"]
        observations.append(
            {
                "candidate_id": candidate_id,
                "capability_taxonomy": page["capability_taxonomy"],
                "company_key": company_key,
                "kind": page["kind"],
                "name": page["name"],
                "status": status,
                "capability_match": verdict["capability_match"] if status == "CONFIRMED" else None,
                "url": page["url"],
                "retrieved_at": page["retrieved_at"],
                "document_sha256": page.get("document_sha256"),
                "review_version": page.get("review_version") or "lg-opportunity-v1",
                "quote": verdict.get("quote") or _excerpt(page.get("content")),
                "source_role": page.get("source_role"),
            }
        )
    opportunity = build_lg_opportunity_evidence(
        candidate_id,
        observations,
        expected_competitor_keys=case["expected_competitor_keys"],
        scope_status="IN_SCOPE",
    )
    return {
        "schema": "palgam_ai.lg_opportunity_review.v1",
        "candidate_id": candidate_id,
        "expected_competitor_keys": case["expected_competitor_keys"],
        "observations": observations,
        "opportunity": opportunity,
        "internal_checks": [],
    }


def _review_row(review: dict, pages: dict[tuple[str, str], dict]) -> dict:
    """Return a canonical review row with observation quotes resolved.

    The frozen reviewed artifact predates O v2, so the public opportunity score is
    recomputed from the reviewed observations instead of copied from that file.
    """

    observations = []
    for item in review["observations"]:
        subject_kind = KIND_TO_SUBJECT.get(str(item.get("kind", "")).casefold())
        if subject_kind is None:
            raise ValueError(f"{review['candidate_id']}: unsupported observation kind {item.get('kind')!r}")
        page = pages.get((review["candidate_id"], item["url"])) or {}
        observations.append({**item, "kind": subject_kind, "quote": item.get("quote") or _excerpt(page.get("content"))})
    opportunity = build_lg_opportunity_evidence(
        review["candidate_id"],
        observations,
        expected_competitor_keys=review["expected_competitor_keys"],
        scope_status=review.get("scopeStatus") or "IN_SCOPE",
    )
    checks = review.get("internal_checks") or review["opportunity"].get("internalChecks") or []
    return {
        "schema": "palgam_ai.lg_opportunity_review.v1",
        "candidate_id": review["candidate_id"],
        "observations": observations,
        "opportunity": opportunity,
        "internal_checks": checks,
    }


def _mapping(review: dict, block_id: str) -> dict:
    companies: dict[str, dict] = {}
    slot = 0
    for item in review["observations"]:
        key = item["company_key"]
        if key in companies:
            continue
        if key == "lg":
            companies[key] = {"role": "LG", "display_name": COMPANY_NAMES.get(key, key)}
            continue
        slot += 1
        companies[key] = {"role": "COMPETITOR", "slot": slot, "display_name": COMPANY_NAMES.get(key, key)}
    return {"block_id": block_id, "companies": companies}


def _market_series(load_row: dict) -> list[dict]:
    """Return the stored two-point series in chronological order."""

    values = load_row["values"]
    unit = load_row["unit"]
    series = []
    if values["previous_size"] is not None:
        series.append({"year": values["previous_year"], "value": values["previous_size"], "unit": unit})
    if values["current_size"] is not None:
        series.append({"year": values["current_year"], "value": values["current_size"], "unit": unit})
    return sorted(series, key=lambda item: item["year"])


def _evidence_date(value: object) -> str | None:
    """Return a PostgreSQL date literal, or None when only a year is known.

    The frozen legacy bundle records some dates as a bare year.  A year is not a
    date, so it is dropped rather than expanded to a fabricated day.
    """

    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if len(text) == 10 and text[4] == "-" and text[7] == "-":
        return text
    return None


def _rounded_mean(*values: float) -> float:
    """Match the bundle validator's banker-free half-up mean."""

    total = sum(Decimal(str(value)) for value in values)
    return float((total / Decimal(len(values))).quantize(Decimal("0.01"), ROUND_HALF_UP))


def _parent(
    base: dict,
    *,
    load_row: dict,
    score_row: dict,
    opportunity: dict,
    e5: float,
) -> dict:
    market_score = score_row.get("market_score")
    opportunity_score = opportunity.get("publicOpportunityScore")
    gap_status = opportunity.get("gapStatus")
    ready = market_score is not None and opportunity_score is not None and gap_status is not None
    components = score_row.get("components") or {}
    values = load_row["values"]
    citation = (load_row.get("citations") or [{}])[0]
    overall = None if not ready else _rounded_mean(e5, market_score, opportunity_score)
    return {
        "formula_version": "v11",
        "dataset_version": DATASET_VERSION,
        "status": "READY" if ready else "PARTIAL",
        "status_reason": None if ready else "시장 관측이 B 등급이 아니어서 절대 M을 확정하지 못했다.",
        "overall_score": overall,
        "overall_summary": base["summary"],
        "customer_evidence_score": e5,
        "market_score": market_score,
        "market_size_relative_score": components.get("market_size_score"),
        "recent_growth_relative_score": components.get("recent_growth_score"),
        "forecast_growth_relative_score": components.get("forecast_growth_score"),
        "fit_score": None,
        "competition_gap_score": opportunity.get("competitorGap"),
        "lg_opportunity_score": opportunity_score,
        "technology_fit_score": opportunity.get("technologyFit"),
        "customer_channel_fit_score": opportunity.get("customerChannelFit"),
        "portfolio_fit_score": opportunity.get("portfolioFit"),
        "market_name": load_row.get("market_taxonomy"),
        "market_scope": base["market"].get("scope"),
        "current_size_year": values["current_year"],
        "current_size_value": values["current_size"],
        "current_size_unit": load_row.get("unit"),
        "historical_cagr": values["historical_cagr"],
        "historical_cagr_note": values["missing_reasons"].get("HISTORICAL_CAGR")
        or base["market"].get("historicalCagrNote"),
        "recent_growth": values["recent_growth"],
        "recent_growth_period": (
            f"{values['previous_year']}-{values['current_year']}"
            if values["previous_year"] is not None and values["current_year"] is not None
            else None
        ),
        "forecast_cagr": values["forecast_cagr"],
        "market_source_name": citation.get("publisher"),
        "market_source_url": citation.get("source_url"),
        "judgment": opportunity.get("judgment"),
        "business": base["lgOpportunity"].get("business"),
        "customer_task": base["lgOpportunity"].get("customerTask"),
        "product_gap": base["lgOpportunity"].get("productGap"),
        "competitor_activity": base["lgOpportunity"].get("competitorActivity"),
        "channels": base["customerEvidence"]["channels"],
        "related_products": base["lgOpportunity"].get("relatedProducts") or [],
        "related_technologies": base["lgOpportunity"].get("relatedTechnologies") or [],
        "internal_checks": {},
        "analyzed_at": ANALYZED_AT,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worktree", type=Path, default=Path("."))
    parser.add_argument("--block-map", type=Path, required=True)
    parser.add_argument("--rejudge", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--rollback", action="store_true")
    parser.add_argument("--enrichment", type=Path, required=True)
    args = parser.parse_args()
    root = args.worktree.resolve()

    block_map = {str(key): str(value) for key, value in _load(args.block_map).items()}
    artifacts = _review_artifacts(root)
    reviews = {candidate_id: payload for candidate_id, (_, payload) in artifacts.items()}
    for case in _load(args.rejudge)["cases"]:
        reviews[case["candidate_id"]] = _rejudged_review(case, root)
    candidate_ids = set(block_map)
    enrichment = read_enrichment(args.enrichment)
    if set(enrichment.get("rows", {})) != candidate_ids:
        raise ValueError("enrichment must cover exactly the mapped candidates")
    if set(reviews) != candidate_ids:
        raise ValueError("reviewed artifacts and the block map must cover the same candidates")
    pages = {
        (candidate_id, page["url"]): page
        for candidate_id, (path, _) in artifacts.items()
        for page in _load(path.parent / "collection-checkpoint.json").get("pages", [])
    }

    legacy_root = root / "data/2026-09-22/legacy-market-provisional-scores-20260922-01"
    observations = _load(legacy_root / "frontier-market-observations-v3.json")["observations"]
    scores = _load(legacy_root / "frontier-market-provisional-scores-v3.json")["scores"]
    v10 = build_load_input(observations, scores, block_map)
    load_by_candidate = {row["candidate_id"]: row for row in v10["rows"]}
    score_by_candidate = {row["candidate_id"]: row for row in scores}

    complete = {
        _load(path)["id"]: _load(path)
        for path in sorted((root / "docs/research/all-block-details-2026-09-18/complete-inputs").glob("*.json"))
    }
    results = {
        row["id"]: row for row in _load(root / "docs/research/all-block-details-2026-09-18/results.json")["responses"]
    }

    detail_rows = []
    lg_rows = []
    mapping = {}
    for candidate_id in sorted(candidate_ids):
        base = complete[candidate_id]
        enriched = validate_enrichment(enrichment, candidate_id)
        review = reviews[candidate_id]
        row = _review_row(review, pages)
        detail_rows.append(
            {
                "candidate_id": candidate_id,
                "parent": _parent(
                    base,
                    load_row=load_by_candidate[candidate_id],
                    score_row=score_by_candidate[candidate_id],
                    opportunity=row["opportunity"],
                    e5=float(results[candidate_id]["customerEvidence"]["score"]),
                ),
                "customer_axes": [
                    {
                        "name": axis["name"],
                        "score": axis["score"],
                        "reason": axis["reason"],
                        "tone": str(axis["tone"]).upper(),
                    }
                    for axis in base["customerEvidence"]["axes"]
                ],
                "customer_evidence": [
                    {
                        "title": item["title"],
                        "date": _evidence_date(item.get("date")),
                        "summary": item["summary"],
                        "url": item["url"],
                    }
                    for item in base["customerEvidence"]["evidence"]
                ],
                "market_series": _market_series(load_by_candidate[candidate_id]),
            }
        )
        for field in TEXT_FIELDS:
            detail_rows[-1]["parent"][field] = enriched[field]["text"]
        lg_rows.append(row)
        mapping[candidate_id] = _mapping(review, block_map[candidate_id])

    detail = {"schema": "palgam_ai.block_detail_load_bundle.v1", "rows": detail_rows}
    lg = combine_lg_reviews(lg_rows)
    rows = assemble_bundle(detail, v10, lg, mapping)
    for row in rows:
        row["enrichment_sha256"] = digest(enrichment["rows"][row["candidate_id"]])
    sql = render_sql(rows, args.rollback)
    block_links = []
    for row in rows:
        item = enrichment["rows"][row["candidate_id"]]
        block_links.append(
            "UPDATE block SET keywords = '"
            + json.dumps(item["keywords"], ensure_ascii=False).replace("'", "''")
            + "'::jsonb, updated_at = now() WHERE id = "
            + row["block_id"]
            + " AND keywords = '[]'::jsonb;"
        )
        for trend in item["trends"]:
            block_links.append(
                "INSERT INTO block_mega_trend (block_id, mega_trend_id, display_order) "
                "SELECT "
                + row["block_id"]
                + ", id, "
                + str(trend["display_order"])
                + " FROM mega_trend WHERE code = '"
                + trend["code"]
                + "' ON CONFLICT (block_id, mega_trend_id) DO NOTHING;"
            )
    sql = sql.replace("BEGIN;\n", "BEGIN;\n" + "\n".join(block_links) + "\n", 1)
    args.output.write_text(sql, encoding="utf-8")
    print(f"wrote {args.output} ({len(rows)} rows)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

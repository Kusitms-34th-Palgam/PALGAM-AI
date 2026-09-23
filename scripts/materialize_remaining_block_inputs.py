"""Materialize reviewed remaining-seed inputs and score one shared market cohort."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

AXIS_LABELS = {
    "Pain": "문제 경험",
    "Attention": "관심 신호",
    "Product": "제품 등장",
    "Technology": "해결 가능성",
    "Commitment": "구매·사용 행동",
}


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _percentile_scores(values: dict[str, float]) -> dict[str, float]:
    """Return midpoint empirical percentiles; equal values share the mean rank."""

    ordered = sorted(values.items(), key=lambda item: item[1])
    result: dict[str, float] = {}
    index = 0
    total = len(ordered)
    while index < total:
        end = index + 1
        while end < total and ordered[end][1] == ordered[index][1]:
            end += 1
        average_rank = ((index + 1) + end) / 2
        score = round((average_rank - 0.5) / total * 100, 3)
        for seed_id, _ in ordered[index:end]:
            result[seed_id] = score
        index = end
    return result


def _axis_rows(assessment: dict[str, Any], overrides: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for axis, label in AXIS_LABELS.items():
        source = assessment["axes"][axis]
        override = overrides.get(label)
        if override:
            rows.append({"name": label, **override})
            continue
        score = source["score_value"]
        if score is None:
            raise ValueError(f"{assessment['id']} still has an unreviewed axis: {label}")
        rows.append(
            {
                "name": label,
                "score": score,
                "reason": source["rationale"],
                "tone": "caution" if source["status"] == "MIXED" else "positive",
            }
        )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", type=Path, default=Path("config/competitive-sets-v1.json"))
    parser.add_argument(
        "--assessment", type=Path, default=Path("data/research/seed-scoring/20260917/assessment.json")
    )
    parser.add_argument(
        "--enrichment",
        type=Path,
        default=Path("docs/research/all-block-details-2026-09-18/remaining-enrichment.json"),
    )
    parser.add_argument(
        "--complete-dir",
        type=Path,
        default=Path("docs/research/all-block-details-2026-09-18/complete-inputs"),
    )
    parser.add_argument(
        "--source-manifest",
        type=Path,
        default=Path("docs/research/all-block-details-2026-09-18/all-source-manifest.json"),
    )
    args = parser.parse_args()

    seeds = {row["id"]: row for row in _load(args.seeds)["seeds"]}
    assessments = {row["id"]: row for row in _load(args.assessment)["results"]}
    enrichment = _load(args.enrichment)["seeds"]
    args.complete_dir.mkdir(parents=True, exist_ok=True)

    for seed_id, reviewed in enrichment.items():
        seed = seeds[seed_id]
        assessment = assessments[seed_id]
        payload = {
            "id": seed_id,
            "name": seed["title"],
            "businessType": "제품·기능" if assessment["identity_level"] == "product" else "카테고리 기회",
            "keywords": [value for value in (seed.get("keyword"), seed.get("category")) if value],
            "summary": reviewed["summary"],
            "customerEvidence": {
                "axes": _axis_rows(assessment, reviewed.get("axisOverrides", {})),
                "channels": reviewed["channels"],
                "evidence": reviewed["evidence"],
            },
            "market": reviewed["market"],
            "lgOpportunity": reviewed["lgOpportunity"],
        }
        (args.complete_dir / f"{seed_id}.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    inputs = {path.stem: _load(path) for path in args.complete_dir.glob("*.json")}
    expected = {seed_id for seed_id, row in assessments.items() if row["scoring_eligible"]}
    if set(inputs) != expected:
        raise ValueError(f"complete input mismatch: missing={sorted(expected - set(inputs))}")

    size_values: dict[str, float] = {}
    recent_values: dict[str, float] = {}
    forecast_values: dict[str, float] = {}
    for seed_id, payload in inputs.items():
        market = payload["market"]
        size_values[seed_id] = float(market["currentSizeUsdBillion"])
        recent_values[seed_id] = (
            float(market["currentSizeUsdBillion"]) / float(market["previousSizeUsdBillion"]) - 1
        ) * 100
        forecast_values[seed_id] = float(market["forecastCagr"])

    scores = {
        "sizeScore": _percentile_scores(size_values),
        "recentGrowthScore": _percentile_scores(recent_values),
        "forecastGrowthScore": _percentile_scores(forecast_values),
    }
    for seed_id, payload in inputs.items():
        for field, by_seed in scores.items():
            payload["market"][field] = by_seed[seed_id]
        (args.complete_dir / f"{seed_id}.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    sources: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for seed_id, payload in sorted(inputs.items()):
        candidates = [
            *(
                {"field": "customerEvidence", "url": item["url"]}
                for item in payload["customerEvidence"]["evidence"]
            ),
            {"field": "market", "url": payload["market"]["source"]["url"]},
            *(
                {"field": "lgOpportunity.relatedProducts", "url": item["url"]}
                for item in payload["lgOpportunity"]["relatedProducts"]
                if item.get("url")
            ),
            *(
                {"field": "lgOpportunity.relatedTechnologies", "url": item["url"]}
                for item in payload["lgOpportunity"]["relatedTechnologies"]
                if item.get("url")
            ),
        ]
        for candidate in candidates:
            key = (seed_id, candidate["url"])
            if key in seen:
                continue
            seen.add(key)
            sources.append({"id": seed_id, **candidate, "expectedTokens": []})
    args.source_manifest.write_text(
        json.dumps({"version": "all-block-detail-source-manifest-v1", "sources": sources}, ensure_ascii=False, indent=2)
        + "\n",
        encoding="utf-8",
    )

    print(
        json.dumps(
            {
                "materialized": len(enrichment),
                "completeCohort": len(inputs),
                "marketCohort": len(scores["sizeScore"]),
                "sourceUrls": len(sources),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()

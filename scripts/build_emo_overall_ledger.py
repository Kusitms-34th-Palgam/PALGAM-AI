"""Build one reproducible E/M/O ledger for every stored product seed.

The ledger deliberately does not turn a missing component into zero.  It also
keeps the pre-absolute-M comparison output visible as a bridge calculation,
but reserves ``current_overall`` for rows whose M uses ``absolute-v2``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

from palgam_ai.application.analysis.build_lg_opportunity_evidence import build_lg_opportunity_evidence

FRONTIER_ALIASES = {
    "roborock saros z70": "roborock-saros-z70",
    "switchbot curtain 3": "switchbot-curtain",
}
INVALID_FRONTIER_IDENTITIES = frozenset({"apple vision air"})


def canonical_id(candidate_id: str) -> str:
    """Return the one ID used when #31/#32 and comparison records overlap."""

    return FRONTIER_ALIASES.get(candidate_id, candidate_id)


def mean_emo(e5: float | None, market: float | None, opportunity: float | None) -> float | None:
    if any(value is None for value in (e5, market, opportunity)):
        return None
    return round((float(e5) + float(market) + float(opportunity)) / 3, 2)


def _score(value: Any) -> float | None:
    return float(value) if isinstance(value, int | float) else None


def _new_row(candidate_id: str, title: str, scope_status: str, origin: str) -> dict[str, Any]:
    return {
        "candidate_id": candidate_id,
        "title": title,
        "scope_status": scope_status,
        "origins": [origin],
        "source_candidate_ids": [candidate_id],
        "e5": None,
        "e5_status": "MISSING",
        "e5_version": None,
        "observed_e5": None,
        "market": None,
        "market_status": "MISSING",
        "market_version": None,
        "public_opportunity": None,
        "opportunity_status": "MISSING",
        "opportunity_version": None,
    }


def _merge_origin(row: dict[str, Any], origin: str, source_candidate_id: str) -> None:
    if origin not in row["origins"]:
        row["origins"].append(origin)
    if source_candidate_id not in row["source_candidate_ids"]:
        row["source_candidate_ids"].append(source_candidate_id)


def _apply_component(
    row: dict[str, Any],
    *,
    value_key: str,
    status_key: str,
    version_key: str,
    value: float | None,
    status: str,
    version: str | None,
    prefer: bool = False,
) -> None:
    """Keep known values and allow absolute-M to supersede legacy M only."""

    current = row[value_key]
    if current is None or (prefer and value is not None):
        row[value_key] = value
        row[status_key] = status
        row[version_key] = version


def _current_opportunity(review: dict[str, Any]) -> dict[str, Any]:
    """Prefer a v2 re-score when the frozen review observations are present."""

    if "observations" not in review:
        return dict(review.get("opportunity", {}))
    return build_lg_opportunity_evidence(
        str(review["candidate_id"]),
        review["observations"],
        expected_competitor_keys=review.get("expected_competitor_keys", []),
        scope_status=str(review.get("scopeStatus") or "IN_SCOPE"),
    )


def build_rows(
    *,
    comparison_set: dict[str, Any],
    comparison_details: dict[str, Any],
    frontier_entities: dict[str, Any],
    frontier_market: dict[str, Any],
    frontier_customer: dict[str, Any],
    frontier_source_plan: dict[str, Any],
    legacy_opportunity_reviews: list[dict[str, Any]],
    frontier_opportunity_reviews: dict[str, Any],
    market_overrides: dict[str, Any] | None = None,
    opportunity_overrides: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Join append-only evidence artifacts without inventing a missing score."""

    rows: dict[str, dict[str, Any]] = {}
    excluded = {
        item["id"]: item["status"]
        for item in comparison_details.get("excluded", [])
        if isinstance(item, dict) and isinstance(item.get("id"), str)
    }
    for seed in comparison_set["seeds"]:
        candidate_id = seed["id"]
        rows[candidate_id] = _new_row(
            candidate_id,
            str(seed.get("title") or candidate_id),
            excluded.get(candidate_id, "IN_SCOPE"),
            "comparison_set",
        )

    in_scope_frontier = {
        candidate["candidate_id"]
        for candidate in frontier_source_plan.get("candidates", [])
        if isinstance(candidate, dict) and isinstance(candidate.get("candidate_id"), str)
    }
    for entity in frontier_entities["entities"]:
        source_id = entity["id"]
        candidate_id = canonical_id(source_id)
        scope_status = (
            "IN_SCOPE"
            if source_id in in_scope_frontier
            else "INVALID_IDENTITY"
            if source_id in INVALID_FRONTIER_IDENTITIES
            else "OUT_OF_SCOPE"
        )
        row = rows.get(candidate_id)
        if row is None:
            rows[candidate_id] = _new_row(candidate_id, str(entity.get("title") or source_id), scope_status, "frontier")
            row = rows[candidate_id]
        else:
            _merge_origin(row, "frontier", source_id)

    for detail in comparison_details.get("responses", []):
        row = rows[detail["id"]]
        # Historical detail E5 is not an attention-signal-v2 strict result.
        # It must not enter current Overall even when it has a numeric score.
        _apply_component(
            row,
            value_key="market",
            status_key="market_status",
            version_key="market_version",
            value=_score(detail.get("market", {}).get("score")),
            status="LEGACY_AVAILABLE" if detail.get("market", {}).get("score") is not None else "MISSING",
            version="comparison-detail-v1",
        )

    for seed in frontier_customer.get("seeds", []):
        source_id = seed["candidate_id"]
        row = rows[canonical_id(source_id)]
        customer = seed.get("customer_evidence_score", {})
        row["e5"] = _score(customer.get("score"))
        row["e5_status"] = str(customer.get("status", "MISSING"))
        row["e5_version"] = customer.get("formula_version")
        row["observed_e5"] = _score(seed.get("provisional_customer_evidence_score", {}).get("score"))

    for score in frontier_market.get("scores", []):
        source_id = score["candidate_id"]
        row = rows[canonical_id(source_id)]
        _apply_component(
            row,
            value_key="market",
            status_key="market_status",
            version_key="market_version",
            value=_score(score.get("market_score")),
            status=str(score.get("score_status", "MISSING")),
            version=score.get("formula_version"),
            prefer=True,
        )

    for review in legacy_opportunity_reviews:
        row = rows[review["candidate_id"]]
        opportunity = _current_opportunity(review)
        _apply_component(
            row,
            value_key="public_opportunity",
            status_key="opportunity_status",
            version_key="opportunity_version",
            value=_score(opportunity.get("publicOpportunityScore")),
            status=str(opportunity.get("scoreStatus", "MISSING")),
            version=str(opportunity.get("publicOpportunityFormulaVersion", review.get("schema", "unknown"))),
        )

    for review in frontier_opportunity_reviews.get("reviews", []):
        row = rows[canonical_id(review["candidate_id"])]
        opportunity = _current_opportunity(review)
        _apply_component(
            row,
            value_key="public_opportunity",
            status_key="opportunity_status",
            version_key="opportunity_version",
            value=_score(opportunity.get("publicOpportunityScore")),
            status=str(opportunity.get("scoreStatus", "MISSING")),
            version=str(opportunity.get("publicOpportunityFormulaVersion", review.get("schema", "unknown"))),
        )

    for score in (market_overrides or {}).get("scores", []):
        row = rows[canonical_id(score["candidate_id"])]
        row["market"] = _score(score.get("market_score"))
        row["market_status"] = score["score_status"]
        row["market_version"] = score.get("formula_version", "absolute-v2")
    for review in (opportunity_overrides or {}).get("reviews", []):
        row = rows[canonical_id(review["candidate_id"])]
        opportunity = _current_opportunity(review)
        row["public_opportunity"] = _score(opportunity.get("publicOpportunityScore"))
        row["opportunity_status"] = opportunity["scoreStatus"]
        row["opportunity_version"] = opportunity["publicOpportunityFormulaVersion"]

    for row in rows.values():
        _finalize(row)
    return sorted(rows.values(), key=lambda row: row["candidate_id"])


def _finalize(row: dict[str, Any]) -> None:
    missing = [
        label
        for label, value in (("E5", row["e5"]), ("M", row["market"]), ("O", row["public_opportunity"]))
        if value is None
    ]
    row["missing_components"] = missing
    row["reference_overall"] = (
        mean_emo(row["observed_e5"], row["market"], row["public_opportunity"])
        if row["market_version"] == "absolute-v2" else None
    )
    if row["scope_status"] != "IN_SCOPE":
        row["overall_status"] = "NOT_APPLICABLE"
        row["current_overall"] = None
        row["bridge_overall"] = None
        return
    value = mean_emo(row["e5"], row["market"], row["public_opportunity"])
    if value is None:
        row["overall_status"] = "WAITING_" + "_".join(missing)
        row["current_overall"] = None
        row["bridge_overall"] = None
    elif row["market_version"] == "absolute-v2" and row["e5_version"] == "detail-e5-mean-v1":
        row["overall_status"] = "READY_PROVISIONAL"
        row["current_overall"] = value
        row["bridge_overall"] = None
    else:
        row["overall_status"] = "LEGACY_M_BRIDGE" if row["market_version"] != "absolute-v2" else "NONCURRENT_INPUT"
        row["current_overall"] = None
        row["bridge_overall"] = value if row["market_version"] != "absolute-v2" else None


def build_ledger(**inputs: Any) -> dict[str, Any]:
    rows = build_rows(**inputs)
    status_counts = Counter(row["overall_status"] for row in rows)
    return {
        "schema": "palgam_ai.emo_overall_ledger.v1",
        "formula": "mean(E5, M, publicOpportunityScore)",
        "current_market_formula_version": "absolute-v2",
        "seed_count": len(rows),
        "summary": {
            "scope_status": dict(sorted(Counter(row["scope_status"] for row in rows).items())),
            "overall_status": dict(sorted(status_counts.items())),
            "ready_current_overall": sum(row["current_overall"] is not None for row in rows),
            "legacy_m_bridge_overall": sum(row["bridge_overall"] is not None for row in rows),
            "observed_e5_reference_overall": sum(row["reference_overall"] is not None for row in rows),
        },
        "rows": rows,
    }


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_hashed_inputs(manifest_path: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """Load explicitly named inputs only after their recorded hashes match."""

    manifest = _load(manifest_path)
    entries = manifest.get("inputs")
    if not isinstance(entries, dict) or not entries:
        raise ValueError("input manifest requires a non-empty inputs object")
    loaded: dict[str, Any] = {}
    consumed: dict[str, dict[str, str]] = {}
    for name, entry in entries.items():
        if (
            not isinstance(entry, dict)
            or not isinstance(entry.get("path"), str)
            or not isinstance(entry.get("sha256"), str)
        ):
            raise ValueError(f"input manifest entry {name} requires path and sha256")
        path = (manifest_path.parent / entry["path"]).resolve()
        if not path.is_file():
            raise FileNotFoundError(f"missing input {name}: {path}")
        digest = _sha256(path)
        if digest != entry["sha256"]:
            raise ValueError(f"hash mismatch for input {name}")
        loaded[name] = _load(path)
        consumed[name] = {"path": str(path), "sha256": digest}
    required = {
        "comparison_set",
        "comparison_details",
        "frontier_entities",
        "frontier_market",
        "frontier_customer",
        "frontier_source_plan",
        "legacy_opportunity_reviews",
        "frontier_opportunity_reviews",
    }
    missing = required - loaded.keys()
    if missing:
        raise ValueError(f"input manifest missing required inputs: {sorted(missing)}")
    if not isinstance(loaded["legacy_opportunity_reviews"], list):
        raise ValueError("legacy_opportunity_reviews must be a list")
    if "market_overrides" in loaded and not isinstance(loaded["market_overrides"].get("scores"), list):
        raise ValueError("market_overrides requires scores")
    if "opportunity_overrides" in loaded and not isinstance(loaded["opportunity_overrides"].get("reviews"), list):
        raise ValueError("opportunity_overrides requires reviews")
    metadata = {
        "input_manifest_path": str(manifest_path.resolve()),
        "input_manifest_sha256": _sha256(manifest_path),
        "consumed_inputs": consumed,
    }
    return loaded, metadata


def publish_ledger(output_dir: Path, ledger: dict[str, Any], metadata: dict[str, Any]) -> None:
    """Atomically publish a new ledger; historical output directories are exclusive."""

    if output_dir.exists():
        raise FileExistsError("ledger output directory must not already exist")
    temporary = output_dir.with_name(f".{output_dir.name}.publishing-{os.getpid()}")
    if temporary.exists():
        raise FileExistsError(f"temporary output already exists: {temporary}")
    temporary.mkdir(parents=True)
    metadata = metadata | {
        "schema": "palgam_ai.emo_overall_ledger_input.v2",
        "data_integrity_passed": True,
        "overall_goal_met": ledger["summary"]["ready_current_overall"] > 1,
    }
    (temporary / "ledger.json").write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (temporary / "metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (temporary / "findings.md").write_text(_markdown(ledger), encoding="utf-8")
    temporary.replace(output_dir)


def _render_score(row: dict[str, Any], key: str) -> str:
    number = row[key]
    return "—" if number is None else f"{number:.2f}"


def _markdown(ledger: dict[str, Any]) -> str:
    summary = ledger["summary"]
    ready = [row for row in ledger["rows"] if row["current_overall"] is not None]
    references = [row for row in ledger["rows"] if row.get("reference_overall") is not None]
    bridge = sorted(
        (row for row in ledger["rows"] if row["bridge_overall"] is not None),
        key=lambda row: (-row["bridge_overall"], row["candidate_id"]),
    )
    lines = [
        f"# 전체 E/M/O/Overall 원장 — {date.today().isoformat()}",
        "",
        "## 결론",
        "",
        f"저장된 시드 **{ledger['seed_count']}개 전체**를 합쳤다. `current_overall`은 strict E5·"
        "`absolute-v2` M·공개 O가 모두 있는 경우에만 계산한다. 현재 조건을 모두 충족한 "
        f"후보는 **{summary['ready_current_overall']}개**이며, 비교 세트의 이전 M을 사용한 "
        f"산술값은 **{summary['legacy_m_bridge_overall']}개**를 별도 `bridge_overall`로 보존했다.",
        "",
        "`NOT_APPLICABLE`은 결측이 아니라 범위 제외 상태다. `WAITING_*`은 0점이 아니라 "
        "해당 축의 아직 산정되지 않은 상태다.",
        "",
        "## 현재 버전 Overall",
        "",
        "| 후보 | E5 | M (absolute-v2) | 공개 O | Overall |",
        "|---|---:|---:|---:|---:|",
    ]
    lines.extend(
        f"| {row['title']} | {row['e5']:.2f} | {row['market']:.2f} | "
        f"{row['public_opportunity']:.2f} | **{row['current_overall']:.2f}** |"
        for row in ready
    )
    lines.extend(["", "## 관측 E5 참조 Overall (순위·현재 Overall 아님)", "",
                  "| 후보 | 관측 E5 | M | O | 참조 Overall |", "|---|---:|---:|---:|---:|"])
    lines.extend(
        f"| {row['title']} | {row['observed_e5']:.2f} | {row['market']:.2f} | "
        f"{row['public_opportunity']:.2f} | {row['reference_overall']:.2f} |"
        for row in references
    )
    lines.extend(
        [
            "",
            "## 이전 M 브리지값 (최종 순위 금지)",
            "",
            "| 후보 | E5 | 이전 M | 공개 O | 브리지 Overall |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    lines.extend(
        f"| {row['title']} | {row['e5']:.2f} | {row['market']:.2f} | "
        f"{row['public_opportunity']:.2f} | {row['bridge_overall']:.2f} |"
        for row in bridge
    )
    lines.extend(
        [
            "",
            f"## {ledger['seed_count']}개 전체 상태",
            "",
            "| 후보 ID | 범위 | E5 | M | 공개 O | 산출 상태 | 현재 Overall | 브리지 Overall |",
            "|---|---|---:|---:|---:|---|---:|---:|",
        ]
    )
    for row in ledger["rows"]:
        lines.append(
            (
                "| {candidate_id} | {scope_status} | {e5} | {market} | {opportunity} | "
                "{overall_status} | {current} | {bridge} |"
            ).format(
                candidate_id=row["candidate_id"],
                scope_status=row["scope_status"],
                e5=_render_score(row, "e5"),
                market=_render_score(row, "market"),
                opportunity=_render_score(row, "public_opportunity"),
                overall_status=row["overall_status"],
                current=_render_score(row, "current_overall"),
                bridge=_render_score(row, "bridge_overall"),
            )
        )
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-manifest", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    inputs, metadata = load_hashed_inputs(args.input_manifest)
    ledger = build_ledger(**inputs)
    publish_ledger(args.output_dir, ledger, metadata)
    print(json.dumps(ledger["summary"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Build and validate PALGAM-BE V10 market-detail load inputs.

The builder is deliberately a conversion boundary: it never fetches sources,
re-scores M, or fills missing market values.  It turns the append-only market
observation and score artifacts into a JSON document that the BE loader can
consume after its own Flyway migration is present.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Iterable, Mapping
from pathlib import Path


class MarketLoadValidationError(ValueError):
    """Raised before an incomplete market-detail payload reaches BE."""


MAPPING_LEVELS = {"direct": "DIRECT", "adjacent": "ADJACENT", "unresolved": "UNRESOLVED"}
RESEARCH_STATUSES = {"COMPLETE", "PARTIAL", "FAILED"}
METRICS = (
    "SCOPE_MAPPING",
    "PREVIOUS_SIZE",
    "CURRENT_SIZE",
    "RECENT_GROWTH",
    "HISTORICAL_CAGR",
    "FORECAST_CAGR",
)


def _read_json(path: Path) -> Mapping[str, object]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise MarketLoadValidationError(f"{path}: expected a JSON object")
    return payload


def _missing_reason(field: str, observation: Mapping[str, object]) -> str:
    limitations = observation.get("limitations")
    suffix = f" {limitations}" if isinstance(limitations, str) and limitations else ""
    return f"{field} was not present in the collected market original.{suffix}"


def _citation(metric: str, observation: Mapping[str, object], quote: str) -> dict[str, object]:
    return {
        "metric": metric,
        "publisher": observation["publisher"],
        "source_url": observation["source_url"],
        "retrieved_at": observation["retrieved_at"],
        "quote": quote,
    }


def _recent_growth(observation: Mapping[str, object]) -> float | None:
    previous = observation.get("previous_market_size")
    current = observation.get("market_size")
    previous_year = observation.get("previous_year")
    current_year = observation.get("base_year")
    if not all(isinstance(value, int | float) for value in (previous, current, previous_year, current_year)):
        return None
    if previous <= 0 or current_year <= previous_year:
        return None
    return round(((current / previous) ** (1 / (current_year - previous_year)) - 1) * 100, 4)


def _research_status(observation: Mapping[str, object] | None, score: Mapping[str, object] | None) -> str:
    if observation is None or observation.get("collection_status") != "collected":
        return "FAILED"
    if score is None or score.get("score_status") != "provisional_automated":
        return "PARTIAL"
    return "COMPLETE"


def _build_citations(observation: Mapping[str, object]) -> list[dict[str, object]]:
    definition_quote = observation.get("definition_quote")
    value_quote = observation.get("value_quote")
    if not isinstance(definition_quote, str) or not isinstance(value_quote, str):
        raise MarketLoadValidationError("collected observation requires definition_quote and value_quote")
    citations = [_citation("SCOPE_MAPPING", observation, definition_quote)]
    if observation.get("previous_market_size") is not None:
        citations.append(_citation("PREVIOUS_SIZE", observation, value_quote))
    if observation.get("market_size") is not None:
        citations.append(_citation("CURRENT_SIZE", observation, value_quote))
    if _recent_growth(observation) is not None:
        citations.append(
            {
                **_citation("RECENT_GROWTH", observation, value_quote),
                "calculation": (
                    "Derived from PREVIOUS_SIZE and CURRENT_SIZE in this same observation; "
                    "not historical CAGR."
                ),
            }
        )
    if observation.get("historical_cagr") is not None:
        citations.append(_citation("HISTORICAL_CAGR", observation, value_quote))
    if observation.get("forecast_cagr") is not None:
        citations.append(_citation("FORECAST_CAGR", observation, value_quote))
    return citations


def _market_values(observation: Mapping[str, object] | None) -> dict[str, object]:
    if observation is None:
        return {
            "previous_size": None,
            "previous_year": None,
            "current_size": None,
            "current_year": None,
            "recent_growth": None,
            "historical_cagr": None,
            "forecast_cagr": None,
            "missing_reasons": {metric: "No collected market observation was available." for metric in METRICS[1:]},
        }
    values = {
        "previous_size": observation.get("previous_market_size"),
        "previous_year": observation.get("previous_year"),
        "current_size": observation.get("market_size"),
        "current_year": observation.get("base_year"),
        "recent_growth": _recent_growth(observation),
        "historical_cagr": observation.get("historical_cagr"),
        "forecast_cagr": observation.get("forecast_cagr"),
        "missing_reasons": {},
    }
    for field, metric in (
        ("previous_size", "PREVIOUS_SIZE"),
        ("current_size", "CURRENT_SIZE"),
        ("recent_growth", "RECENT_GROWTH"),
        ("historical_cagr", "HISTORICAL_CAGR"),
        ("forecast_cagr", "FORECAST_CAGR"),
    ):
        if values[field] is None:
            values["missing_reasons"][metric] = _missing_reason(field, observation)
    return values


def build_load_input(
    observations: Iterable[Mapping[str, object]],
    scores: Iterable[Mapping[str, object]],
    block_mapping: Mapping[str, str],
) -> dict[str, object]:
    """Return deterministic V10 load input without mutating source artifacts."""

    observations_by_candidate = {str(row["candidate_id"]): row for row in observations}
    scores_by_candidate = {str(row["candidate_id"]): row for row in scores}
    rows = []
    for candidate_id, block_id in sorted(block_mapping.items()):
        observation = observations_by_candidate.get(candidate_id)
        score = scores_by_candidate.get(candidate_id)
        mapping_level = (observation or score or {}).get("mapping_level", "unresolved")
        if mapping_level not in MAPPING_LEVELS:
            raise MarketLoadValidationError(f"{candidate_id}: unsupported mapping_level {mapping_level!r}")
        status = _research_status(observation, score)
        values = _market_values(observation)
        scope_reason = observation.get("limitations") if observation else (
            "No market taxonomy could be resolved from the source artifacts."
        )
        research_reason = (score or {}).get("reason") or (
            "Collected market observation is ready for V10 load." if observation else scope_reason
        )
        row = {
            "block_id": block_id,
            "candidate_id": candidate_id,
            "market_taxonomy": (observation or score or {}).get("market_taxonomy"),
            "mapping_level": MAPPING_LEVELS[mapping_level],
            "mapping_rationale": scope_reason,
            "scope_type": MAPPING_LEVELS[mapping_level],
            "research_status": status,
            "research_reason": research_reason,
            "geography": observation.get("geography") if observation else None,
            "currency": observation.get("currency") if observation else None,
            "unit": observation.get("unit") if observation else None,
            "market_score": score.get("market_score") if score else None,
            "score_status": score.get("score_status") if score else "unresolved",
            "values": values,
            "citations": _build_citations(observation) if observation else [],
        }
        validate_load_row(row)
        rows.append(row)
    return {"schema": "palgam_ai.block_market_v10_load_input.v1", "rows": rows}


def validate_load_row(row: Mapping[str, object]) -> None:
    """Equivalent pre-load guard for BE's assert_block_market_research_complete()."""

    status = row.get("research_status")
    if status not in RESEARCH_STATUSES:
        raise MarketLoadValidationError(f"{row.get('candidate_id')}: invalid research_status")
    for field in ("mapping_level", "mapping_rationale", "scope_type", "research_reason"):
        if not row.get(field):
            raise MarketLoadValidationError(f"{row.get('candidate_id')}: {field} is required")
    if status == "FAILED":
        if row.get("market_score") is not None or row.get("citations"):
            raise MarketLoadValidationError(f"{row.get('candidate_id')}: FAILED row cannot contain score or citations")
        return
    values = row.get("values")
    citations = row.get("citations")
    if not isinstance(values, Mapping) or not isinstance(citations, list):
        raise MarketLoadValidationError(f"{row.get('candidate_id')}: values and citations are required")
    cited_metrics = {citation.get("metric") for citation in citations if isinstance(citation, Mapping)}
    if "SCOPE_MAPPING" not in cited_metrics:
        raise MarketLoadValidationError(f"{row.get('candidate_id')}: SCOPE_MAPPING citation is required")
    for field, metric in (
        ("previous_size", "PREVIOUS_SIZE"),
        ("current_size", "CURRENT_SIZE"),
        ("recent_growth", "RECENT_GROWTH"),
        ("historical_cagr", "HISTORICAL_CAGR"),
        ("forecast_cagr", "FORECAST_CAGR"),
    ):
        if values.get(field) is not None and metric not in cited_metrics:
            raise MarketLoadValidationError(f"{row.get('candidate_id')}: {metric} value requires citation")
        if values.get(field) is None and metric not in values.get("missing_reasons", {}):
            raise MarketLoadValidationError(f"{row.get('candidate_id')}: {metric} missing reason is required")
    for citation in citations:
        if not isinstance(citation, Mapping):
            raise MarketLoadValidationError(f"{row.get('candidate_id')}: citation must be an object")
        for field in ("metric", "publisher", "source_url", "retrieved_at", "quote"):
            if not citation.get(field):
                raise MarketLoadValidationError(f"{row.get('candidate_id')}: citation {field} is required")


def validate_load_input(payload: Mapping[str, object]) -> None:
    """Validate an already-built artifact immediately before the BE load step."""

    if payload.get("schema") != "palgam_ai.block_market_v10_load_input.v1":
        raise MarketLoadValidationError("unexpected block-market load schema")
    rows = payload.get("rows")
    if not isinstance(rows, list):
        raise MarketLoadValidationError("rows must be an array")
    for row in rows:
        if not isinstance(row, Mapping):
            raise MarketLoadValidationError("row must be an object")
        validate_load_row(row)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observations", type=Path)
    parser.add_argument("scores", type=Path)
    parser.add_argument("block_mapping", type=Path, help="JSON object mapping candidate_id to block_id")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    observations = _read_json(args.observations).get("observations", [])
    scores = _read_json(args.scores).get("scores", [])
    mapping = _read_json(args.block_mapping)
    if not isinstance(observations, list) or not isinstance(scores, list):
        raise MarketLoadValidationError("market artifacts must contain observations and scores arrays")
    result = build_load_input(observations, scores, {str(key): str(value) for key, value in mapping.items()})
    validate_load_input(result)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

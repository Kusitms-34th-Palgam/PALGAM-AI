"""Normalize saved market originals and calculate review-free provisional M.

The script never fetches a URL.  It reads only originals previously collected
through the required engine, preserves the exact line that supplied each value,
and leaves incomplete or incomparable observations unscored.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

SOURCE_TIER_B_HOSTS = frozenset(
    {
        "grandviewresearch.com",
        "mordorintelligence.com",
        "marketsandmarkets.com",
        "fortunebusinessinsights.com",
        "emergenresearch.com",
        "market.us",
    }
)
USD_YEAR_RE = re.compile(
    r"USD\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*(?:billion|bn)\s*(?:in|by)\s*(20\d{2})",
    flags=re.IGNORECASE,
)
CAGR_RE = re.compile(r"(?:CAGR\s*(?:of)?|at\s+a\s+CAGR\s+of)\s*([0-9]+(?:\.[0-9]+)?)\s*%", re.IGNORECASE)


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def source_tier(url: str) -> str:
    host = (urlsplit(url).hostname or "").casefold().removeprefix("www.")
    if host in SOURCE_TIER_B_HOSTS:
        return "B"
    return "C"


def _value_quote(text: str, taxonomy: str) -> str | None:
    tokens = tuple(token for token in re.split(r"\W+", taxonomy.casefold()) if token)
    for line in (line.strip() for line in text.splitlines() if line.strip()):
        lowered = line.casefold()
        if len(line) <= 2_000 and "usd" in lowered and all(token in lowered for token in tokens):
            if USD_YEAR_RE.search(line):
                return line
    return None


def normalize_row(row: dict) -> dict | None:
    """Extract a source-backed global USD observation, or preserve no inference."""

    if row.get("status") != "collected" or row.get("relevance") != "relevant":
        return None
    taxonomy = row.get("market_taxonomy")
    text = row.get("text")
    if not isinstance(taxonomy, str) or not isinstance(text, str):
        return None
    quote = _value_quote(text, taxonomy)
    if quote is None or "global" not in quote.casefold():
        return None
    values = [(float(raw.replace(",", "")), int(year)) for raw, year in USD_YEAR_RE.findall(quote)]
    if not values:
        return None
    values = sorted(set(values), key=lambda value: value[1])
    current_value, current_year = values[-1]
    previous = values[-2] if len(values) > 1 else None
    cagr = CAGR_RE.search(quote)
    host = (urlsplit(row["url"]).hostname or "unknown").casefold().removeprefix("www.")
    return {
        "candidate_id": row["candidate_id"],
        "candidate_title": row["candidate_title"],
        "market_taxonomy": taxonomy,
        "mapping_level": row["mapping_level"],
        "geography": "global",
        "currency": "USD",
        "unit": "billion",
        "base_year": current_year,
        "market_size": current_value,
        "previous_market_size": previous[0] if previous else None,
        "previous_year": previous[1] if previous else None,
        "forecast_cagr": float(cagr.group(1)) if cagr else None,
        "historical_cagr": None,
        "source_tier": source_tier(row["url"]),
        "source_url": row["url"],
        "publisher": host,
        "retrieved_at": row["observed_utc"],
        "definition_quote": quote,
        "value_quote": quote,
        "collection_status": row["status"],
        "review_status": "provisional_automated",
        "document_sha256": row["text_sha256"],
        "product_signal_score": None,
        "product_signal_source_count": 0,
        "product_signal_quote": None,
        "limitations": (
            "Market-category observation; it does not establish product sales or product-specific TAM. "
            "The exact source definition is retained in definition_quote."
        ),
    }


def _recent_growth(observation: dict) -> float | None:
    previous = observation["previous_market_size"]
    previous_year = observation["previous_year"]
    if previous is None or previous_year is None or previous <= 0:
        return None
    period = observation["base_year"] - previous_year
    if period <= 0:
        return None
    return (((observation["market_size"] / previous) ** (1 / period)) - 1) * 100


def _market_size_score(value: float) -> float:
    if value >= 100:
        return 100.0
    if value >= 25:
        return 80.0
    if value >= 10:
        return 65.0
    if value >= 5:
        return 50.0
    if value >= 1:
        return 35.0
    return 20.0


def _growth_score(value: float) -> float:
    if value >= 20:
        return 100.0
    if value >= 12:
        return 80.0
    if value >= 8:
        return 65.0
    if value >= 4:
        return 45.0
    if value > 0:
        return 25.0
    return 0.0


def product_signal_score(source_count: int) -> float | None:
    """Score only preserved independent, model-specific source groups."""

    if source_count >= 20:
        return 100.0
    if source_count >= 8:
        return 75.0
    if source_count >= 3:
        return 50.0
    if source_count >= 1:
        return 25.0
    return None


def score_observations(observations: list[dict]) -> list[dict]:
    """Calculate each product's absolute M without a cohort or peer ranking."""

    candidates = {observation["candidate_id"]: observation for observation in observations}
    results = []
    for candidate_id, item in sorted(candidates.items()):
        recent_growth = _recent_growth(item)
        product_score = item["product_signal_score"]
        missing = []
        if item["source_tier"] != "B":
            missing.append("B-tier market source")
        if recent_growth is None:
            missing.append("recent growth")
        if item["forecast_cagr"] is None:
            missing.append("forecast growth")
        if product_score is None:
            missing.append("product-level independent signal")
        if missing:
            results.append(
                {
                    "candidate_id": candidate_id,
                    "market_taxonomy": item["market_taxonomy"],
                    "mapping_level": item["mapping_level"],
                    "market_score": None,
                    "score_status": "partial",
                    "review_status": "provisional_automated",
                    "formula_version": "absolute-v1",
                    "source_url": item["source_url"],
                    "reason": f"Missing required absolute-M input: {', '.join(missing)}.",
                }
            )
            continue
        assert recent_growth is not None and item["forecast_cagr"] is not None and product_score is not None
        components = {
            "market_size_score": _market_size_score(item["market_size"]),
            "recent_growth_score": _growth_score(recent_growth),
            "forecast_growth_score": _growth_score(item["forecast_cagr"]),
            "product_signal_score": product_score,
        }
        value = round(
            0.30 * components["market_size_score"]
            + 0.20 * components["recent_growth_score"]
            + 0.20 * components["forecast_growth_score"]
            + 0.30 * components["product_signal_score"],
            4,
        )
        results.append(
            {
                "candidate_id": candidate_id,
                "market_taxonomy": item["market_taxonomy"],
                "mapping_level": item["mapping_level"],
                "market_score": value,
                "score_status": "provisional_automated",
                "review_status": "provisional_automated",
                "formula_version": "absolute-v1",
                "components": components,
                "source_url": item["source_url"],
                "reason": "Fixed absolute rubric with market context and product-level independent signal.",
            }
        )
    return results


def _product_signals(run: Path, ledger_name: str) -> dict[str, dict]:
    ledger = run / ledger_name
    if not ledger.is_file():
        return {}
    signals = {}
    for seed in _read_json(ledger).get("seeds", []):
        citations = seed.get("citations", [])
        count = len({citation.get("source_group") for citation in citations if citation.get("source_group")})
        signals[seed["candidate_id"]] = {
            "product_signal_source_count": count,
            "product_signal_score": product_signal_score(count),
            "product_signal_quote": citations[0]["quote"] if citations else None,
        }
    return signals


def build(run: Path, *, observations_name: str, output_name: str, ledger_name: str) -> tuple[Path, Path]:
    entities = _read_json(run / "entities.json")["entities"]
    raw_paths = sorted((run / "market-context-pages").glob("*.json"))
    signals = _product_signals(run, ledger_name)
    observations = [
        {**item, **signals.get(item["candidate_id"], {})}
        for path in raw_paths
        if (item := normalize_row(_read_json(path))) is not None
    ]
    observations_path = run / observations_name
    if not observations_path.exists():
        _write_json(
            observations_path,
            {
                "schema": "palgam_ai.frontier_market_observations.v2",
                "source_run": str(run),
                "observations": observations,
            },
        )
    results = {item["candidate_id"]: item for item in score_observations(observations)}
    for entity in entities:
        if not entity.get("scoring_eligible") or entity["id"] in results:
            continue
        results[entity["id"]] = {
            "candidate_id": entity["id"],
            "market_taxonomy": None,
            "mapping_level": "unresolved",
            "market_score": None,
            "score_status": "unresolved",
            "review_status": "provisional_automated",
            "source_url": None,
            "reason": "No normalized market observation was available from collected originals.",
        }
    output = run / output_name
    if not output.exists():
        _write_json(
            output,
            {
                "schema": "palgam_ai.frontier_market_provisional_scores.v2",
                "source_run": str(run),
                "review_required": False,
                "review_status": "provisional_automated",
                "formula_version": "absolute-v1",
                "scores": [results[candidate_id] for candidate_id in sorted(results)],
            },
        )
    return observations_path, output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--observations-name", default="frontier-market-observations-v2.json")
    parser.add_argument("--output-name", default="frontier-market-provisional-scores-v2.json")
    parser.add_argument("--ledger-name", default="seed-source-coverage-ledger-v2.json")
    args = parser.parse_args()
    observations, scores = build(
        args.run,
        observations_name=args.observations_name,
        output_name=args.output_name,
        ledger_name=args.ledger_name,
    )
    print(observations)
    print(scores)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

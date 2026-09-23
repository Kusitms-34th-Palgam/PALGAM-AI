"""Normalize saved market originals and calculate review-free provisional M.

The script never fetches a URL.  It reads only originals previously collected
through the required engine, preserves the exact line that supplied each value,
and leaves incomplete or incomparable observations unscored.

``absolute-v2`` keeps only market-context components.  The former
``product_signal_score`` counted independent documents that mention the model
name; that measures attention, which the customer-evidence Attention axis
already owns, so it is not a market-size input.
"""

from __future__ import annotations

import argparse
import json
import re
from datetime import UTC, datetime
from html import unescape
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
# "globally" in a national-market sentence is not a global market definition.
GLOBAL_RE = re.compile(r"\bglobal\b", re.IGNORECASE)


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def source_tier(url: str, extra_b_hosts: frozenset[str] = frozenset()) -> str:
    """Classify a market original as B or C.

    The spec defines B as a research summary that publishes the market definition,
    geography and reference year, and C as second-hand republishing with an unstated
    definition.  The host set is the mechanism for that judgement; a cohort may add
    hosts whose retained originals satisfy the same contract.
    """

    host = (urlsplit(url).hostname or "").casefold().removeprefix("www.")
    if host in SOURCE_TIER_B_HOSTS or host in extra_b_hosts:
        return "B"
    return "C"


def _value_quote(text: str, taxonomy: str) -> str | None:
    tokens = tuple(token for token in re.split(r"\W+", taxonomy.casefold()) if token)
    # Engine returns either markdown or raw HTML. Strip markup without joining
    # unrelated elements into one apparent market definition.
    cleaned = re.sub(r"<[^>]*>", "\n", text) if "<" in text else text
    for line in (line.strip() for line in cleaned.splitlines() if line.strip()):
        line = unescape(line)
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
    if quote is None or GLOBAL_RE.search(quote) is None:
        return None
    values = [(float(raw.replace(",", "")), int(year)) for raw, year in USD_YEAR_RE.findall(quote)]
    if not values:
        return None
    # Forecast points are not historical growth. A quoted future projection
    # must never masquerade as the most recent realised market size.
    observed_year = datetime.now(UTC).year
    # A current-year value labelled "projected to grow from" is still a
    # projection, not an observed point. Prefer prior-year realised data.
    if "projected to grow from" in quote.casefold() or "is projected to grow from" in quote.casefold():
        observed_year -= 1
    historical = sorted({(value, year) for value, year in values if year <= observed_year}, key=lambda v: v[1])
    if not historical:
        return None
    current_value, current_year = historical[-1]
    previous = historical[-2] if len(historical) > 1 else None
    # "estimated in 2025" and "projected from 2026" are not two realised
    # observations. The caller may still retain the size and forecast CAGR.
    if "estimated" in quote.casefold() and "projected" in quote.casefold():
        previous = None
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


def _selection_key(observation: dict) -> tuple[bool, bool, str]:
    """Prefer a B-tier observation whose one definition supplies all three inputs.

    File order must not decide M: several originals of the same taxonomy can be
    collected for one seed, and only a single-source observation may be scored.
    """

    complete = _recent_growth(observation) is not None and observation["forecast_cagr"] is not None
    return (observation["source_tier"] != "B", not complete, observation["source_url"])


def score_observations(observations: list[dict]) -> list[dict]:
    """Calculate each product's absolute M without a cohort or peer ranking."""

    candidates: dict[str, dict] = {}
    for observation in sorted(observations, key=_selection_key):
        candidates.setdefault(observation["candidate_id"], observation)
    results = []
    for candidate_id, item in sorted(candidates.items()):
        recent_growth = _recent_growth(item)
        missing = []
        if item["source_tier"] != "B":
            missing.append("B-tier market source")
        if recent_growth is None:
            missing.append("recent growth")
        if item["forecast_cagr"] is None:
            missing.append("forecast growth")
        if missing:
            results.append(
                {
                    "candidate_id": candidate_id,
                    "market_taxonomy": item["market_taxonomy"],
                    "mapping_level": item["mapping_level"],
                    "market_score": None,
                    "score_status": "partial",
                    "review_status": "provisional_automated",
                    "formula_version": "absolute-v2",
                    "source_url": item["source_url"],
                    "reason": f"Missing required absolute-M input: {', '.join(missing)}.",
                }
            )
            continue
        assert recent_growth is not None and item["forecast_cagr"] is not None
        components = {
            "market_size_score": _market_size_score(item["market_size"]),
            "recent_growth_score": _growth_score(recent_growth),
            "forecast_growth_score": _growth_score(item["forecast_cagr"]),
        }
        value = round(
            0.50 * components["market_size_score"]
            + 0.25 * components["recent_growth_score"]
            + 0.25 * components["forecast_growth_score"],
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
                "formula_version": "absolute-v2",
                "components": components,
                "source_url": item["source_url"],
                "reason": "Fixed absolute market-context rubric; product mention counts are not a market input.",
            }
        )
    return results


def build(run: Path, *, observations_name: str, output_name: str) -> tuple[Path, Path]:
    entities = _read_json(run / "entities.json")["entities"]
    raw_paths = sorted((run / "market-context-pages").glob("*.json"))
    originals = [_read_json(path) for path in raw_paths]
    observations = [
        item
        for row in originals
        if (item := normalize_row(row)) is not None
    ]
    observations_path = run / observations_name
    if not observations_path.exists():
        _write_json(
            observations_path,
            {
                "schema": "palgam_ai.frontier_market_observations.v3",
                "source_run": str(run),
                "observations": observations,
            },
        )
    results = {item["candidate_id"]: item for item in score_observations(observations)}
    for entity in entities:
        if not entity.get("scoring_eligible") or entity["id"] in results:
            continue
        collected = [row for row in originals if row.get("candidate_id") == entity["id"]
                     and row.get("status") == "collected" and row.get("relevance") == "relevant"]
        first = collected[0] if collected else None
        results[entity["id"]] = {
            "candidate_id": entity["id"],
            "market_taxonomy": first["market_taxonomy"] if first else None,
            "mapping_level": first["mapping_level"] if first else "unresolved",
            "market_score": None,
            "score_status": "partial" if first else "unresolved",
            "review_status": "provisional_automated",
            "source_url": None,
            "reason": ("Collected originals did not contain a normalized same-definition market "
                       "size, two realized growth points and forecast CAGR."
                       if first else "No collected relevant market originals were available."),
        }
    output = run / output_name
    if not output.exists():
        _write_json(
            output,
            {
                "schema": "palgam_ai.frontier_market_provisional_scores.v3",
                "source_run": str(run),
                "review_required": False,
                "review_status": "provisional_automated",
                "formula_version": "absolute-v2",
                "scores": [results[candidate_id] for candidate_id in sorted(results)],
            },
        )
    return observations_path, output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--observations-name", default="frontier-market-observations-v3.json")
    parser.add_argument("--output-name", default="frontier-market-provisional-scores-v3.json")
    args = parser.parse_args()
    observations, scores = build(
        args.run,
        observations_name=args.observations_name,
        output_name=args.output_name,
    )
    print(observations)
    print(scores)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

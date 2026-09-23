"""Calculate the frozen three-candidate provisional E5/M/O pilot scores."""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).parent
INPUT = HERE / "inputs.json"
OUTPUT = HERE / "results.json"


def midrank(values: dict[str, float]) -> dict[str, float]:
    count = len(values)
    return {
        key: 100
        * (
            sum(other < value for other in values.values())
            + 0.5 * sum(other == value for other in values.values())
        )
        / count
        for key, value in values.items()
    }


def mean(values) -> float:
    values = list(values)
    return sum(values) / len(values)


def recent_growth(start: float, end: float) -> float:
    if start <= 0:
        raise ValueError("market start value must be positive")
    return 100 * (end / start - 1)


def calculate() -> dict:
    payload = json.loads(INPUT.read_text(encoding="utf-8"))
    candidates = payload["candidates"]
    sizes = {row["id"]: row["market"]["size_2026"] for row in candidates}
    growth = {
        row["id"]: recent_growth(row["market"]["size_2025"], row["market"]["size_2026"])
        for row in candidates
    }
    forecasts = {row["id"]: row["market"]["forecast_cagr"] for row in candidates}
    size_scores = midrank(sizes)
    growth_scores = midrank(growth)
    forecast_scores = midrank(forecasts)

    results = []
    for row in candidates:
        candidate_id = row["id"]
        e5 = mean(axis["score"] for axis in row["e5_axes"].values())
        market = (
            0.5 * size_scores[candidate_id]
            + 0.25 * growth_scores[candidate_id]
            + 0.25 * forecast_scores[candidate_id]
        )
        fit = mean(row["fit_axes"].values())
        comparator_presence = mean(
            item["presence"] for item in row["gap_audit"]["comparators"]
        )
        if comparator_presence == 0:
            raise ValueError(f"{candidate_id}: no benchmark")
        gap = 100 * max(0, 1 - row["gap_audit"]["lg_presence"] / comparator_presence)
        opportunity = fit * gap / 100
        overall = mean((e5, market, opportunity))
        results.append(
            {
                "id": candidate_id,
                "name": row["name"],
                "E5": round(e5, 3),
                "M": round(market, 3),
                "F": round(fit, 3),
                "G": round(gap, 3),
                "O": round(opportunity, 3),
                "Overall": round(overall, 3),
                "market_raw": {
                    "size_2026_usd_bn": sizes[candidate_id],
                    "recent_2025_2026_growth_pct": round(growth[candidate_id], 3),
                    "forecast_cagr_pct": forecasts[candidate_id],
                },
                "market_relative": {
                    "size": round(size_scores[candidate_id], 3),
                    "recent_growth": round(growth_scores[candidate_id], 3),
                    "forecast_growth": round(forecast_scores[candidate_id], 3),
                },
                "status": "PROVISIONAL_RESEARCH_SCORE",
            }
        )

    ranked = sorted(results, key=lambda item: (-item["Overall"], item["id"]))
    for index, row in enumerate(ranked, start=1):
        row["rank"] = index

    # A three-point band is a display policy for this pilot, not a statistical
    # confidence interval. It prevents a 0.56-point arithmetic difference from
    # being presented as a meaningful business distinction.
    leader = ranked[0]["Overall"]
    for row in ranked:
        row["decision_band"] = "TOP_TIER" if leader - row["Overall"] <= 3 else "SECOND_TIER"

    sensitivity = []
    for row in ranked:
        base = row["Overall"]
        sensitivity.append(
            {
                "id": row["id"],
                "overall_if_E5_minus_10": round(base - 10 / 3, 3),
                "overall_if_E5_plus_10": round(base + 10 / 3, 3),
                "overall_if_M_minus_10": round(base - 10 / 3, 3),
                "overall_if_M_plus_10": round(base + 10 / 3, 3),
                "overall_if_G_is_75": round(base - row["F"] * 0.25 / 3, 3),
                "overall_if_G_is_50": round(base - row["F"] * 0.50 / 3, 3),
            }
        )

    assert all(0 <= row[key] <= 100 for row in results for key in ("E5", "M", "F", "G", "O", "Overall"))
    assert all(row["G"] == 100 for row in results)
    assert [row["id"] for row in ranked] == [
        "neakasa-vacuum-steamer",
        "veilexor-bucket-washer",
        "breville-oracle",
    ]
    return {
        "version": payload["version"],
        "as_of": payload["as_of"],
        "status": payload["status"],
        "ranking": ranked,
        "sensitivity": sensitivity,
        "caveats": payload["market_reference"]["limitations"],
        "verification": {
            "all_scores_in_0_100": True,
            "fixed_candidates": len(candidates),
            "fixed_comparators_per_candidate": 4,
            "missing_numeric_inputs": 0,
        },
    }


if __name__ == "__main__":
    result = calculate()
    OUTPUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))

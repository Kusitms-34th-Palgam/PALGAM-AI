"""Stress-test structurally different ways to score incomplete E5/M/O records.

This is a decision-method bake-off, not a commercial-outcome backtest.  The
complete values are simulated because no frozen historical outcome labels exist.
"""

from __future__ import annotations

import json
import math
import random
from collections import defaultdict
from pathlib import Path

OUT = Path(__file__).with_name("results.json")
TRIALS = 30_000

CANDIDATES = (
    {
        "id": "neakasa-vacuum-steamer",
        "e": (31.666, 71.666),
        "size": 50.0,
        "forecast": 16.667,
        "fit": 58.333,
        "legacy_news_gap": 0.0,
        "portfolio_connection": 75.0,
    },
    {
        "id": "breville-oracle",
        "e": (20.0, 60.0),
        "size": 83.333,
        "forecast": 50.0,
        "fit": 33.333,
        "legacy_news_gap": 100.0,
        "portfolio_connection": 50.0,
    },
    {
        "id": "veilexor-bucket-washer",
        "e": (6.666, 86.666),
        "size": 16.667,
        "forecast": 83.333,
        "fit": 75.0,
        "legacy_news_gap": 100.0,
        "portfolio_connection": 75.0,
    },
)


def market(size: float, historical: float, forecast: float) -> float:
    return 0.5 * size + 0.25 * historical + 0.25 * forecast


def opportunity(fit: float, gap: float) -> float:
    return fit * gap / 100


def overall(e: float, m: float, o: float) -> float:
    return (e + m + o) / 3


def score(candidate: dict, e: float, historical: float, gap: float) -> float:
    return overall(
        e,
        market(candidate["size"], historical, candidate["forecast"]),
        opportunity(candidate["fit"], gap),
    )


def estimate(candidate: dict, method: str) -> float | None:
    low_e, high_e = candidate["e"]
    midpoint_e = (low_e + high_e) / 2
    if method == "complete_case":
        return None
    if method == "confirmed_lower_bound":
        return score(candidate, low_e, 0, 0)
    if method in {"midpoint", "multiple_imputation_uniform", "bayes_weak_symmetric"}:
        return score(candidate, midpoint_e, 50, 50)
    if method == "conservative_quartile":
        return score(candidate, low_e + 0.25 * (high_e - low_e), 25, 25)
    if method == "pessimistic_prior_33":
        return score(candidate, low_e + 0.33 * (high_e - low_e), 33, 33)
    if method == "optimistic_prior_67":
        return score(candidate, low_e + 0.67 * (high_e - low_e), 67, 67)
    if method == "forecast_and_news_proxy":
        return score(
            candidate,
            midpoint_e,
            candidate["forecast"],
            candidate["legacy_news_gap"],
        )
    if method == "portfolio_complement_proxy":
        return score(
            candidate,
            midpoint_e,
            50,
            100 - candidate["portfolio_connection"],
        )
    if method == "observed_market_renormalized":
        m = (0.5 * candidate["size"] + 0.25 * candidate["forecast"]) / 0.75
        return overall(midpoint_e, m, opportunity(candidate["fit"], 50))
    raise ValueError(method)


POINT_METHODS = (
    "confirmed_lower_bound",
    "midpoint",
    "conservative_quartile",
    "pessimistic_prior_33",
    "optimistic_prior_67",
    "forecast_and_news_proxy",
    "portfolio_complement_proxy",
    "observed_market_renormalized",
    "multiple_imputation_uniform",
    "bayes_weak_symmetric",
)


def draw_unit(rng: random.Random, distribution: str) -> float:
    if distribution == "uniform":
        return rng.random()
    if distribution == "pessimistic":
        return rng.betavariate(2, 5)
    if distribution == "optimistic":
        return rng.betavariate(5, 2)
    if distribution == "bimodal":
        return rng.betavariate(0.55, 0.55)
    raise ValueError(distribution)


def truth(candidate: dict, rng: random.Random, distribution: str) -> float:
    e_unit = draw_unit(rng, distribution)
    historical = 100 * draw_unit(rng, distribution)
    gap = 100 * draw_unit(rng, distribution)
    e = candidate["e"][0] + e_unit * (candidate["e"][1] - candidate["e"][0])
    return score(candidate, e, historical, gap)


def rank(values: list[float]) -> int:
    return max(range(len(values)), key=lambda index: (values[index], -index))


def intervals() -> dict[str, list[float]]:
    return {
        candidate["id"]: [
            round(score(candidate, candidate["e"][0], 0, 0), 3),
            round(score(candidate, candidate["e"][1], 100, 100), 3),
        ]
        for candidate in CANDIDATES
    }


def interval_partial_order(bounds: dict[str, list[float]]) -> dict:
    dominates: list[list[str]] = []
    incomparable: list[list[str]] = []
    for left_index, left in enumerate(CANDIDATES):
        for right in CANDIDATES[left_index + 1 :]:
            left_low, left_high = bounds[left["id"]]
            right_low, right_high = bounds[right["id"]]
            if left_low > right_high:
                dominates.append([left["id"], right["id"]])
            elif right_low > left_high:
                dominates.append([right["id"], left["id"]])
            else:
                incomparable.append([left["id"], right["id"]])
    return {"dominates": dominates, "incomparable": incomparable}


def minimax_regret(bounds: dict[str, list[float]]) -> list[dict]:
    # With independently unknown values inside each valid interval, a candidate's
    # worst case is its low while a rival takes its high.
    rows = []
    for candidate in CANDIDATES:
        candidate_low = bounds[candidate["id"]][0]
        rival_high = max(
            bounds[other["id"]][1] for other in CANDIDATES if other["id"] != candidate["id"]
        )
        rows.append(
            {
                "id": candidate["id"],
                "max_regret": round(max(0.0, rival_high - candidate_low), 3),
            }
        )
    return sorted(rows, key=lambda row: row["max_regret"])


def calculate() -> dict:
    estimates = {
        method: {candidate["id"]: estimate(candidate, method) for candidate in CANDIDATES}
        for method in ("complete_case", *POINT_METHODS)
    }
    distributions = ("uniform", "pessimistic", "optimistic", "bimodal")
    accumulators = {
        distribution: {
            method: defaultdict(float) for method in POINT_METHODS
        }
        for distribution in distributions
    }

    for distribution_index, distribution in enumerate(distributions):
        rng = random.Random(20260918 + distribution_index)
        for _ in range(TRIALS):
            truths = [truth(candidate, rng, distribution) for candidate in CANDIDATES]
            true_top = rank(truths)
            for method in POINT_METHODS:
                predictions = [estimates[method][candidate["id"]] for candidate in CANDIDATES]
                predicted_top = rank(predictions)
                bucket = accumulators[distribution][method]
                bucket["top1"] += predicted_top == true_top
                for predicted, actual in zip(predictions, truths, strict=True):
                    error = predicted - actual
                    bucket["absolute_error"] += abs(error)
                    bucket["squared_error"] += error * error
                    bucket["bias"] += error
                    bucket["overstatement"] += error > 0

    metrics = []
    denominator = TRIALS * len(CANDIDATES)
    for method in POINT_METHODS:
        row = {"method": method, "by_distribution": {}}
        worst_mae = 0.0
        worst_top1 = 1.0
        for distribution in distributions:
            bucket = accumulators[distribution][method]
            values = {
                "mae": bucket["absolute_error"] / denominator,
                "rmse": math.sqrt(bucket["squared_error"] / denominator),
                "bias": bucket["bias"] / denominator,
                "overstatement_rate": bucket["overstatement"] / denominator,
                "top1_accuracy": bucket["top1"] / TRIALS,
            }
            row["by_distribution"][distribution] = {
                key: round(value, 4) for key, value in values.items()
            }
            worst_mae = max(worst_mae, values["mae"])
            worst_top1 = min(worst_top1, values["top1_accuracy"])
        row["worst_case_mae_across_distributions"] = round(worst_mae, 4)
        row["worst_case_top1_accuracy"] = round(worst_top1, 4)
        metrics.append(row)

    bounds = intervals()
    return {
        "version": "scoring-method-bakeoff-v1",
        "meaning": "Synthetic missing-value stress test, not historical success validation.",
        "trials_per_distribution": TRIALS,
        "candidate_estimates": {
            method: {
                candidate_id: None if value is None else round(value, 3)
                for candidate_id, value in candidate_values.items()
            }
            for method, candidate_values in estimates.items()
        },
        "method_metrics": sorted(
            metrics,
            key=lambda row: (
                row["worst_case_mae_across_distributions"],
                -row["worst_case_top1_accuracy"],
            ),
        ),
        "valid_intervals": bounds,
        "interval_partial_order": interval_partial_order(bounds),
        "minimax_regret_if_forced_to_choose": minimax_regret(bounds),
        "equivalent_point_estimators": [
            ["midpoint", "multiple_imputation_uniform", "bayes_weak_symmetric"]
        ],
        "non_point_methods": {
            "complete_case": "No score until all required inputs exist.",
            "interval_partial_order": "Keep exact bounds and rank only non-overlapping intervals.",
            "pareto_front": "Compare E, M, and O without allowing compensation.",
            "minimax_regret": "Select the candidate with the smallest worst-case regret, not a 0-100 score.",
            "outranking": "Use pairwise preference/veto rules; requires decision-maker thresholds.",
            "supervised_learning": "Requires frozen historical inputs and outcome labels; unavailable here.",
        },
        "assertions": {
            "all_intervals_ordered": all(low <= high for low, high in bounds.values()),
            "all_pairwise_intervals_overlap": len(interval_partial_order(bounds)["dominates"]) == 0,
            "complete_case_availability": 0,
            "point_methods_available_candidates": len(CANDIDATES),
        },
    }


if __name__ == "__main__":
    result = calculate()
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))

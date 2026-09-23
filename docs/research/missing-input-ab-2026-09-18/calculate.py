"""Compare missing historical-growth and competitor-gap policies offline.

This is an arithmetic stress test, not a success-prediction backtest.
"""

from __future__ import annotations

import itertools
import json
import random
from pathlib import Path

OUT = Path(__file__).with_name("results.json")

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

H_POLICIES = ("zero", "forecast_copy", "neutral_50", "observed_renormalized", "interval")
G_POLICIES = ("zero", "neutral_50", "legacy_news_proxy", "portfolio_complement", "interval")


def market(size: float, historical: float, forecast: float) -> float:
    return 0.5 * size + 0.25 * historical + 0.25 * forecast


def opportunity(fit: float, gap: float) -> float:
    return fit * gap / 100


def overall(e: float, m: float, o: float) -> float:
    return (e + m + o) / 3


def h_value(candidate: dict, policy: str) -> float:
    if policy == "zero":
        return 0.0
    if policy == "forecast_copy":
        return candidate["forecast"]
    if policy == "neutral_50":
        return 50.0
    raise ValueError(policy)


def g_value(candidate: dict, policy: str) -> float:
    if policy == "zero":
        return 0.0
    if policy == "neutral_50":
        return 50.0
    if policy == "legacy_news_proxy":
        return candidate["legacy_news_gap"]
    if policy == "portfolio_complement":
        return 100 - candidate["portfolio_connection"]
    raise ValueError(policy)


def predicted(candidate: dict, h_policy: str, g_policy: str) -> float:
    e = sum(candidate["e"]) / 2
    if h_policy == "observed_renormalized":
        m = (0.5 * candidate["size"] + 0.25 * candidate["forecast"]) / 0.75
    else:
        m = market(candidate["size"], h_value(candidate, h_policy), candidate["forecast"])
    return overall(e, m, opportunity(candidate["fit"], g_value(candidate, g_policy)))


def envelope(candidate: dict) -> tuple[float, float]:
    market_bounds = (
        market(candidate["size"], 0, candidate["forecast"]),
        market(candidate["size"], 100, candidate["forecast"]),
    )
    opportunity_bounds = (0.0, candidate["fit"])
    return (
        overall(candidate["e"][0], market_bounds[0], opportunity_bounds[0]),
        overall(candidate["e"][1], market_bounds[1], opportunity_bounds[1]),
    )


def deletion_inflation_count(replacement: float) -> int:
    return sum(replacement > observed for observed in range(0, 101, 5))


def rank(values: list[float]) -> tuple[int, ...]:
    return tuple(sorted(range(len(values)), key=lambda i: (-values[i], i)))


def calculate() -> dict:
    point_h = H_POLICIES[:-1]
    point_g = G_POLICIES[:-1]
    actual = []
    for hp, gp in itertools.product(point_h, point_g):
        values = [predicted(c, hp, gp) for c in CANDIDATES]
        actual.append(
            {
                "historical_policy": hp,
                "gap_policy": gp,
                "scores": {c["id"]: round(v, 3) for c, v in zip(CANDIDATES, values, strict=True)},
                "ranking": [CANDIDATES[i]["id"] for i in rank(values)],
            }
        )

    # Uniform synthetic truth is a stress grid, not an empirical prior.
    grid = range(0, 101, 5)
    errors = {(hp, gp): [] for hp, gp in itertools.product(point_h, point_g)}
    signed = {(hp, gp): [] for hp, gp in itertools.product(point_h, point_g)}
    for candidate, true_h, true_g in itertools.product(CANDIDATES, grid, grid):
        true = overall(
            sum(candidate["e"]) / 2,
            market(candidate["size"], true_h, candidate["forecast"]),
            opportunity(candidate["fit"], true_g),
        )
        for hp, gp in errors:
            estimate = predicted(candidate, hp, gp)
            errors[(hp, gp)].append(abs(estimate - true))
            signed[(hp, gp)].append(estimate - true)

    rng = random.Random(20260918)
    top1 = {(hp, gp): 0 for hp, gp in errors}
    trials = 20_000
    for _ in range(trials):
        truths = []
        for candidate in CANDIDATES:
            true_h = rng.uniform(0, 100)
            true_g = rng.uniform(0, 100)
            truths.append(
                overall(
                    sum(candidate["e"]) / 2,
                    market(candidate["size"], true_h, candidate["forecast"]),
                    opportunity(candidate["fit"], true_g),
                )
            )
        true_top = rank(truths)[0]
        for hp, gp in top1:
            estimates = [predicted(c, hp, gp) for c in CANDIDATES]
            top1[(hp, gp)] += rank(estimates)[0] == true_top

    metrics = []
    for hp, gp in errors:
        values = errors[(hp, gp)]
        metrics.append(
            {
                "historical_policy": hp,
                "gap_policy": gp,
                "mae": round(sum(values) / len(values), 3),
                "max_error": round(max(values), 3),
                "signed_bias": round(sum(signed[(hp, gp)]) / len(values), 3),
                "synthetic_top1_accuracy": round(top1[(hp, gp)] / trials, 4),
            }
        )

    interval_coverage = 0
    interval_cases = 0
    for candidate, true_h, true_g in itertools.product(CANDIDATES, grid, grid):
        truth = overall(
            sum(candidate["e"]) / 2,
            market(candidate["size"], true_h, candidate["forecast"]),
            opportunity(candidate["fit"], true_g),
        )
        low, high = envelope(candidate)
        interval_coverage += low <= truth <= high
        interval_cases += 1

    return {
        "version": "missing-input-ab-v1",
        "meaning": "Arithmetic missing-data stress test; not a historical outcome validation.",
        "policies": {"historical_growth": H_POLICIES, "competitor_gap": G_POLICIES},
        "actual_candidate_point_arms": actual,
        "actual_candidate_intervals": {
            c["id"]: [round(x, 3) for x in envelope(c)] for c in CANDIDATES
        },
        "synthetic_grid_metrics": sorted(metrics, key=lambda row: (row["mae"], -row["synthetic_top1_accuracy"])),
        "interval_verification": {
            "cases": interval_cases,
            "coverage": interval_coverage / interval_cases,
            "deleting_observed_value_can_increase_lower_bound": False,
        },
        "deletion_inflation_cases_per_21_observed_values": {
            "zero": deletion_inflation_count(0),
            "neutral_50": deletion_inflation_count(50),
            "forecast_or_proxy_x": "depends on x; equals count(observed < x)",
            "observed_renormalized": "can rise when a below-average criterion disappears",
        },
        "not_verified": [
            "historical commercial outcomes",
            "empirical distribution of missing H or G",
            "LG decision-maker preferences",
            "validity of news or portfolio values as product-gap proxies",
        ],
    }


if __name__ == "__main__":
    result = calculate()
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))

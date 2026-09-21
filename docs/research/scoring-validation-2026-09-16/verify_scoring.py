"""Offline scoring-design audit; never fetches data or changes application scores.

Run from repository root with Python 3.12+. JSON output is a derived audit artifact.
Input scores are frozen observations, not fresh independent judgments or outcomes.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
from collections import Counter
from pathlib import Path

AXES = ("Pain", "Attention", "Product", "Technology", "Commitment")
LEGACY = (.4, .2, .15, .15, .1)
EQUAL = (.2,) * 5
ROOT = Path(__file__).resolve().parents[3]
DEFAULT_INPUT = ROOT / "data/research/seed-scoring/20260917/assessment.json"
POSITION_INPUT = ROOT / "data/research/competitive-positioning/positioning-coordinates-20260915.json"


def bounds(values, weights):
    """Possible-value envelope, NOT a confidence interval or imputed point score."""
    assert len(values) == len(weights)
    assert math.isclose(sum(weights), 1)
    assert all(math.isfinite(w) and w >= 0 for w in weights)
    assert all(v is None or (math.isfinite(v) and 0 <= v <= 100) for v in values)
    low = sum(v * w for v, w in zip(values, weights, strict=True) if v is not None)
    missing = sum(w for v, w in zip(values, weights, strict=True) if v is None)
    return low, low + 100 * missing


def renormalized(values, weights):
    if values[0] is None:
        return None
    denominator = sum(w for v, w in zip(values, weights, strict=True) if v is not None)
    return bounds(values, weights)[0] / denominator


def relative_gap(lg, competitors):
    assert len(competitors) == 4
    if lg is None or any(v is None for v in competitors):
        return None
    assert all(math.isfinite(v) and v >= 0 for v in (lg, *competitors))
    average = sum(competitors) / 4
    return None if average == 0 else 100 * max(0, 1 - lg / average)


def opportunity(fit, gap):
    assert 0 <= fit <= 100 and 0 <= gap <= 100
    return fit * gap / 100


def rank_interval(values, index):
    value = values[index]
    return (
        1 + sum(v > value + 1e-8 for v in values),
        sum(v >= value - 1e-8 for v in values),
    )


def verify_properties():
    checks = 0
    for fit, gap in itertools.product(range(101), repeat=2):
        result = opportunity(fit, gap)
        assert 0 <= result <= min(fit, gap)
        assert result <= opportunity(min(100, fit + 1), gap)
        assert result <= opportunity(fit, min(100, gap + 1))
        checks += 1
    assert bounds([100, None, None, None, None], LEGACY) == (40, 100)
    assert bounds([100, None, None, None, None], EQUAL) == (20, 100)
    assert renormalized([100, None, None, None, None], LEGACY) == 100
    assert relative_gap(0, (0, 0, 0, 0)) is None
    assert relative_gap(1, (0, 0, 0, 0)) is None
    assert relative_gap(0, (1, None, 0, 0)) is None
    assert relative_gap(0, (1, 0, 0, 0)) == 100
    assert relative_gap(1, (1, 1, 1, 1)) == 0
    # Product vs the previously proposed floor: no unexplained half-Fit survives G=0.
    assert opportunity(90, 0) == 0
    assert opportunity(20, 100) == 20
    # Bounds widen when data are removed; a missing-value upper bound is not a rank score.
    for values in itertools.product((0, 50, 100), repeat=5):
        for weights in (LEGACY, EQUAL):
            before = bounds(values, weights)
            for i in range(5):
                removed = list(values)
                removed[i] = None
                after = bounds(removed, weights)
                assert after[0] <= before[0] + 1e-8
                assert after[1] >= before[1] - 1e-8
                checks += 1
    return checks


def audit(path):
    raw = path.read_bytes()
    source = json.loads(raw)
    rows = source["results"]
    values = [[row["axes"][a]["score_value"] for a in AXES] for row in rows]
    eligible = [i for i, row in enumerate(rows) if row["overall_score"] is not None]
    failures = []
    deletions = []
    details = []
    for i, (row, v) in enumerate(zip(rows, values, strict=True)):
        current = renormalized(v, LEGACY)
        if i in eligible and abs(current - row["overall_score"]) > .011:
            failures.append(row["id"])
        for j in range(1, 5):
            if current is None or v[j] is None:
                continue
            removed = v.copy()
            removed[j] = None
            after = renormalized(removed, LEGACY)
            if after > current + 1e-8:
                deletions.append({"id": row["id"], "removed_axis": AXES[j],
                                  "before": round(current, 4), "after": round(after, 4)})
        details.append({
            "id": row["id"], "axis_values": dict(zip(AXES, v, strict=True)),
            "legacy_published": row["overall_score"],
            "legacy_bounds": [round(x, 4) for x in bounds(v, LEGACY)],
            "equal_bounds": [round(x, 4) for x in bounds(v, EQUAL)],
            "equal_point": sum(v) / 5 if all(x is not None for x in v) else None,
        })
    assert not failures, failures
    # Deliberately audit the OLD partial-score method. These are not proposed new ranks.
    rank_ranges = [[len(eligible), 1] for _ in eligible]
    weight_count = 0
    leadership = Counter()
    for ints in itertools.product(range(1, 13), repeat=4):
        last = 20 - sum(ints)
        if not 1 <= last <= 12:
            continue
        weights = tuple(v / 20 for v in (*ints, last))
        scores = [renormalized(values[i], weights) for i in eligible]
        for j, index in enumerate(eligible):
            lo, hi = rank_interval(scores, j)
            rank_ranges[j][0] = min(rank_ranges[j][0], lo)
            rank_ranges[j][1] = max(rank_ranges[j][1], hi)
            if lo == 1:
                leadership[rows[index]["id"]] += 1
        weight_count += 1
    for j, index in enumerate(eligible):
        details[index]["old_method_weight_rank_range"] = rank_ranges[j]
    pos_raw = POSITION_INPUT.read_bytes()
    pos = json.loads(pos_raw)
    return {
        "purpose": "Observed-data audit + synthetic arithmetic verification; NOT a historical success backtest",
        "source": {"path": str(path.relative_to(ROOT)), "sha256": hashlib.sha256(raw).hexdigest(),
                   "generated_utc": source["generated_utc"], "formula_version": source["formula_version"]},
        "counts": {"candidates": len(rows), "published_partial_or_full_scores": len(eligible),
                   "complete_five_axes": sum(all(x is not None for x in v) for v in values),
                   "missing_slots": sum(x is None for v in values for x in v),
                   "axis_observed": {a: sum(v[j] is not None for v in values) for j, a in enumerate(AXES)}},
        "current_formula_replay_matches": len(eligible),
        "rank_sensitivity": {"method": "old missing-axis renormalization; fixed observed scores",
                             "grid": "five weights 5..60% by 5%, sum 100%; diagnostic envelope, not preference prior",
                             "weight_vectors": weight_count, "tie_rule": "best/worst rank span; no ID tie-break",
                             "first_place_counts_including_ties": dict(leadership)},
        "deletion_inflation_cases": deletions,
        "positioning": {"source": str(POSITION_INPUT.relative_to(ROOT)),
                        "sha256": hashlib.sha256(pos_raw).hexdigest(), "generated_utc": pos["generated_utc"],
                        "basis": pos["basis"], "basis_weight": pos["basis_weight"],
                        "statuses": dict(Counter(r["status"] for r in pos["rows"])),
                        "rows": len(pos["rows"])},
        "verification": {"property_cases": verify_properties(), "all_passed": True},
        "not_verified": ["market/Fit data calibration", "two independent assessor agreement",
                         "historical performance", "optimal weights", "LG strategic preference"],
        "candidates": details,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = audit(args.input.resolve())
    encoded = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        # Exclusive creation keeps previous audit outputs immutable.
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(encoded)
    print(encoded, end="")

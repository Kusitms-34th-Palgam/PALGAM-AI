"""Deterministic public-evidence pilot; no network, production writes or imputations."""

from __future__ import annotations

import hashlib
import itertools
import json
import math
from pathlib import Path

INPUT = Path(__file__).with_name("pilot-inputs.json")


def interval(values, weights):
    if len(values) != len(weights) or not math.isclose(sum(weights), 1):
        raise ValueError("Invalid fixed weights")
    if any(not math.isfinite(w) or w < 0 for w in weights):
        raise ValueError("Invalid weight")
    if any(v is not None and (not math.isfinite(v) or not 0 <= v <= 100) for v in values):
        raise ValueError("Score outside 0..100")
    lo = sum(v * w for v, w in zip(values, weights, strict=True) if v is not None)
    hi = lo + 100 * sum(w for v, w in zip(values, weights, strict=True) if v is None)
    return lo, hi


def average(ranges):
    return tuple(sum(r[i] for r in ranges) / len(ranges) for i in (0, 1))


def multiply(fit, gap):
    return fit[0] * gap[0] / 100, fit[1] * gap[1] / 100


def show(bounds):
    return [round(x, 4) for x in bounds]


def verify():
    count = 0
    for values in itertools.product((0, 25, 50, 75, 100), repeat=3):
        for weights in ((1 / 3,) * 3, (.5, .25, .25)):
            base = interval(values, weights)
            for index in range(3):
                removed = list(values)
                removed[index] = None
                after = interval(removed, weights)
                assert after[0] <= base[0] + 1e-9
                assert after[1] >= base[1] - 1e-9
                count += 1
    for f, g in itertools.product(range(101), repeat=2):
        v = multiply((f, f), (g, g))[0]
        assert 0 <= v <= min(f, g)
        assert v <= multiply((min(f + 1, 100),) * 2, (g, g))[0]
        assert v <= multiply((f, f), (min(g + 1, 100),) * 2)[0]
        count += 1
    assert interval((None,) * 3, (1 / 3,) * 3) == (0, 100)
    assert show(interval((25, 25, None), (1 / 3,) * 3)) == [16.6667, 50.0]
    assert multiply((50, 75), (0, 0)) == (0, 0)
    for bad in (-1, 101, float("nan"), float("inf")):
        try:
            interval((bad,), (1,))
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid score accepted")
    return count


def calculate():
    raw = INPUT.read_bytes()
    data = json.loads(raw)
    rows = []
    for candidate in data["candidates"]:
        for group in ("E", "F"):
            for criterion in candidate[group].values():
                assert criterion["sources"] and criterion["reason"]
                assert all(s in data["sources"] for s in criterion["sources"])
        e = interval([v["value"] for v in candidate["E"].values()], (1 / 3,) * 3)
        f = interval([v["value"] for v in candidate["F"].values()], (1 / 3,) * 3)
        m = interval([candidate["M"][k] for k in
                      ("size", "historical_growth", "forecast_growth")], (.5, .25, .25))
        g = interval([candidate["G"]["value"]], (1,))
        o = multiply(f, g)
        r = average((e, m, o))
        rows.append({"id": candidate["id"], "E": show(e), "F": show(f),
                     "M": show(m), "G": show(g), "O": show(o), "R": show(r),
                     "overall_point": None, "rank": None,
                     "status": "INCOMPLETE_SINGLE_ASSESSOR", "risk": candidate["risk"],
                     "simulation_only_M50_G75": show(average((e, (50, 50), multiply(f, (75, 75))))),
                     "overall_effect_G_plus10": round(f[0] / 30, 4)})
    # Diagnose weight dependence on the SAME invented M/G scenario, not actual opportunity ranks.
    vectors = [tuple(x / 10 for x in ints)
               for ints in itertools.product(range(2, 7), repeat=3) if sum(ints) == 10]
    outcomes = {}
    for row in rows:
        e, f = row["E"], row["F"][0]
        bounds = [(w[0] * e[0] + w[1] * 50 + w[2] * f * .75,
                   w[0] * e[1] + w[1] * 50 + w[2] * f * .75) for w in vectors]
        outcomes[row["id"]] = show((min(b[0] for b in bounds), max(b[1] for b in bounds)))
    return {"version": data["version"], "input_sha256": hashlib.sha256(raw).hexdigest(),
            "meaning": ("Ranges are missing-input envelopes conditional on one assessor's grades, "
                        "NOT confidence intervals."),
            "verification": {"grid_cases_passed": verify(), "all_passed": True},
            "candidates": rows,
            "simulation_weight_sensitivity": {"M": 50, "G": 75,
                                              "weight_grid": "E/M/O each20..60%, step10%, sum100%",
                                              "vectors": len(vectors), "score_envelopes": outcomes},
            "not_verified": ["independent recoding", "complete market or LG gap observations",
                             "historical prediction", "LG strategic weights", "commercial viability"]}


if __name__ == "__main__":
    print(json.dumps(calculate(), ensure_ascii=False, indent=2))

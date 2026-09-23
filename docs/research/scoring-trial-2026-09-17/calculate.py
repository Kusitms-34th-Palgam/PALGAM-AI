"""Replay stored scores and isolate claim-audit effects without production writes."""

from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
RUN = ROOT / "data/research/seed-scoring/20260917"


def read(path):
    return json.loads(path.read_text())


def module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def calculate():
    scorer_path = ROOT / "scripts/score_seeds_5axis.py"
    scorer = module(scorer_path, "seed_scorer")
    audit_path = ROOT / "docs/research/scoring-validation-2026-09-16/verify_scoring.py"
    audit = module(audit_path, "prior_audit")
    inputs = read(HERE / "inputs.json")
    accepted = read(RUN / "judgments.json")["accepted"]
    original_bytes = (RUN / "judgments.json").read_bytes()
    assessment = read(RUN / "assessment.json")
    edited = copy.deepcopy(accepted)
    changes = []
    for correction in inputs["corrections"]:
        matches = [j for j in edited if all(
            j[key] == correction[key] for key in ("entity", "axis", "source_group")
        )]
        assert len(matches) == 1, correction
        judgment = matches[0]
        before = copy.deepcopy(judgment)
        if correction["action"] == "exclude":
            edited.remove(judgment)
        else:
            judgment.update(correction["fields"])
        changes.append({
            "entity": correction["entity"], "axis": correction["axis"],
            "action": correction["action"], "reason": correction["reason"],
            "evidence_file": before["evidence"], "url": before["url"],
            "before": {k: before[k] for k in ("source_role", "independence", "first_hand")},
            "after_updates": correction.get("fields"),
        })

    def score(entity, judgments):
        axes = {}
        for axis in scorer.AXES:
            support = [j for j in judgments if j["entity"] == entity and j["axis"] == axis
                       and j["stance"] == "support"]
            counter = [j for j in judgments if j["entity"] == entity and j["axis"] == axis
                       and j["stance"] == "counter"]
            assessed = scorer.axis_assessment(support, counter)
            axes[axis] = {"score_value": scorer.axis_value(assessed, support, counter),
                          "status": assessed["status"]}
        overall, coverage = scorer.priority_score(axes)
        # priority_score reports zero when Pain fails. Preserve actual observation coverage separately.
        observed = sum(scorer.AXIS_WEIGHTS[a] for a in scorer.AXES if axes[a]["score_value"] is not None)
        return {"overall": overall, "legacy_coverage": coverage, "observed_weight": round(observed, 2),
                "axes": axes}

    for row in assessment["results"]:
        if row["overall_score"] is not None:
            assert score(row["id"], accepted)["overall"] == row["overall_score"]
    stored = {r["id"]: r for r in assessment["results"]}
    results = []
    for candidate in inputs["candidates"]:
        assert candidate["solution_validation"] in (0, 25, 50, 75, 100)
        assert all(s in inputs["sources"] for s in candidate["sources"])
        before, after = score(candidate["id"], accepted), score(candidate["id"], edited)
        assert before["overall"] == stored[candidate["id"]]["overall_score"]
        values = [after["axes"][a]["score_value"] for a in scorer.AXES]
        low, high = audit.bounds(values, audit.LEGACY)
        results.append({**candidate, "original": before, "claim_corrected_old_formula": after,
                        "fixed_weight_envelope": [round(low, 2), round(high, 2)],
                        "pain_burden_score": None, "business_overall": None,
                        "envelope_note": "Arithmetic missing-value bounds, not confidence or ranking."})
    indexed = {r["id"]: r for r in results}
    assert indexed["neakasa-vacuum-steamer"]["claim_corrected_old_formula"]["overall"] == 54.76
    assert indexed["breville-oracle"]["claim_corrected_old_formula"]["overall"] == 33.33
    assert indexed["veilexor-bucket-washer"]["claim_corrected_old_formula"]["observed_weight"] == .4
    for entity in ("roborock-saros-z70", "switchbot-curtain"):
        assert indexed[entity]["claim_corrected_old_formula"]["overall"] is None
    assert any(j["entity"] == "roborock-saros-z70" and j["axis"] == "Technology"
               and j["stance"] == "counter" for j in edited)
    # All-candidate replay/sensitivity, with unmodified original observations.
    all_audit = audit.audit(RUN / "assessment.json")
    assert (RUN / "judgments.json").read_bytes() == original_bytes
    paths = [HERE / "inputs.json", Path(__file__), scorer_path, audit_path,
             RUN / "assessment.json", RUN / "judgments.json"]
    paths += [RUN / change["evidence_file"] for change in changes]
    return {
        "version": inputs["version"], "as_of": inputs["as_of"],
        "notes": ["Single-assessor controlled input correction; not a complete re-audit of all evidence.",
                  "New web evidence is used only for the separate solution assessment and decisions.",
                  "No production scores, specs, database, or previous research artifacts changed.",
                  "Snapshot directory date differs from internal generated_utc; not new longitudinal evidence."],
        "sha256": {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
        "changes": changes, "candidates": results, "original_all_candidate_audit": all_audit,
        "verification": {"original_score_replay": 14, "correction_records": len(changes),
                         "original_judgments_unchanged": True, "arithmetic_assertions": "passed"},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = calculate()
    encoded = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(encoded)
    for row in result["candidates"]:
        print(row["id"], row["original"]["overall"], "->",
              row["claim_corrected_old_formula"]["overall"],
              "V=", row["solution_validation"], row["decision"])
    print(json.dumps(result["original_all_candidate_audit"]["counts"], ensure_ascii=False))

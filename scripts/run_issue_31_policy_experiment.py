"""Run immutable Issue #31 A/B adjudication policies and compare their reports."""

from __future__ import annotations

import argparse
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

POLICIES = ("strict-v2", "context-v1", "fallback-v1", "context-fallback-v1", "counter-zero-v1")
REPO_ROOT = Path(__file__).resolve().parents[1]


def _run(args: argparse.Namespace, policy: str) -> Path:
    output = args.output_root / policy
    if output.exists():
        raise FileExistsError(f"policy output already exists: {output}")
    command = [
        "uv",
        "run",
        "python",
        "scripts/run_issue_31_openrouter_batch.py",
        "--mode",
        "create",
        "--source-run",
        str(args.source_run),
        "--output-run",
        str(output),
        "--candidate-manifest",
        str(args.candidate_manifest),
        "--provider",
        args.provider,
        "--model",
        args.model,
        "--run-version",
        f"{args.run_version_prefix}-{policy}",
        "--policy",
        policy,
        "--workers",
        str(args.workers),
    ]
    subprocess.run(command, cwd=REPO_ROOT, check=True)
    return output / "issue-31-customer-evidence-immutable.json"


def _metrics(report: dict) -> dict:
    seeds = report["seeds"]
    axes = report["summary"]
    return {
        "contexts": axes["bounded_contexts"],
        "accepted_judgments": axes["accepted_judgments"],
        "per_axis_assessed_candidate_counts": {
            axis: sum(seed["axes"][axis]["score"] is not None for seed in seeds)
            for axis in ("Pain", "Attention", "Product", "Technology", "Commitment")
        },
        "complete_e5_count": sum(seed["customer_evidence_score"]["score"] is not None for seed in seeds),
        "candidate_e5_values": {seed["candidate_id"]: seed["customer_evidence_score"]["score"] for seed in seeds},
        "independent_source_group_counts": {
            seed["candidate_id"]: sum(len(seed["axes"][axis]["independent_source_groups"]) for axis in seed["axes"])
            for seed in seeds
        },
        "fallback_count": axes["fallback_count"],
        "normalized_field_count": axes["normalized_field_count"],
        "semantic_rejection_count": axes["semantic_rejection_count"],
        "validation_rejection_count": axes["validation_rejection_count"],
        "precision_guard_regression": "not_evaluated: provide a fixed precision fixture before policy selection",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-run", required=True, type=Path)
    parser.add_argument("--candidate-manifest", required=True, type=Path)
    parser.add_argument("--provider", required=True, choices=("openrouter", "opencodex"))
    parser.add_argument("--model", required=True)
    parser.add_argument("--run-version-prefix", required=True)
    parser.add_argument("--output-root", required=True, type=Path)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--parallel", type=int, default=1)
    args = parser.parse_args()
    if args.output_root.exists():
        raise FileExistsError("output root must initially be absent")
    args.output_root.mkdir(parents=True)
    with ThreadPoolExecutor(max_workers=max(1, args.parallel)) as executor:
        reports = list(executor.map(lambda policy: _run(args, policy), POLICIES))
    comparison = {"schema": "palgam_ai.issue_31_policy_experiment.v1", "policies": {}}
    for policy, path in zip(POLICIES, reports, strict=True):
        comparison["policies"][policy] = _metrics(json.loads(path.read_text(encoding="utf-8")))
    json_path = args.output_root / "comparison.json"
    markdown_path = args.output_root / "comparison.md"
    json_path.write_text(json.dumps(comparison, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown_path.write_text(
        "# Issue #31 정책 A/B 비교\n\n```json\n" + json.dumps(comparison, ensure_ascii=False, indent=2) + "\n```\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

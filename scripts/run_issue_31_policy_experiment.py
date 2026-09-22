"""Run immutable Issue #31 A/B adjudication policies and compare their reports."""

from __future__ import annotations

import argparse
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from palgam_ai.application.analysis.adjudicate_stored_evidence import evaluate_policy_fixture_cases

POLICIES = ("strict-v2", "context-v1", "fallback-v1", "context-fallback-v1", "counter-zero-v1")
REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_FIXTURE = REPO_ROOT / "tests/fixtures/e5_policy_precision_cases.json"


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


def _precision_metrics(policy: str, fixture_path: Path) -> dict:
    payload = json.loads(fixture_path.read_text(encoding="utf-8"))
    return evaluate_policy_fixture_cases(payload["cases"], policy)


def _metrics(report: dict, policy: str, fixture_path: Path) -> dict:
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
        "precision_fixture": _precision_metrics(policy, fixture_path),
        "eligible_for_selection": _precision_metrics(policy, fixture_path)["eligible_for_selection"],
    }


def _write_comparison(output_root: Path, fixture_path: Path, *, suffix: str = "") -> dict:
    comparison = {"schema": "palgam_ai.issue_31_policy_experiment.v2", "policies": {}}
    for policy in POLICIES:
        report_path = output_root / policy / "issue-31-customer-evidence-immutable.json"
        if not report_path.is_file():
            raise FileNotFoundError(f"missing policy report: {report_path}")
        report = json.loads(report_path.read_text(encoding="utf-8"))
        comparison["policies"][policy] = _metrics(report, policy, fixture_path)
    json_path = output_root / f"comparison{suffix}.json"
    markdown_path = output_root / f"comparison{suffix}.md"
    json_path.write_text(json.dumps(comparison, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown_path.write_text(
        "# Issue #31 정책 A/B 비교\n\n```json\n" + json.dumps(comparison, ensure_ascii=False, indent=2) + "\n```\n",
        encoding="utf-8",
    )
    return comparison


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-run", type=Path)
    parser.add_argument("--candidate-manifest", type=Path)
    parser.add_argument("--provider", choices=("openrouter", "opencodex"))
    parser.add_argument("--model")
    parser.add_argument("--run-version-prefix")
    parser.add_argument("--output-root", type=Path)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--parallel", type=int, default=1)
    parser.add_argument("--fixture", type=Path, default=DEFAULT_FIXTURE)
    parser.add_argument("--evaluate-existing", type=Path)
    args = parser.parse_args()
    if args.evaluate_existing:
        comparison = _write_comparison(args.evaluate_existing, args.fixture, suffix="-v2")
        return 0 if any(item["eligible_for_selection"] for item in comparison["policies"].values()) else 1
    required = ("source_run", "candidate_manifest", "provider", "model", "run_version_prefix", "output_root")
    missing = [name.replace("_", "-") for name in required if getattr(args, name) is None]
    if missing:
        parser.error("required unless --evaluate-existing: " + ", ".join(missing))
    if args.output_root.exists():
        raise FileExistsError("output root must initially be absent")
    args.output_root.mkdir(parents=True)
    with ThreadPoolExecutor(max_workers=max(1, args.parallel)) as executor:
        reports = list(executor.map(lambda policy: _run(args, policy), POLICIES))
    del reports
    comparison = _write_comparison(args.output_root, args.fixture)
    return 0 if any(item["eligible_for_selection"] for item in comparison["policies"].values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())

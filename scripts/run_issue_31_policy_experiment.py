"""Run paired Issue #31 policy replays from one immutable Luna proposal capture."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from typing import Any

from run_issue_31_openrouter_batch import METADATA_NAME, prepare_run

from palgam_ai.application.analysis.adjudicate_stored_evidence import (
    build_issue_31_report,
    capture_paired_proposals,
    evaluate_policy_fixture_cases,
    neutral_proposal_prompt,
    replay_paired_proposals,
    write_issue_31_artifacts,
)
from palgam_ai.infrastructure.analysis.openrouter import (
    DEFAULT_OPENCODEX_MODEL,
    OPENCODEX_CHAT_COMPLETIONS_URL,
    configured_opencodex_model,
    configured_openrouter_model,
)

POLICIES = (
    "strict-v2",
    "context-v1",
    "fallback-v1",
    "context-fallback-v1",
    "counter-zero-v1",
    "weak-signal-v1",
    "weak-signal-counter-zero-v1",
    "span-v2",
    "document-fallback-v2",
    "span-document-fallback-v2",
    "attention-signal-v2",
    "broad-evidence-v2",
)
REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_FIXTURE = REPO_ROOT / "tests/fixtures/e5_policy_precision_cases.json"
PROPOSALS_NAME = "paired-raw-proposals.json"
PROPOSALS_SCHEMA = "palgam_ai.issue_31_paired_proposals.v1"


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _append_only(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_text(encoding="utf-8") != json.dumps(payload, ensure_ascii=False, indent=2) + "\n":
            raise FileExistsError(f"append-only artifact differs: {path}")
        return
    temporary = path.with_name(f".{path.name}.{os.getpid()}")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def _proposal_hash(proposals: tuple[dict, ...]) -> str:
    return hashlib.sha256(_canonical(proposals).encode()).hexdigest()


def _seed_proposals(
    artifact_path: Path,
    contexts: tuple,
    *,
    provider: str,
    model_name: str,
    checkpoint_dir: Path | None = None,
) -> tuple[str, int]:
    """Validate an immutable capture and checkpoint only exactly reusable proposals."""

    artifact_bytes = artifact_path.read_bytes()
    try:
        artifact = json.loads(artifact_bytes)
    except json.JSONDecodeError as error:
        raise ValueError("seed proposal artifact is not valid JSON") from error
    if not isinstance(artifact, dict) or artifact.get("schema") != PROPOSALS_SCHEMA:
        raise ValueError("seed proposal artifact schema mismatch")
    proposals = artifact.get("proposals")
    if not isinstance(proposals, list) or artifact.get("proposal_count") != len(proposals):
        raise ValueError("seed proposal artifact count mismatch")
    if artifact.get("proposal_run_sha256") != _proposal_hash(tuple(proposals)):
        raise ValueError("seed proposal artifact hash mismatch")

    by_context: dict[str, dict] = {}
    required = {
        "context_id",
        "source_sha256",
        "prompt_sha256",
        "provider",
        "model",
        "raw_model_json",
        "transport_error_category",
    }
    for proposal in proposals:
        if not isinstance(proposal, dict) or not required <= set(proposal):
            raise ValueError("seed proposal record is malformed")
        if not all(
            isinstance(proposal[key], str) for key in required - {"raw_model_json", "transport_error_category"}
        ):
            raise ValueError("seed proposal record is malformed")
        if proposal["raw_model_json"] is not None and not isinstance(proposal["raw_model_json"], str):
            raise ValueError("seed proposal record is malformed")
        if proposal["transport_error_category"] is not None and not isinstance(
            proposal["transport_error_category"], str
        ):
            raise ValueError("seed proposal record is malformed")
        context_id = proposal["context_id"]
        if context_id in by_context:
            raise ValueError(f"seed proposal artifact has duplicate context ID: {context_id}")
        by_context[context_id] = proposal

    reused = 0
    for context in contexts:
        proposal = by_context.get(context.context_id)
        if proposal is None:
            continue
        prompt_sha256 = hashlib.sha256(neutral_proposal_prompt(context).encode()).hexdigest()
        identity = {
            "context_id": context.context_id,
            "source_sha256": context.document_sha256,
            "prompt_sha256": prompt_sha256,
            "provider": provider,
            "model": model_name,
        }
        if {key: proposal[key] for key in identity} != identity:
            continue
        if checkpoint_dir is not None:
            _append_only(checkpoint_dir / f"{context.context_id}.json", proposal)
        reused += 1
    return hashlib.sha256(artifact_bytes).hexdigest(), reused


def _precision(policy: str, fixture: Path) -> dict:
    return evaluate_policy_fixture_cases(json.loads(fixture.read_text(encoding="utf-8"))["cases"], policy)


def _metrics(report: dict, policy: str, fixture: Path, strict: dict | None) -> dict:
    summary = report["summary"]
    current = {
        "contexts": summary["bounded_contexts"],
        "accepted_judgments": summary["accepted_judgments"],
        "per_axis_assessed_candidate_counts": {
            axis: sum(seed["axes"][axis]["score"] is not None for seed in report["seeds"])
            for axis in ("Pain", "Attention", "Product", "Technology", "Commitment")
        },
        "complete_e5_count": sum(seed["customer_evidence_score"]["score"] is not None for seed in report["seeds"]),
        "provisional_score_count": sum(
            seed["provisional_customer_evidence_score"]["score"] is not None for seed in report["seeds"]
        ),
        "candidate_missing_axes": {
            seed["candidate_id"]: [axis for axis, value in seed["axes"].items() if value["score"] is None]
            for seed in report["seeds"]
        },
        "candidate_e5_values": {
            seed["candidate_id"]: seed["customer_evidence_score"]["score"] for seed in report["seeds"]
        },
        "candidate_provisional_e5_values": {
            seed["candidate_id"]: seed["provisional_customer_evidence_score"]["score"]
            for seed in report["seeds"]
        },
        "candidate_final_e5_values": {
            seed["candidate_id"]: seed["final_customer_evidence_score"]["score"] for seed in report["seeds"]
        },
        "candidate_coverage_adjusted_e5_values": {
            seed["candidate_id"]: seed["coverage_adjusted_customer_evidence_score"]["score"]
            for seed in report["seeds"]
        },
        "measured_axis_total": sum(
            seed["provisional_customer_evidence_score"]["assessed_axes"] for seed in report["seeds"]
        ),
        "precision_fixture": _precision(policy, fixture),
    }
    current["eligible_for_selection"] = current["precision_fixture"]["eligible_for_selection"]
    if strict is not None:
        current["deltas_vs_strict"] = {
            "accepted_judgments": current["accepted_judgments"] - strict["accepted_judgments"],
            "complete_e5_count": current["complete_e5_count"] - strict["complete_e5_count"],
            "provisional_score_count": current["provisional_score_count"] - strict["provisional_score_count"],
            "per_axis_assessed_candidate_counts": {
                axis: current["per_axis_assessed_candidate_counts"][axis]
                - strict["per_axis_assessed_candidate_counts"][axis]
                for axis in current["per_axis_assessed_candidate_counts"]
            },
        }
    return current


def _validate_output_root(mode: str, output_root: Path) -> None:
    if mode == "create":
        if output_root.exists():
            raise FileExistsError("create mode requires an absent paired output root")
    elif mode == "resume":
        if not output_root.is_dir():
            raise FileNotFoundError("resume mode requires an existing paired output root")
    else:
        raise ValueError("mode must be create or resume")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-run", required=True, type=Path)
    parser.add_argument("--candidate-manifest", required=True, type=Path)
    parser.add_argument("--output-root", required=True, type=Path)
    parser.add_argument("--mode", required=True, choices=("create", "resume", "replay-existing"))
    parser.add_argument("--proposal-artifact", type=Path)
    parser.add_argument("--seed-proposal-artifact", type=Path)
    parser.add_argument("--provider", choices=("openrouter", "opencodex"), default="openrouter")
    parser.add_argument("--model")
    parser.add_argument("--run-version", default="issue31-paired-v1")
    parser.add_argument("--env-file", type=Path, default=REPO_ROOT / ".env")
    parser.add_argument("--timeout", type=float, default=30)
    parser.add_argument("--workers", type=int, choices=range(1, 13), default=6)
    parser.add_argument("--fixture", type=Path, default=DEFAULT_FIXTURE)
    args = parser.parse_args()
    if args.mode == "replay-existing":
        if args.output_root.exists():
            raise FileExistsError("replay-existing requires an absent paired output root")
        if args.proposal_artifact is None:
            raise ValueError("replay-existing requires --proposal-artifact")
        if args.seed_proposal_artifact is not None:
            raise ValueError("replay-existing cannot seed proposals")
    elif args.mode == "resume" and args.seed_proposal_artifact is not None:
        raise ValueError("resume cannot seed proposals")
    else:
        _validate_output_root(args.mode, args.output_root)
    model_name = args.model or (
        DEFAULT_OPENCODEX_MODEL if args.provider == "opencodex" else "openrouter-default-free-fallbacks"
    )
    proposal_run = args.output_root / "proposal-run"
    prepare_mode = "create" if args.mode == "replay-existing" else args.mode
    def seed_metadata(contexts: tuple) -> dict[str, Any]:
        if args.mode == "resume":
            existing = json.loads((proposal_run / METADATA_NAME).read_text(encoding="utf-8"))
            return {
                key: existing.get(key)
                for key in ("seed_proposal_artifact_sha256", "reused_proposal_count", "newly_called_proposal_count")
            }
        if args.mode != "create" or args.seed_proposal_artifact is None:
            return {
                "seed_proposal_artifact_sha256": None,
                "reused_proposal_count": 0,
                "newly_called_proposal_count": len(contexts),
            }
        seed_sha256, reused = _seed_proposals(
            args.seed_proposal_artifact, contexts, provider=args.provider, model_name=model_name
        )
        return {
            "seed_proposal_artifact_sha256": seed_sha256,
            "reused_proposal_count": reused,
            "newly_called_proposal_count": len(contexts) - reused,
        }

    metadata, contexts = prepare_run(
        mode=prepare_mode,
        source_run=args.source_run,
        output_run=proposal_run,
        candidate_manifest=args.candidate_manifest,
        provider=args.provider,
        model=model_name,
        run_version=args.run_version,
        policy="paired-neutral-v1",
        metadata_enricher=seed_metadata,
    )
    if args.mode == "replay-existing":
        artifact = json.loads(args.proposal_artifact.read_text(encoding="utf-8"))
        proposals = tuple(artifact.get("proposals", ()))
        if artifact.get("proposal_run_sha256") != _proposal_hash(proposals):
            raise ValueError("proposal artifact hash mismatch")
        if len(proposals) != artifact.get("proposal_count"):
            raise ValueError("proposal artifact count mismatch")
        for proposal, context in zip(proposals, contexts, strict=True):
            if (
                proposal.get("context_id") != context.context_id
                or proposal.get("source_sha256") != context.document_sha256
            ):
                raise ValueError("proposal artifact source/context identity mismatch")
    else:
        if args.mode == "create" and args.seed_proposal_artifact is not None:
            _seed_proposals(
                args.seed_proposal_artifact,
                contexts,
                provider=args.provider,
                model_name=model_name,
                checkpoint_dir=proposal_run / "checkpoints",
            )
        model = (
            configured_opencodex_model(model=model_name, timeout_seconds=args.timeout)
            if args.provider == "opencodex"
            else configured_openrouter_model(
                env_file=args.env_file, timeout_seconds=args.timeout,
                **({"model": args.model, "fallback_models": ()} if args.model else {}),
            )
        )
        proposals = capture_paired_proposals(
            contexts, model, provider=args.provider, model_name=model_name,
            checkpoint_dir=proposal_run / "checkpoints", workers=args.workers,
        )
    proposal_hash = _proposal_hash(proposals)
    _append_only(
        proposal_run / PROPOSALS_NAME,
        {
            "schema": PROPOSALS_SCHEMA,
            "proposal_run_sha256": proposal_hash,
            "proposal_count": len(proposals),
            "proposals": proposals,
        },
    )
    entities = {
        item["id"]: item
        for item in json.loads((args.source_run / "entities.json").read_text(encoding="utf-8"))["entities"]
    }
    comparison = {
        "schema": "palgam_ai.issue_31_policy_experiment.v4",
        "shared_proposal_run_sha256": proposal_hash,
        "shared_proposal_count": len(proposals),
        "shared_context_count": len(contexts),
        "policies": {},
    }
    strict_metrics = None
    for policy in POLICIES:
        output = args.output_root / policy
        output.mkdir(parents=True, exist_ok=True)
        _append_only(
            output / METADATA_NAME,
            {
                **metadata,
                "schema": "palgam_ai.issue_31_paired_policy_replay.v1",
                "policy": policy,
                "shared_proposal_run_sha256": proposal_hash,
                "shared_proposal_count": len(proposals),
                "shared_context_count": len(contexts),
            },
        )
        results = replay_paired_proposals(args.source_run, contexts, entities, proposals, policy=policy)
        for result in results:
            _append_only(output / "checkpoints" / f"{result['context_id']}.json", result)
        report = build_issue_31_report(args.source_run, contexts, results, policy=policy)
        report["adjudicator"] = {
            "provider": args.provider,
            "model": model_name,
            "run_version": args.run_version,
            "policy": policy,
            "shared_proposal_run_sha256": proposal_hash,
            "proxy_endpoint": OPENCODEX_CHAT_COMPLETIONS_URL if args.provider == "opencodex" else "openrouter",
        }
        write_issue_31_artifacts(output, report, suffix="immutable")
        metrics = _metrics(report, policy, args.fixture, strict_metrics)
        comparison["policies"][policy] = metrics
        if policy == "strict-v2":
            strict_metrics = metrics
    _append_only(args.output_root / "comparison-v4.json", comparison)
    _append_only(args.output_root / "comparison-v4.md", {"comparison": comparison})
    print(json.dumps(comparison, ensure_ascii=False))
    return 0 if all(value["eligible_for_selection"] for value in comparison["policies"].values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())

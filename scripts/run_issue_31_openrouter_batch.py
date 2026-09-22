"""Run a manifest-bound Issue #31 adjudication without mutating stored evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from palgam_ai.application.analysis.adjudicate_stored_evidence import (
    adjudicate_stored_contexts,
    build_issue_31_report,
    load_stored_contexts,
    write_issue_31_artifacts,
)
from palgam_ai.infrastructure.analysis.openrouter import (
    DEFAULT_OPENCODEX_MODEL,
    OPENCODEX_CHAT_COMPLETIONS_URL,
    configured_opencodex_model,
    configured_openrouter_model,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
METADATA_NAME = "immutable-run-metadata.json"
_CANONICAL_SLUG = re.compile(r"[a-z0-9+]+(?:-[a-z0-9+]+)*\Z")


def canonical_candidate_id(candidate_id: str) -> str:
    """Map preserved source IDs to the manifest's stable slug vocabulary."""

    return "-".join(candidate_id.strip().lower().split())


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _source_hashes(source_run: Path) -> dict[str, str]:
    files = sorted(path for path in source_run.rglob("*") if path.is_file())
    return {str(path.relative_to(source_run)): _sha256_file(path) for path in files}


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def load_candidate_manifest(path: Path) -> dict[str, Any]:
    """Load a deterministic, explicit non-empty candidate selection."""

    payload = json.loads(path.read_text(encoding="utf-8"))
    candidate_ids = payload.get("candidate_ids")
    if not isinstance(candidate_ids, list) or not all(isinstance(item, str) for item in candidate_ids):
        raise ValueError("candidate manifest candidate_ids must be a string list")
    normalized = tuple(sorted(canonical_candidate_id(item) for item in candidate_ids))
    if not normalized:
        raise ValueError("candidate manifest must select at least one candidate ID")
    if any(not _CANONICAL_SLUG.fullmatch(candidate_id) for candidate_id in normalized):
        raise ValueError("candidate manifest IDs must be nonempty canonical slugs")
    if len(set(normalized)) != len(normalized):
        raise ValueError("candidate manifest contains duplicate candidate IDs")
    return {
        "schema": payload.get("schema"),
        "candidate_ids": list(normalized),
        "sha256": hashlib.sha256(
            _canonical_json({"schema": payload.get("schema"), "candidate_ids": list(normalized)}).encode()
        ).hexdigest(),
    }


def _metadata(
    source_run: Path, manifest: dict[str, Any], provider: str, model: str, run_version: str, policy: str
) -> dict[str, Any]:
    return {
        "schema": "palgam_ai.issue_31_immutable_rerun.v1",
        "source_run": str(source_run.resolve()),
        "source_sha256": _source_hashes(source_run),
        "candidate_manifest": manifest,
        "provider": provider,
        "model": model,
        "run_version": run_version,
        "policy": policy,
    }


def _validate_existing_artifacts(output_run: Path, selected_ids: set[str]) -> None:
    for path in output_run.rglob("*.json"):
        if path.name == METADATA_NAME:
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        candidates: list[str] = []
        if isinstance(payload, dict) and isinstance(payload.get("candidate_id"), str):
            candidates.append(payload["candidate_id"])
        if isinstance(payload, dict) and isinstance(payload.get("seeds"), list):
            candidates.extend(item.get("candidate_id") for item in payload["seeds"] if isinstance(item, dict))
        if any(canonical_candidate_id(candidate) not in selected_ids for candidate in candidates):
            raise ValueError(f"output artifact contains candidate outside manifest: {path}")


def prepare_run(
    *,
    mode: str,
    source_run: Path,
    output_run: Path,
    candidate_manifest: Path,
    provider: str,
    model: str,
    run_version: str,
    policy: str = "strict-v2",
    metadata_enricher: Callable[[tuple], dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], tuple]:
    """Validate lifecycle and provenance before a provider object can be constructed."""

    if not source_run.is_dir():
        raise ValueError("source run must exist")
    manifest = load_candidate_manifest(candidate_manifest)
    selected_ids = set(manifest["candidate_ids"])
    entities_payload = json.loads((source_run / "entities.json").read_text(encoding="utf-8"))
    entities_by_id: dict[str, list[dict[str, Any]]] = {}
    for entity in entities_payload.get("entities", []):
        if isinstance(entity, dict) and isinstance(entity.get("id"), str):
            entities_by_id.setdefault(canonical_candidate_id(entity["id"]), []).append(entity)
    for candidate_id in manifest["candidate_ids"]:
        matches = entities_by_id.get(candidate_id, [])
        if len(matches) != 1:
            raise ValueError(f"manifest candidate must resolve to exactly one source entity: {candidate_id}")
        if not matches[0].get("scoring_eligible"):
            raise ValueError(f"manifest candidate is not scoring-eligible: {candidate_id}")
    contexts = load_stored_contexts(source_run)
    selected_contexts = tuple(
        context for context in contexts if canonical_candidate_id(context.candidate_id) in selected_ids
    )
    metadata = {
        **_metadata(source_run, manifest, provider, model, run_version, policy),
        **(metadata_enricher(selected_contexts) if metadata_enricher else {}),
    }
    if mode == "create":
        if output_run.exists():
            raise FileExistsError("create mode requires an absent output run")
        temporary = output_run.with_name(f".{output_run.name}.creating-{os.getpid()}")
        if temporary.exists():
            raise FileExistsError(f"temporary output already exists: {temporary}")
        temporary.mkdir(parents=True)
        (temporary / METADATA_NAME).write_text(_canonical_json(metadata) + "\n", encoding="utf-8")
        temporary.replace(output_run)
    elif mode == "resume":
        if not output_run.is_dir():
            raise FileNotFoundError("resume mode requires an existing output run")
        metadata_path = output_run / METADATA_NAME
        if not metadata_path.is_file():
            raise ValueError("resume output lacks immutable metadata")
        if json.loads(metadata_path.read_text(encoding="utf-8")) != metadata:
            raise ValueError("resume metadata does not match source, manifest, provider, model, run version, or policy")
        _validate_existing_artifacts(output_run, selected_ids)
    else:
        raise ValueError("mode must be create or resume")
    return metadata, selected_contexts


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", required=True, choices=("create", "resume"))
    parser.add_argument("--source-run", required=True, type=Path)
    parser.add_argument("--output-run", required=True, type=Path)
    parser.add_argument(
        "--candidate-manifest",
        required=True,
        type=Path,
        help="JSON with an explicit non-empty subset of scoring-eligible canonical candidate slugs",
    )
    parser.add_argument("--env-file", type=Path, default=REPO_ROOT / ".env")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--timeout", type=float, default=30)
    parser.add_argument("--provider", choices=("openrouter", "opencodex"), default="openrouter")
    parser.add_argument("--model")
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--contexts-only", action="store_true")
    parser.add_argument("--run-version", default="issue31-v3")
    parser.add_argument(
        "--policy",
        choices=("strict-v2", "context-v1", "fallback-v1", "context-fallback-v1", "counter-zero-v1"),
        default="strict-v2",
    )
    args = parser.parse_args()

    model_name = args.model or (
        DEFAULT_OPENCODEX_MODEL if args.provider == "opencodex" else "openrouter-default-free-fallbacks"
    )
    metadata, contexts = prepare_run(
        mode=args.mode,
        source_run=args.source_run,
        output_run=args.output_run,
        candidate_manifest=args.candidate_manifest,
        provider=args.provider,
        model=model_name,
        run_version=args.run_version,
        policy=args.policy,
    )
    if args.contexts_only:
        print(json.dumps(_context_summary(contexts), ensure_ascii=False))
        return 0
    entities_payload = json.loads((args.source_run / "entities.json").read_text(encoding="utf-8"))
    entities = {item["id"]: item for item in entities_payload["entities"]}
    if args.provider == "opencodex":
        model = configured_opencodex_model(model=model_name, timeout_seconds=args.timeout)
    else:
        model = configured_openrouter_model(
            env_file=args.env_file,
            timeout_seconds=args.timeout,
            **({"model": args.model, "fallback_models": ()} if args.model else {}),
        )
    namespace = f"{args.run_version}-{args.policy}-{args.provider}-{model_name}"
    results = adjudicate_stored_contexts(
        args.source_run,
        contexts,
        entities,
        model,
        limit=args.limit,
        checkpoint_namespace=namespace,
        workers=args.workers,
        allow_deterministic_fallback=args.provider == "openrouter",
        output_run=args.output_run,
        policy=args.policy,
    )
    report = build_issue_31_report(
        args.source_run,
        contexts,
        results,
        policy=args.policy,
        candidate_ids=metadata["candidate_manifest"]["candidate_ids"],
    )
    report["adjudicator"] = {
        "provider": args.provider,
        "model": model_name,
        "run_version": args.run_version,
        "policy": args.policy,
        "proxy_endpoint": OPENCODEX_CHAT_COMPLETIONS_URL if args.provider == "opencodex" else "openrouter",
        "deterministic_fallback": args.provider == "openrouter",
        "checkpoint_namespace": namespace,
        "candidate_manifest_sha256": metadata["candidate_manifest"]["sha256"],
    }
    json_path, markdown_path = write_issue_31_artifacts(args.output_run, report, suffix="immutable")
    print(json.dumps({**report["summary"], "json": str(json_path), "markdown": str(markdown_path)}, ensure_ascii=False))
    return 0


def _context_summary(contexts: tuple) -> dict:
    by_seed: dict[str, int] = {}
    for context in contexts:
        by_seed[context.candidate_id] = by_seed.get(context.candidate_id, 0) + 1
    return {"bounded_contexts": len(contexts), "by_seed": by_seed}


if __name__ == "__main__":
    raise SystemExit(main())

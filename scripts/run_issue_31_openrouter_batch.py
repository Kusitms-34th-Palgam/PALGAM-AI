"""Run the Issue #31 adjudication over preserved originals and write final artifacts."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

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


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("--env-file", type=Path, default=REPO_ROOT / ".env")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--timeout", type=float, default=30)
    parser.add_argument("--provider", choices=("openrouter", "opencodex"), default="openrouter")
    parser.add_argument("--model")
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--contexts-only", action="store_true")
    parser.add_argument("--run-version", default="issue31-v2")
    parser.add_argument("--checkpoint-namespace")
    parser.add_argument("--artifact-suffix")
    args = parser.parse_args()

    contexts = load_stored_contexts(args.run)
    if args.contexts_only:
        print(json.dumps(_context_summary(contexts), ensure_ascii=False))
        return 0

    entities_payload = json.loads((args.run / "entities.json").read_text(encoding="utf-8"))
    entities = {item["id"]: item for item in entities_payload["entities"]}
    if args.provider == "opencodex":
        selected_model = args.model or DEFAULT_OPENCODEX_MODEL
        model = configured_opencodex_model(model=selected_model, timeout_seconds=args.timeout)
    else:
        selected_model = args.model
        model = configured_openrouter_model(
            env_file=args.env_file,
            timeout_seconds=args.timeout,
            **({"model": selected_model, "fallback_models": ()} if selected_model else {}),
        )
    namespace = args.checkpoint_namespace or f"{args.run_version}-{args.provider}-{selected_model or 'default'}"
    results = adjudicate_stored_contexts(
        args.run,
        contexts,
        entities,
        model,
        limit=args.limit,
        checkpoint_namespace=namespace,
        workers=args.workers,
        allow_deterministic_fallback=args.provider == "openrouter",
    )
    report = build_issue_31_report(args.run, contexts, results)
    report["adjudicator"] = {
        "provider": args.provider,
        "model": selected_model or "openrouter-default-free-fallbacks",
        "run_version": args.run_version,
        "proxy_endpoint": OPENCODEX_CHAT_COMPLETIONS_URL if args.provider == "opencodex" else "openrouter",
        "deterministic_fallback": args.provider == "openrouter",
        "checkpoint_namespace": namespace,
    }
    suffix = args.artifact_suffix or (
        f"luna-{args.run_version}"
        if args.provider == "opencodex" and selected_model == DEFAULT_OPENCODEX_MODEL
        else namespace
    )
    json_path, markdown_path = write_issue_31_artifacts(args.run, report, suffix=suffix)
    print(
        json.dumps(
            {
                **report["summary"],
                "json": str(json_path),
                "markdown": str(markdown_path),
            },
            ensure_ascii=False,
        )
    )
    return 0


def _context_summary(contexts) -> dict:  # noqa: ANN001 - small CLI projection
    by_seed: dict[str, int] = {}
    for context in contexts:
        by_seed[context.candidate_id] = by_seed.get(context.candidate_id, 0) + 1
    return {"bounded_contexts": len(contexts), "by_seed": by_seed}


if __name__ == "__main__":
    raise SystemExit(main())

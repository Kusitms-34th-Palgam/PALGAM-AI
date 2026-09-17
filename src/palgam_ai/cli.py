"""Command-line entry point for scheduled PALGAM AI jobs."""

from __future__ import annotations

import argparse
import json
from collections.abc import Callable, Mapping
from pathlib import Path

from palgam_ai.application.collection.collect_sources import CollectionCoordinator
from palgam_ai.application.persistence.import_run import ImportManifestError, build_import_sql
from palgam_ai.domain.collection.models import CollectionRequest, CollectionRun
from palgam_ai.infrastructure.collection.public_api_collectors import (
    SUPPORTED_SOURCES,
    configured_public_api_collectors,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="PALGAM collection and analysis worker")
    parser.add_argument("command", nargs="?", choices=("collect", "analyze", "import-run", "run-daily"))
    parser.add_argument("--query", action="append", default=[], help="Collection query; repeat for multiple queries")
    parser.add_argument(
        "--source", action="append", choices=sorted(SUPPORTED_SOURCES), default=[], help="Public source ID"
    )
    parser.add_argument("--input", help="File-only import manifest for import-run")
    parser.add_argument("--output", help="Generated SQL output path for import-run")
    return parser


def main(
    argv: list[str] | None = None, *, commands: Mapping[str, Callable[[], None]] | None = None
) -> CollectionRun | None:
    """Dispatch only explicitly configured batch commands.

    Commands other than explicit ``collect`` stay side-effect free. Collection requires
    an explicit query and source selection; database composition waits for #11.
    """

    args = build_parser().parse_args(argv)
    if args.command and commands and args.command in commands:
        commands[args.command]()
        return None
    if args.command == "collect":
        if not args.query:
            build_parser().error("collect requires at least one --query")
        if not args.source:
            build_parser().error("collect requires at least one --source")
        if len(set(args.source)) != len(args.source):
            build_parser().error("collect requires each --source to be given once")
        run = _collect_public_api(tuple(args.query), tuple(args.source))
        print(_safe_run_json(run))
        return run
    if args.command == "import-run":
        if not args.input or not args.output:
            build_parser().error("import-run requires --input and --output")
        try:
            summary = build_import_sql(Path(args.input), Path(args.output))
        except ImportManifestError as exc:
            build_parser().error(str(exc))
        print(
            json.dumps(
                {
                    "blocks": summary.blocks,
                    "evidence": summary.evidence,
                    "skipped_evidence": summary.skipped_evidence,
                    "analyses": summary.analyses,
                    "output": str(summary.output),
                },
                ensure_ascii=False,
            )
        )
        return None
    return None


def _collect_public_api(queries: tuple[str, ...], source_ids: tuple[str, ...]) -> CollectionRun:
    collectors = configured_public_api_collectors()
    return CollectionCoordinator(collectors).collect(CollectionRequest(queries=queries, source_ids=source_ids))


def _safe_run_json(run: CollectionRun) -> str:
    """Emit result status only; raw source rows and credentials never reach stdout."""

    return json.dumps(
        {
            "run_id": str(run.run_id),
            "status": run.status.value,
            "sources": [{"source_id": row.source_id, "status": row.status.value} for row in run.source_results],
        },
        ensure_ascii=False,
    )


if __name__ == "__main__":
    main()

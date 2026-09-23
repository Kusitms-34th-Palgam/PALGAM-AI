"""Command-line entry point for scheduled PALGAM AI jobs."""

from __future__ import annotations

import argparse
import json
import os
from collections.abc import Callable, Mapping
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from palgam_ai.application.analysis.run_daily_stored_analysis import analyze_daily_saved_evidence
from palgam_ai.application.collection.collect_sources import CollectionCoordinator
from palgam_ai.application.collection.run_daily_evidence import collect_daily_evidence
from palgam_ai.application.collection.run_daily_frontier import DailyFrontier
from palgam_ai.application.collection.run_topic_frontier import CheckpointedTopicFrontierRun
from palgam_ai.application.persistence.import_run import ImportManifestError, build_import_sql
from palgam_ai.application.persistence.load_reviewed_detail import ReviewedLoadError, load_reviewed_detail
from palgam_ai.domain.collection.frontier import FrontierRun
from palgam_ai.domain.collection.models import CollectionRequest, CollectionRun
from palgam_ai.infrastructure.collection.insane_search_runtime import configured_insane_search_fetcher
from palgam_ai.infrastructure.collection.instagram_frontier import InsaneSearchTopicPageCollector
from palgam_ai.infrastructure.collection.public_api_collectors import (
    SUPPORTED_SOURCES,
    configured_public_api_collectors,
)
from palgam_ai.infrastructure.persistence.frontier_checkpoint_store import FileFrontierCheckpointStore
from palgam_ai.infrastructure.persistence.run_layout import RunLayout

SEOUL = ZoneInfo("Asia/Seoul")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="PALGAM collection and analysis worker")
    parser.add_argument(
        "command",
        nargs="?",
        choices=(
            "collect",
            "collect-frontier",
            "collect-daily-discovery",
            "collect-daily-evidence",
            "analyze-daily-evidence",
            "analyze",
            "import-run",
            "load-reviewed-detail",
            "run-daily",
        ),
    )
    parser.add_argument("--query", action="append", default=[], help="Collection query; repeat for multiple queries")
    parser.add_argument(
        "--source", action="append", choices=sorted(SUPPORTED_SOURCES), default=[], help="Public source ID"
    )
    parser.add_argument("--input", help="File-only import manifest for import-run")
    parser.add_argument("--output", help="Generated SQL output path for import-run")
    parser.add_argument("--run-date", help="Frontier run date in YYYY-MM-DD form")
    parser.add_argument("--run-id", help="Frontier run ID")
    parser.add_argument("--page-budget", type=int, help="Maximum frontier pages to request")
    parser.add_argument("--data-root", default="data", help="Root directory for preserved frontier runs")
    parser.add_argument("--selection", help="Reviewed daily candidate selection JSON")
    parser.add_argument("--query-budget", type=int, default=50, help="Maximum candidate evidence queries")
    parser.add_argument("--analysis-policy", default="strict-v2", help="Stored evidence policy version")
    for name in ("detail", "market", "lg", "mapping", "enrichment", "approval"):
        parser.add_argument(f"--{name}", help=f"Reviewed {name} JSON file for load-reviewed-detail")
    return parser


def main(
    argv: list[str] | None = None, *, commands: Mapping[str, Callable[[], None]] | None = None
) -> CollectionRun | FrontierRun | None:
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
    if args.command == "collect-frontier":
        if args.run_date is None or args.run_id is None or args.page_budget is None:
            build_parser().error("collect-frontier requires --run-date, --run-id, and --page-budget")
        try:
            run_date = _parse_run_date(args.run_date)
            run = _run_topic_frontier(Path(args.data_root), run_date, args.run_id, args.page_budget)
        except (RuntimeError, ValueError) as error:
            build_parser().error(str(error))
        print(_safe_frontier_json(run))
        return run
    if args.command == "run-daily":
        build_parser().error("run-daily is unavailable until the persisted analysis and BE load are connected")
    if args.command == "load-reviewed-detail":
        paths = (args.detail, args.market, args.lg, args.mapping, args.enrichment, args.approval)
        if any(path is None for path in paths):
            build_parser().error(
                "load-reviewed-detail requires --detail --market --lg --mapping --enrichment --approval"
            )
        try:
            count = load_reviewed_detail(*(Path(path) for path in paths), os.environ.get("PALGAM_DB_URL", ""))
        except ReviewedLoadError as error:
            build_parser().error(str(error))
        print(json.dumps({"loaded_snapshots": count}))
        return None
    if args.command == "collect-daily-discovery":
        if args.run_id is not None:
            build_parser().error("collect-daily-discovery uses a fixed run ID")
        try:
            run_date = _parse_run_date(args.run_date) if args.run_date else datetime.now(SEOUL).date()
            fetcher = InsaneSearchTopicPageCollector(configured_insane_search_fetcher())
            budget = 12 if args.page_budget is None else args.page_budget
            run = DailyFrontier(fetcher, Path(args.data_root), page_budget=budget).run(run_date)
        except (RuntimeError, ValueError) as error:
            build_parser().error(str(error))
        print(_safe_frontier_json(run))
        return run
    if args.command == "collect-daily-evidence":
        if not args.run_date or not args.selection:
            build_parser().error("collect-daily-evidence requires --run-date and --selection")
        try:
            run_date = _parse_run_date(args.run_date)
            root = Path(args.data_root)
            selection = Path(args.selection)
            result = collect_daily_evidence(
                root,
                run_date,
                selection,
                configured_insane_search_fetcher(),
                query_budget=args.query_budget,
            )
        except OSError:
            build_parser().error("daily evidence input is unavailable")
        except (RuntimeError, ValueError) as error:
            build_parser().error(str(error))
        print(json.dumps(result, ensure_ascii=False))
        return None
    if args.command == "analyze-daily-evidence":
        if not args.run_date:
            build_parser().error("analyze-daily-evidence requires --run-date")
        try:
            from palgam_ai.infrastructure.analysis.openrouter import configured_openrouter_model

            result = analyze_daily_saved_evidence(
                Path(args.data_root), _parse_run_date(args.run_date), configured_openrouter_model(),
                policy=args.analysis_policy,
            )
        except OSError:
            build_parser().error("saved daily analysis input is unavailable")
        except (RuntimeError, ValueError) as error:
            build_parser().error(str(error))
        print(json.dumps(result, ensure_ascii=False))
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


def _run_topic_frontier(root: Path, run_date: date, run_id: str, page_budget: int) -> FrontierRun:
    """Compose the documented engine-only frontier from the configured fetch adapter."""

    fetcher = InsaneSearchTopicPageCollector(configured_insane_search_fetcher())
    store = FileFrontierCheckpointStore(RunLayout(root, run_date, run_id))
    return CheckpointedTopicFrontierRun(fetcher, store).run(page_budget=page_budget)


def _parse_run_date(value: str) -> date:
    if len(value) != 10 or value[4] != "-" or value[7] != "-":
        raise ValueError("run date must be exactly YYYY-MM-DD")
    try:
        return date.fromisoformat(value)
    except ValueError as error:
        raise ValueError("run date must be a real calendar date") from error


def _safe_frontier_json(run: FrontierRun) -> str:
    """Emit checkpoint summary only; untrusted source text never reaches stdout."""

    return json.dumps(
        {
            "status": run.status.value,
            "collected_count": run.collected_count,
            "remaining_queue_count": run.remaining_queue_count,
        },
        ensure_ascii=False,
    )


if __name__ == "__main__":
    main()

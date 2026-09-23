"""공개 토픽 프론티어 1회 실행. insane-search 엔진을 수집 경계로만 쓴다."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

DEFAULT_SKILL_DIR = Path.home() / ".codex" / "skills" / "insane-search"


def load_engine_fetch(skill_dir: Path):
    """엔진은 저장소 의존성이 아니라 런타임 수집 도구다."""

    if not (skill_dir / "engine" / "__init__.py").is_file():
        raise SystemExit(f"insane-search engine not found: {skill_dir}")
    sys.path.insert(0, str(skill_dir))
    from engine import fetch

    return fetch


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", default="instagram-topic-frontier")
    parser.add_argument("--run-date", default=date.today().isoformat())
    parser.add_argument("--page-budget", type=int, default=12)
    parser.add_argument("--pace-seconds", type=float, default=1.5)
    parser.add_argument("--seeds", default="")
    parser.add_argument(
        "--skill-dir",
        default=os.environ.get("INSANE_SEARCH_SKILL_DIR", str(DEFAULT_SKILL_DIR)),
    )
    args = parser.parse_args()

    fetch = load_engine_fetch(Path(args.skill_dir).expanduser())

    from palgam_ai.application.collection.run_topic_frontier import CheckpointedTopicFrontierRun
    from palgam_ai.domain.collection.frontier import DEFAULT_FRONTIER_SEEDS
    from palgam_ai.infrastructure.collection.instagram_frontier import InsaneSearchTopicPageCollector
    from palgam_ai.infrastructure.persistence.frontier_checkpoint_store import FileFrontierCheckpointStore
    from palgam_ai.infrastructure.persistence.run_layout import RunLayout

    seeds = tuple(part.strip() for part in args.seeds.split(",") if part.strip()) or DEFAULT_FRONTIER_SEEDS
    layout = RunLayout(ROOT / "data", date.fromisoformat(args.run_date), args.run_id)
    store = FileFrontierCheckpointStore(layout)
    runner = CheckpointedTopicFrontierRun(
        InsaneSearchTopicPageCollector(fetch), store, pace_seconds=args.pace_seconds
    )

    run = runner.run(page_budget=args.page_budget, seeds=seeds)

    # 본문은 절대 출력하지 않는다. 상태와 분류만 보고한다.
    statuses = Counter(observation.status.value for observation in run.state.observations)
    categories = Counter(
        observation.error_category for observation in run.state.observations if observation.error_category
    )
    summary = {
        "run_directory": str(layout.run_directory),
        "run_status": run.status.value,
        "requests_this_run": run.collected_count,
        "remaining_queue_count": run.remaining_queue_count,
        "observation_count": len(run.state.observations),
        "status_counts": dict(statuses),
        "error_categories": dict(categories),
        "adjacent_slug_count": len(
            {slug for observation in run.state.observations for slug in observation.adjacent_slugs}
        ),
        "post_code_count": sum(len(observation.post_codes) for observation in run.state.observations),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

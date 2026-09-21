"""Derive reviewable household-task seeds from one saved Instagram frontier run."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", default="instagram-topic-frontier")
    parser.add_argument("--run-date", default=date.today().isoformat())
    args = parser.parse_args()

    from palgam_ai.application.analysis.extract_discovery_seeds import (
        TopicSeedRule,
        extract_discovery_seeds,
    )
    from palgam_ai.infrastructure.persistence.frontier_checkpoint_store import FileFrontierCheckpointStore
    from palgam_ai.infrastructure.persistence.run_layout import RunLayout

    layout = RunLayout(ROOT / "data", date.fromisoformat(args.run_date), args.run_id)
    state = FileFrontierCheckpointStore(layout).load_state()
    if state is None:
        raise SystemExit(f"frontier checkpoint not found: {layout.frontier_path}")

    rules = (
        TopicSeedRule(
            "washing-machine-drum-cleaning-powder",
            "세탁조 세척",
            "세탁기 통세척 세척 파우더 불편 구매 후기",
        ),
        TopicSeedRule(
            "how-to-clean-mold-in-shower",
            "욕실 곰팡이 청소",
            "욕실 곰팡이 청소 불편 제품 후기",
        ),
        TopicSeedRule(
            "kitchen-sink-toy-with-running-water",
            "주방 싱크대 놀이·물 사용 후 정리",
            "주방 싱크대 물놀이 정리 청소 불편 제품 후기",
        ),
        TopicSeedRule(
            "teen-bedroom-storage-solutions",
            "작은 침실 수납 정리",
            "작은 침실 수납 정리 불편 제품 후기",
        ),
        TopicSeedRule(
            "garage-storage-ideas-for-small-spaces",
            "협소 공간 수납 정리",
            "작은 공간 수납 정리 불편 제품 후기",
        ),
        TopicSeedRule(
            "amazon-bathroom-storage-solutions",
            "욕실 수납 정리",
            "욕실 수납 정리 불편 제품 후기",
        ),
        TopicSeedRule(
            "kitchen-gadgets-for-vegetable-prep",
            "채소 손질·조리 준비",
            "채소 손질 조리 준비 불편 제품 후기",
        ),
    )
    seeds = extract_discovery_seeds(state.observations, rules=rules)
    # The run manifest is immutable. Candidate derivation lives next to it, and
    # can be safely re-run only when the output name changes.
    output = layout.run_directory / "discovery-seeds-expanded.json"
    if output.exists():
        print(output)
        return 0
    output.write_text(
        json.dumps(
            {
                "schema": "palgam_ai.discovery_seed_run.v1",
                "outcome": "DISCOVERY_ONLY",
                "detail": "Instagram topic discovery; no candidate entity or score was generated.",
                "seeds": [asdict(seed) for seed in seeds],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

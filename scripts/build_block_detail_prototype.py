"""Build one prototype block-detail response from a reviewed JSON fixture."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from palgam_ai.application.analysis.build_block_detail import (
    block_detail_input_from_mapping,
    build_block_detail,
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()

    payload = json.loads(args.input.read_text(encoding="utf-8"))
    response = build_block_detail(block_detail_input_from_mapping(payload))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(response, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(response, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

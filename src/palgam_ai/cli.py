"""Command-line entry point for scheduled PALGAM AI jobs."""

from __future__ import annotations

import argparse


def main() -> None:
    parser = argparse.ArgumentParser(description="PALGAM collection and analysis worker")
    parser.add_argument("command", nargs="?", choices=("collect", "analyze", "run-daily"))
    parser.parse_args()


if __name__ == "__main__":
    main()

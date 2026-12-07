"""Command-line interface for syncing LeetCode accepted submissions."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from src.config import load_config
from src.leetcode_client import LeetCodeClient, LeetCodeError
from src.syncer import sync_submissions


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Sync accepted LeetCode submissions to this GitHub repository."
    )
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="Repository root directory (defaults to project root).",
    )
    parser.add_argument(
        "--full",
        action="store_true",
        help="Scan all submission pages instead of stopping at already-synced IDs.",
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        default=None,
        help="Optional cap on submission pages fetched in this run.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview changes without writing solution files or updating state.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        config = load_config(args.repo_root.resolve())
        client = LeetCodeClient(
            base_url=config.base_url,
            leetcode_session=config.leetcode_session,
            csrf_token=config.csrf_token,
            request_delay_seconds=config.request_delay_seconds,
        )
        report = sync_submissions(
            client,
            config,
            full_sync=args.full,
            max_pages=args.max_pages,
            dry_run=args.dry_run,
        )
    except LeetCodeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 1

    print(
        f"Sync complete for '{report.verified_username}': "
        f"{report.pages_fetched} page(s), {report.accepted_examined} accepted checked, "
        f"{report.solutions_written} written, {report.skipped_older} older skipped."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

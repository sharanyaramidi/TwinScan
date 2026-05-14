"""
CLI entry point — argument parsing and path validation.
Called by the `twinscan` console script defined in pyproject.toml.
"""

import argparse
import sys
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="twinscan",
        description="Find and remove duplicate files in a folder tree.",
        epilog=(
            "Examples:\n"
            "  twinscan ~/Downloads\n"
            "  twinscan ~/Documents --dry-run\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("folder", help="Path to the folder to scan")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show duplicates without deleting anything",
    )
    args = parser.parse_args()

    folder = Path(args.folder).resolve()

    if not folder.exists():
        print(f"Error: path not found: {folder}", file=sys.stderr)
        sys.exit(1)
    if not folder.is_dir():
        print(f"Error: not a directory: {folder}", file=sys.stderr)
        sys.exit(1)

    from twinscan.cli_ui import prompt
    prompt(folder, dry_run=args.dry_run)

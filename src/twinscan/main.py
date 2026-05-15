"""
main.py — CLI entry point for TwinScan.

Responsible for:
  - Parsing command-line arguments with argparse.
  - Validating the target folder path.
  - Handing off to the interactive terminal prompt.

This module is wired to the `twinscan` console script via pyproject.toml:

    [project.scripts]
    twinscan = "twinscan.main:main"

After installation (`pip install -e .`) you can run:

    twinscan /path/to/folder
    twinscan /path/to/folder --dry-run
"""

import argparse
import sys
from pathlib import Path


def main() -> None:
    """
    Entry point for the `twinscan` command-line tool.

    Parses arguments, validates the target folder, then launches the
    interactive duplicate-review prompt.

    Arguments (from the command line):
        folder      Path to the root folder to scan recursively.
        --dry-run   When set, duplicates are shown but no files are deleted.

    Exits with code 1 if the folder path does not exist or is not a directory.

    Examples:
        $ twinscan ~/Downloads
        $ twinscan ~/Documents --dry-run
    """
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
    parser.add_argument(
        "folder",
        help="Path to the folder to scan (all subfolders are included).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show duplicates without deleting anything.",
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

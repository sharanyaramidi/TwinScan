"""
zero_scan.py — Find and optionally remove zero-byte files in a folder tree.

A zero-byte file has no contents at all. They are often left behind by
crashed processes, failed downloads, or empty placeholders. TwinScan
excludes them from duplicate detection (an empty timesheet and an empty
__init__.py share the same SHA-256 hash but are not meaningful duplicates),
so this companion script handles them separately.

Entry point registered in pyproject.toml:
    zeroscan = "twinscan.zero_scan:main"

Usage:
    zeroscan /path/to/folder             # list zero-byte files
    zeroscan /path/to/folder --delete    # interactively delete them
    zeroscan /path/to/folder --dry-run   # show what would be deleted
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table
from rich import box

console = Console()


# ── Scanner ───────────────────────────────────────────────────────────────────

def find_zero_byte_files(folder: Path) -> list[Path]:
    """
    Recursively walk *folder* and return every file whose size is 0 bytes.

    Symlinks are skipped. Files that cannot be stat-ed (e.g. permission
    denied) are silently ignored.

    Args:
        folder: Root directory to scan. All subdirectories are included.

    Returns:
        A list of absolute Paths to every zero-byte file found, sorted
        alphabetically by full path for easy reading.
    """
    results: list[Path] = []

    with Progress(
        SpinnerColumn(),
        TextColumn("[bold blue]{task.description}"),
        console=console,
        transient=True,
    ) as bar:
        task = bar.add_task("Scanning…", total=None)

        for entry in folder.rglob("*"):
            if entry.is_symlink() or not entry.is_file():
                continue
            try:
                if entry.stat().st_size == 0:
                    results.append(entry)
            except OSError:
                continue

            bar.update(task, description=f"Scanning…  {len(results)} empty files found")

    return sorted(results)


# ── Display ───────────────────────────────────────────────────────────────────

def display(files: list[Path], folder: Path) -> None:
    """
    Render a Rich table listing all zero-byte files found.

    Each row shows the file index, name, and full path. The table header
    shows a summary of how many files were found and in which folder.

    Args:
        files:  Zero-byte files to display.
        folder: The root folder that was scanned (shown in the header).
    """
    tbl = Table(
        box=box.SIMPLE_HEAD,
        show_lines=False,
        header_style="bold",
        title=f"[bold]Zero-byte files in[/bold] [cyan]{folder}[/cyan]",
        title_justify="left",
        caption=f"{len(files)} empty file(s) found",
        caption_justify="left",
    )
    tbl.add_column("#",    style="dim",  width=5,  justify="right")
    tbl.add_column("Name", style="bold", min_width=20)
    tbl.add_column("Path", style="dim")

    for i, f in enumerate(files, 1):
        tbl.add_row(str(i), f.name, str(f.parent))

    console.print()
    console.print(tbl)


# ── Interactive delete prompt ─────────────────────────────────────────────────

def prompt_delete(files: list[Path], dry_run: bool = False) -> None:
    """
    Interactively ask the user whether to delete each zero-byte file.

    For every file the user is shown its name and path, then prompted to
    choose an action:

    - ``Y`` — move the file to the system Trash.
    - ``N`` — keep the file, move on to the next.
    - ``A`` — trash all remaining files without further prompting.
    - ``Q`` — quit immediately, no further deletions.

    In dry-run mode the prompt behaves identically except ``send2trash``
    is never called.

    Args:
        files:   Zero-byte files to review.
        dry_run: When ``True``, print actions without trashing anything.
    """
    from send2trash import send2trash

    deleted = 0
    remaining = list(files)

    console.print(
        "\n[bold]Delete prompt[/bold] — "
        "[green]Y[/green]=trash  [red]N[/red]=keep  "
        "[yellow]A[/yellow]=trash all  [red]Q[/red]=quit\n"
    )

    i = 0
    while i < len(remaining):
        f = remaining[i]
        console.print(f"  [bold]{f.name}[/bold]  [dim]{f.parent}[/dim]")
        choice = console.input("  [bold]>[/bold] ").strip().upper()

        if choice == "Y":
            _trash(f, dry_run)
            deleted += 1
            i += 1

        elif choice == "N":
            console.print("  [dim]Kept.[/dim]")
            i += 1

        elif choice == "A":
            # Trash this file and all remaining without prompting
            for f_remaining in remaining[i:]:
                _trash(f_remaining, dry_run)
                deleted += 1
            break

        elif choice == "Q":
            console.print("\n[dim]Stopped — no further deletions.[/dim]")
            break

        else:
            console.print("  [red]Type Y, N, A, or Q.[/red]")
            continue

        console.print()

    _summary(deleted, dry_run)


def _trash(f: Path, dry_run: bool) -> None:
    """
    Move a single file to the system Trash, or print a dry-run notice.

    Args:
        f:       Path to the file to trash.
        dry_run: When ``True``, only print what would happen.
    """
    if dry_run:
        console.print(f"  [dim](dry-run) would trash: {f.name}[/dim]")
        return
    try:
        from send2trash import send2trash
        send2trash(str(f))
        console.print(f"  [dim]→ Trashed: {f.name}[/dim]")
    except Exception as exc:
        console.print(f"  [red]Error trashing {f.name}: {exc}[/red]")


def _summary(deleted: int, dry_run: bool) -> None:
    """
    Print a one-line session summary.

    Args:
        deleted:  Number of files trashed (or that would have been).
        dry_run:  Adjusts the wording when no real deletions occurred.
    """
    label = "would have been trashed" if dry_run else "trashed"
    if deleted == 0:
        console.print("[dim]No files were deleted.[/dim]")
    else:
        console.print(
            f"\n[bold green]Done[/bold green]  ·  "
            f"{deleted} empty file(s) {label}."
        )


# ── Entry point ───────────────────────────────────────────────────────────────

def main() -> None:
    """
    Entry point for the ``zeroscan`` command.

    Parses arguments, validates the target folder, scans for zero-byte
    files, displays results, and optionally launches the delete prompt.

    Arguments (from the command line):
        folder      Root folder to scan recursively.
        --delete    Launch the interactive delete prompt after listing.
        --dry-run   Show what would be deleted without removing anything.
                    Implies --delete (no point dry-running without prompts).

    Exits with code 1 if the folder path is invalid.

    Examples:
        $ zeroscan ~/Desktop
        $ zeroscan ~/Desktop --delete
        $ zeroscan ~/Desktop --dry-run
    """
    parser = argparse.ArgumentParser(
        prog="zeroscan",
        description="Find zero-byte (empty) files in a folder tree.",
        epilog=(
            "Examples:\n"
            "  zeroscan ~/Desktop\n"
            "  zeroscan ~/Desktop --delete\n"
            "  zeroscan ~/Desktop --dry-run\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "folder",
        help="Path to the folder to scan (all subfolders are included).",
    )
    parser.add_argument(
        "--delete",
        action="store_true",
        help="Interactively choose which empty files to trash.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be deleted without removing anything.",
    )
    args = parser.parse_args()

    folder = Path(args.folder).resolve()

    if not folder.exists():
        print(f"Error: path not found: {folder}", file=sys.stderr)
        sys.exit(1)
    if not folder.is_dir():
        print(f"Error: not a directory: {folder}", file=sys.stderr)
        sys.exit(1)

    console.print(f"\n[bold]ZeroScan[/bold] — scanning [cyan]{folder}[/cyan]")

    files = find_zero_byte_files(folder)

    if not files:
        console.print("[green]✓ No zero-byte files found.[/green]\n")
        return

    display(files, folder)

    if args.delete or args.dry_run:
        prompt_delete(files, dry_run=args.dry_run)
    else:
        console.print(
            "\n[dim]Tip: run with [bold]--delete[/bold] to interactively "
            "trash these files, or [bold]--dry-run[/bold] to preview.[/dim]\n"
        )

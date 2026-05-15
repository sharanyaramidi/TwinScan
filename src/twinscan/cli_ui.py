"""
cli_ui.py — Interactive terminal UI for reviewing and resolving duplicate groups.

Uses the Rich library to render a coloured, panel-based prompt. For each
duplicate group the user chooses which file to keep; all other copies are
moved to the system Trash via send2trash.

Typical usage (called from main.py):
    from twinscan.cli_ui import prompt
    prompt(Path("/my/folder"), dry_run=False)
"""

from __future__ import annotations

from pathlib import Path

from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.progress import (
    BarColumn,
    Progress,
    SpinnerColumn,
    TaskProgressColumn,
    TextColumn,
)
from rich.table import Table

from .hasher import DuplicateGroup

# Shared Rich console — used by all functions in this module
console = Console()


# ── Formatting helpers ────────────────────────────────────────────────────────

def _fmt(n: int) -> str:
    """
    Format a byte count as a human-readable string.

    Converts raw bytes to the most appropriate unit (B, KB, MB, GB, or TB)
    with one decimal place.

    Args:
        n: Size in bytes. Must be a non-negative integer.

    Returns:
        A formatted string such as ``"4.2 MB"`` or ``"512.0 B"``.

    Example:
        >>> _fmt(4_398_046)
        '4.2 MB'
        >>> _fmt(512)
        '512.0 B'
    """
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.1f} {unit}"
        n //= 1024
    return f"{n:.1f} TB"


# ── Scan with live progress bar ───────────────────────────────────────────────

def _scan(folder: Path) -> list[DuplicateGroup]:
    """
    Run the two-pass scan pipeline and display a live Rich progress bar.

    Internally calls :func:`twinscan.scanner.scan` (pass 1) and
    :func:`twinscan.hasher.find_duplicates` (pass 2), updating the
    progress bar after each file is processed.

    The progress bar is ``transient=True`` — it disappears from the
    terminal once the scan completes, leaving only the results.

    Args:
        folder: Root directory to scan recursively.

    Returns:
        A list of :class:`~twinscan.hasher.DuplicateGroup` objects sorted
        by reclaimable bytes (largest first). An empty list means no
        duplicates were found.
    """
    from .scanner import scan
    from .hasher import find_duplicates

    with Progress(
        SpinnerColumn(),
        TextColumn("[bold blue]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        console=console,
        transient=True,
    ) as bar:
        task = bar.add_task("Walking directory tree…", total=None)

        def scan_cb(count: int) -> None:
            """Update the progress bar after each file is discovered."""
            bar.update(task, description=f"Walking…  {count:,} files found")

        size_groups = scan(folder, progress_cb=scan_cb)
        to_hash = sum(len(v) for v in size_groups.values())

        bar.update(
            task,
            total=to_hash,
            completed=0,
            description=f"Hashing {to_hash:,} candidate files…",
        )

        def hash_cb(done: int, total: int) -> None:
            """Update the progress bar after each file is hashed."""
            bar.update(task, completed=done)

        return find_duplicates(size_groups, progress_cb=hash_cb)


# ── Main interactive prompt loop ──────────────────────────────────────────────

def prompt(folder: Path, dry_run: bool = False) -> None:
    """
    Launch the interactive terminal prompt for reviewing duplicate groups.

    Scans *folder*, then presents each duplicate group as a Rich panel.
    The user types a key to decide what to keep:

    - ``K``   — keep the suggested file (shallowest path), trash the rest.
    - ``1``–``N`` — keep the numbered file instead, trash the rest.
    - ``S``   — skip this group, leave all files untouched.
    - ``Q``   — quit immediately; no further groups are processed.

    When *dry_run* is True the prompt behaves identically except that
    ``send2trash`` is never called — files are printed as "would trash"
    instead.

    Args:
        folder:   Root directory to scan. Passed directly to :func:`_scan`.
        dry_run:  When ``True``, simulate deletions without actually
                  removing any files. Defaults to ``False``.
    """
    console.print(f"\n[bold]TwinScan[/bold] — scanning [cyan]{folder}[/cyan]\n")

    groups = _scan(folder)

    if not groups:
        console.print("[green]✓ No duplicate files found.[/green]")
        return

    total_reclaimable = sum(g.reclaimable_bytes for g in groups)
    console.print(
        f"[bold yellow]Found {len(groups)} duplicate group(s)[/bold yellow]  ·  "
        f"[red]{_fmt(total_reclaimable)}[/red] reclaimable\n"
    )
    if dry_run:
        console.print("[dim italic](dry-run mode — no files will be deleted)\n[/dim italic]")

    deleted_count = 0
    freed_bytes = 0

    for idx, group in enumerate(groups, 1):
        keep = group.suggested_keep
        others = [f for f in group.files if f != keep]

        # Build the file table shown inside the panel
        tbl = Table(box=box.SIMPLE, show_header=False, padding=(0, 1))
        tbl.add_column("tag",   style="bold", width=5)
        tbl.add_column("path")
        tbl.add_column("depth", justify="right", style="dim", width=8)

        tbl.add_row(
            "[green][K][/green]",
            f"[green]{keep}[/green]",
            f"depth {len(keep.parts)}",
        )
        for i, f in enumerate(others, 1):
            tbl.add_row(
                f"[cyan][{i}][/cyan]",
                str(f),
                f"depth {len(f.parts)}",
            )

        console.print(Panel(
            tbl,
            title=(
                f"[bold]Group {idx} of {len(groups)}[/bold]"
                f"  ·  {_fmt(group.size)} each"
                f"  ·  SHA: {group.hash[:12]}…"
            ),
            title_align="left",
            border_style="blue",
        ))
        console.print(
            "  [green]K[/green] keep suggestion  "
            "[cyan]1…N[/cyan] keep this one instead  "
            "[yellow]S[/yellow] skip  [red]Q[/red] quit\n"
        )

        to_delete = _get_user_choice(group, others)

        # None signals the user typed Q
        if to_delete is None:
            console.print("\n[dim]Stopped — no further deletions.[/dim]")
            _summary(deleted_count, freed_bytes, dry_run)
            return

        if to_delete:
            deleted_count, freed_bytes = _trash_files(
                to_delete, group.size, deleted_count, freed_bytes, dry_run
            )

        console.print()

    _summary(deleted_count, freed_bytes, dry_run)


def _get_user_choice(
    group: DuplicateGroup,
    others: list[Path],
) -> list[Path] | None:
    """
    Block until the user enters a valid key for the current duplicate group.

    Accepts:
        - ``K`` — keep the suggested file; returns the list of files to delete.
        - ``1``–``N`` — keep the numbered file; returns the remaining files.
        - ``S`` — skip; returns an empty list (nothing deleted).
        - ``Q`` — quit; returns ``None`` to signal early exit.

    Args:
        group:  The current :class:`~twinscan.hasher.DuplicateGroup` being
                reviewed. Used to build the full delete list when the user
                picks a numbered alternative.
        others: The files that are NOT the suggested keep, pre-computed by
                the caller to avoid repeated filtering.

    Returns:
        A list of :class:`~pathlib.Path` objects to delete, an empty list
        to skip, or ``None`` to quit the session.
    """
    while True:
        choice = console.input("  [bold]>[/bold] ").strip().upper()

        if choice == "K":
            return others

        if choice == "S":
            return []

        if choice == "Q":
            return None

        if choice.isdigit():
            n = int(choice)
            if 1 <= n <= len(others):
                chosen = others[n - 1]
                return [f for f in group.files if f != chosen]
            console.print(f"  [red]Enter a number between 1 and {len(others)}.[/red]")

        else:
            console.print("  [red]Type K, a number, S, or Q.[/red]")


def _trash_files(
    files: list[Path],
    size_per_file: int,
    deleted_count: int,
    freed_bytes: int,
    dry_run: bool,
) -> tuple[int, int]:
    """
    Move a list of files to the system Trash and update running totals.

    Uses :func:`send2trash.send2trash` so files can be recovered from the
    OS Trash if needed. In dry-run mode the function prints what would
    happen but performs no deletions.

    Args:
        files:          Paths to move to Trash.
        size_per_file:  Byte size of each file (all files in a duplicate
                        group share the same size).
        deleted_count:  Running total of files deleted so far in this session.
        freed_bytes:    Running total of bytes freed so far in this session.
        dry_run:        When ``True``, print actions without trashing anything.

    Returns:
        Updated ``(deleted_count, freed_bytes)`` tuple reflecting any new
        deletions performed by this call.
    """
    if dry_run:
        for f in files:
            console.print(f"  [dim](dry-run) would trash: {f.name}[/dim]")
        return deleted_count, freed_bytes

    from send2trash import send2trash

    for f in files:
        try:
            send2trash(str(f))
            console.print(f"  [dim]→ Trashed: {f.name}[/dim]")
            deleted_count += 1
            freed_bytes += size_per_file
        except Exception as exc:
            console.print(f"  [red]Error trashing {f.name}: {exc}[/red]")

    return deleted_count, freed_bytes


# ── Session summary ───────────────────────────────────────────────────────────

def _summary(deleted: int, freed: int, dry_run: bool) -> None:
    """
    Print a one-line summary at the end of the session.

    Shows how many files were deleted and how much space was freed (or
    would have been freed in dry-run mode). Prints a quiet "nothing
    deleted" message when the session ended without any deletions.

    Args:
        deleted:  Total number of files moved to Trash during this session.
        freed:    Total bytes freed (or that would have been freed).
        dry_run:  When ``True``, adjusts the wording to reflect that no
                  actual deletions occurred.
    """
    if deleted == 0 and not dry_run:
        console.print("[dim]No files were deleted.[/dim]")
    else:
        label = "(would have freed)" if dry_run else "freed"
        console.print(
            f"\n[bold green]Done[/bold green]  ·  "
            f"{deleted} file(s) trashed  ·  {_fmt(freed)} {label}."
        )

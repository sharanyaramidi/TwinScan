"""
Terminal UI — interactive Rich prompt for reviewing duplicate groups.
Invoked via:  uv run twinscan.py /folder --cli
"""

from __future__ import annotations

from pathlib import Path

from rich.console import Console
from rich import box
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

console = Console()


# ── Formatting helpers ────────────────────────────────────────────────────────

def _fmt(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.1f} {unit}"
        n //= 1024
    return f"{n:.1f} TB"


# ── Scan with progress bar ────────────────────────────────────────────────────

def _scan(folder: Path) -> list[DuplicateGroup]:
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
            bar.update(task, description=f"Walking…  {count:,} files found")

        size_groups = scan(folder, progress_cb=scan_cb)
        to_hash = sum(len(v) for v in size_groups.values())

        bar.update(task, total=to_hash, completed=0,
                   description=f"Hashing {to_hash:,} candidate files…")

        def hash_cb(done: int, total: int) -> None:
            bar.update(task, completed=done)

        return find_duplicates(size_groups, progress_cb=hash_cb)


# ── Main prompt loop ──────────────────────────────────────────────────────────

def prompt(folder: Path, dry_run: bool = False) -> None:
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

        tbl = Table(box=box.SIMPLE, show_header=False, padding=(0, 1))
        tbl.add_column("tag", style="bold", width=5)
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

        to_delete: list[Path] = []
        while True:
            choice = console.input("  [bold]>[/bold] ").strip().upper()
            if choice == "K":
                to_delete = others
                break
            if choice == "S":
                break
            if choice == "Q":
                console.print("\n[dim]Stopped — no further deletions.[/dim]")
                _summary(deleted_count, freed_bytes, dry_run)
                return
            if choice.isdigit():
                n = int(choice)
                if 1 <= n <= len(others):
                    chosen = others[n - 1]
                    to_delete = [f for f in group.files if f != chosen]
                    break
                console.print(f"  [red]Enter a number between 1 and {len(others)}.[/red]")
            else:
                console.print("  [red]Type K, a number, S, or Q.[/red]")

        if to_delete:
            if dry_run:
                for f in to_delete:
                    console.print(f"  [dim](dry-run) would trash: {f.name}[/dim]")
            else:
                from send2trash import send2trash
                for f in to_delete:
                    try:
                        send2trash(str(f))
                        console.print(f"  [dim]→ Trashed: {f.name}[/dim]")
                        deleted_count += 1
                        freed_bytes += group.size
                    except Exception as exc:
                        console.print(f"  [red]Error trashing {f.name}: {exc}[/red]")

        console.print()

    _summary(deleted_count, freed_bytes, dry_run)


def _summary(deleted: int, freed: int, dry_run: bool) -> None:
    if deleted == 0 and not dry_run:
        console.print("[dim]No files were deleted.[/dim]")
    else:
        label = "(would have freed)" if dry_run else "freed"
        console.print(
            f"\n[bold green]Done[/bold green]  ·  "
            f"{deleted} file(s) trashed  ·  {_fmt(freed)} {label}."
        )

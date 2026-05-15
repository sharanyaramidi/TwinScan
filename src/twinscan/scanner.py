"""
scanner.py — Pass 1 of the duplicate detection pipeline.

Walks the folder tree and groups files by their byte size. Files that share
a size are candidates for exact hashing in pass 2. Files with a unique size
are discarded immediately — they cannot have duplicates by definition.

Symlinks are never followed to prevent infinite loops in circular directory
structures.

Typical usage:
    from twinscan.scanner import scan

    size_groups = scan(Path("/my/folder"), progress_cb=lambda n: print(n))
    # Returns {4096: [Path(...), Path(...)], 81920: [Path(...), Path(...)], ...}
"""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Callable


def scan(
    folder: Path,
    progress_cb: Callable[[int], None] | None = None,
) -> dict[int, list[Path]]:
    """
    Recursively walk *folder* and group files by their size in bytes.

    This is the first pass of the two-pass duplicate detection pipeline.
    Grouping by size is cheap (no I/O beyond stat calls) and eliminates
    roughly 95% of files before any hashing is needed.

    Args:
        folder:
            Root directory to scan. All subdirectories are included.
            Symlinks are silently skipped.
        progress_cb:
            Optional callback invoked after each file is discovered.
            Receives a single integer — the running total of files found
            so far. Useful for updating a progress bar.

    Returns:
        A dict mapping ``size_in_bytes -> [list of Paths]`` containing
        only size buckets with **2 or more** files. Buckets with a single
        file are dropped — a unique size guarantees unique contents.

    Raises:
        No exceptions are raised. Files that cannot be stat-ed (e.g. due
        to permission errors) are silently skipped.

    Example:
        >>> from pathlib import Path
        >>> groups = scan(Path("/tmp/photos"))
        >>> for size, paths in groups.items():
        ...     print(f"{size} bytes: {len(paths)} files")
    """
    size_map: dict[int, list[Path]] = defaultdict(list)
    count = 0

    for entry in folder.rglob("*"):
        # Skip symlinks and non-file entries (directories, sockets, etc.)
        if entry.is_symlink() or not entry.is_file():
            continue
        try:
            size = entry.stat().st_size
        except OSError:
            # Permission denied or file disappeared between walk and stat
            continue

        # Skip empty files — they all share the same SHA-256 hash but are
        # not meaningful duplicates (an empty timesheet ≠ an empty __init__.py)
        if size == 0:
            continue

        size_map[size].append(entry)
        count += 1
        if progress_cb:
            progress_cb(count)

    # Discard buckets with only one file — no duplicate possible
    return {size: paths for size, paths in size_map.items() if len(paths) >= 2}

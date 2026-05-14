"""
Pass 1: walk the folder tree, group files by size.
Files that share a size are candidates for hashing in pass 2.
Symlinks are never followed.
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
    Recursively walk *folder* and group files by byte size.

    Returns a dict {size_bytes: [path, ...]} containing only buckets
    with 2 or more files — anything with a unique size cannot be a
    duplicate and is discarded immediately.

    progress_cb(n) is called after every file found, where n is the
    running total of files discovered so far.
    """
    size_map: dict[int, list[Path]] = defaultdict(list)
    count = 0

    for entry in folder.rglob("*"):
        if entry.is_symlink() or not entry.is_file():
            continue
        try:
            size = entry.stat().st_size
        except OSError:
            continue

        size_map[size].append(entry)
        count += 1
        if progress_cb:
            progress_cb(count)

    return {size: paths for size, paths in size_map.items() if len(paths) >= 2}

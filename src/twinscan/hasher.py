"""
hasher.py — Pass 2 of the duplicate detection pipeline.

Computes SHA-256 digests for every candidate file produced by the scanner
and groups files whose digests match. Two files are confirmed duplicates if
and only if their full byte contents are identical — file names and paths
play no role in this decision.

Typical usage:
    from twinscan.hasher import find_duplicates

    groups = find_duplicates(size_groups, progress_cb=lambda d, t: ...)
    for g in groups:
        print(g.hash, g.reclaimable_bytes, g.files)
"""

from __future__ import annotations

import hashlib
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

_CHUNK = 65_536  # 64 KB — read files in chunks to keep memory usage low


@dataclass
class DuplicateGroup:
    """
    Represents a set of files with identical byte contents.

    Attributes:
        hash:  Full SHA-256 hex digest shared by all files in the group.
        size:  Size of each file in bytes (all files in a group are the
               same size because they have the same contents).
        files: List of absolute Paths to every duplicate copy found.
    """

    hash: str
    size: int
    files: list[Path]

    @property
    def suggested_keep(self) -> Path:
        """
        Return the file recommended as the copy to keep.

        The heuristic is **shallowest path** — the file with the fewest
        path components is considered the most likely "original". For
        example, ``/photos/IMG001.jpg`` (2 parts) is preferred over
        ``/photos/archive/backup/IMG001.jpg`` (4 parts).

        Returns:
            The Path with the smallest ``len(path.parts)`` value.
        """
        return min(self.files, key=lambda p: len(p.parts))

    @property
    def reclaimable_bytes(self) -> int:
        """
        Calculate how much disk space would be freed by deleting all
        duplicate copies except the one to keep.

        Returns:
            ``size * (number_of_copies - 1)`` in bytes.
        """
        return self.size * (len(self.files) - 1)


def _sha256(path: Path) -> str | None:
    """
    Compute the SHA-256 digest of a file's full contents.

    Reads the file in 64 KB chunks to avoid loading large files into
    memory all at once.

    Args:
        path: Absolute path to the file to hash.

    Returns:
        Lowercase hex digest string (64 characters), or ``None`` if the
        file could not be read (e.g. permission denied, file deleted
        between scan and hash).
    """
    h = hashlib.sha256()
    try:
        with open(path, "rb") as fh:
            while chunk := fh.read(_CHUNK):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None


def find_duplicates(
    size_groups: dict[int, list[Path]],
    progress_cb: Callable[[int, int], None] | None = None,
) -> list[DuplicateGroup]:
    """
    Hash every candidate file and return groups of identical files.

    This is the second pass of the duplicate detection pipeline. Only
    files that already share a byte size (from pass 1) are hashed here,
    which keeps the total I/O cost low.

    Args:
        size_groups:
            Output of ``scanner.scan()`` — a dict mapping
            ``size_in_bytes -> [list of Paths]``. Every path in every
            bucket is hashed.
        progress_cb:
            Optional callback invoked after each file is hashed.
            Receives ``(done: int, total: int)`` so callers can render
            a percentage progress bar.

    Returns:
        A list of :class:`DuplicateGroup` objects, each containing 2 or
        more files with identical contents. The list is sorted by
        ``reclaimable_bytes`` descending so the most impactful groups
        appear first.

    Raises:
        No exceptions are raised. Files that cannot be hashed are silently
        skipped (their entry is omitted from the results).

    Example:
        >>> groups = find_duplicates(size_groups)
        >>> for g in groups:
        ...     print(f"SHA: {g.hash[:8]}  copies: {len(g.files)}"
        ...           f"  save: {g.reclaimable_bytes} B")
    """
    # Count total candidates upfront for accurate progress reporting
    total = sum(len(paths) for paths in size_groups.values())
    done = 0

    # Map digest -> [(size, path), ...] to detect collisions across buckets
    hash_map: dict[str, list[tuple[int, Path]]] = defaultdict(list)

    for size, paths in size_groups.items():
        for path in paths:
            digest = _sha256(path)
            if digest is not None:
                hash_map[digest].append((size, path))
            done += 1
            if progress_cb:
                progress_cb(done, total)

    # Build DuplicateGroup objects for every hash that appears 2+ times
    groups: list[DuplicateGroup] = []
    for digest, entries in hash_map.items():
        if len(entries) < 2:
            continue
        size = entries[0][0]
        files = [entry[1] for entry in entries]
        groups.append(DuplicateGroup(hash=digest, size=size, files=files))

    # Show highest-impact groups first
    groups.sort(key=lambda g: g.reclaimable_bytes, reverse=True)
    return groups

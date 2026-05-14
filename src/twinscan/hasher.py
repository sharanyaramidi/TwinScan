"""
Pass 2: SHA-256 hash every candidate file, group by digest.
Two files are confirmed duplicates iff their hashes match — names and
paths are irrelevant.
"""

from __future__ import annotations

import hashlib
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

_CHUNK = 65_536  # 64 KB read chunks


@dataclass
class DuplicateGroup:
    hash: str
    size: int          # bytes per file
    files: list[Path]

    @property
    def suggested_keep(self) -> Path:
        """Return the file with the fewest path components (shallowest)."""
        return min(self.files, key=lambda p: len(p.parts))

    @property
    def reclaimable_bytes(self) -> int:
        """Space freed if all but one copy are deleted."""
        return self.size * (len(self.files) - 1)


def _sha256(path: Path) -> str | None:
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
    Hash every file in *size_groups* and return groups of files whose
    full contents are identical.

    Groups are sorted largest-reclaimable-space first so the most
    impactful duplicates appear at the top of the UI.

    progress_cb(done, total) is called after each file is hashed.
    """
    # Flatten all candidates for progress tracking
    all_candidates: list[tuple[int, Path]] = [
        (size, path)
        for size, paths in size_groups.items()
        for path in paths
    ]
    total = len(all_candidates)
    done = 0

    hash_map: dict[str, list[tuple[int, Path]]] = defaultdict(list)

    for size, paths in size_groups.items():
        for path in paths:
            digest = _sha256(path)
            if digest is not None:
                hash_map[digest].append((size, path))
            done += 1
            if progress_cb:
                progress_cb(done, total)

    groups: list[DuplicateGroup] = []
    for digest, entries in hash_map.items():
        if len(entries) < 2:
            continue
        size = entries[0][0]
        files = [e[1] for e in entries]
        groups.append(DuplicateGroup(hash=digest, size=size, files=files))

    groups.sort(key=lambda g: g.reclaimable_bytes, reverse=True)
    return groups

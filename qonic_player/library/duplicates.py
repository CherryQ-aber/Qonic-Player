"""Session-only exact file comparisons. Never writes the index or media."""
from __future__ import annotations

from collections import defaultdict
from concurrent.futures import CancelledError
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import stat
from threading import Event


@dataclass(frozen=True)
class Comparison:
    groups: tuple
    cache: dict
    skipped: int
    reads: int
    hits: int

    def representatives(self):
        return {key: group[0][0] for group in self.groups for key, _, _ in group}


def signature(info):
    return info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_dev, info.st_ino


def compare(records, previous, cancel: Event):
    """Group verified copies by size and SHA-256, preserving library order."""
    by_size = defaultdict(list)
    matches = defaultdict(list)
    seen, cache, missing = set(), {}, []
    skipped = reads = hits = 0

    def check():
        if cancel.is_set():
            raise CancelledError

    for record in records:
        check()
        path = Path(record.track.file_path)
        key = os.path.normcase(os.path.abspath(path))
        if key in seen:
            continue
        seen.add(key)
        try:
            meta = path.stat()
            if not stat.S_ISREG(meta.st_mode) or not meta.st_size:
                skipped += 1
                continue
            by_size[meta.st_size].append((record.track.track_id, path, key, signature(meta)))
        except FileNotFoundError:
            skipped += 1
            if key in previous:
                missing.append((key, record.track.track_id, path))
        except OSError:
            skipped += 1

    for size, candidates in by_size.items():
        if len(candidates) < 2 and candidates[0][2] not in previous:
            continue
        for track_id, path, key, before in candidates:
            check()
            try:
                if key in previous and previous[key][0] == before:
                    digest = previous[key][1]
                    hits += 1
                else:
                    sha = hashlib.sha256()
                    with path.open("rb") as stream:
                        # Windows reports different ctime via stat and fstat.
                        opened = signature(os.fstat(stream.fileno()))
                        if opened[:2] != before[:2] or opened[3:] != before[3:]:
                            skipped += 1
                            continue
                        while chunk := stream.read(1024 * 1024):
                            check()
                            sha.update(chunk)
                    reads += 1
                    digest = sha.hexdigest()
                if signature(path.stat()) != before:
                    skipped += 1
                    continue
            except OSError:
                skipped += 1
                continue
            cache[key] = before, digest
            matches[size, digest].append((track_id, str(path), True))

    # A missing former copy can never be selected as the display representative.
    for key, track_id, path in missing:
        before, digest = previous[key]
        if (before[0], digest) in matches:
            cache[key] = previous[key]
            matches[before[0], digest].append((track_id, str(path), False))
    check()
    return Comparison(tuple(tuple(v) for v in matches.values() if len(v) > 1),
                      cache, skipped, reads, hits)

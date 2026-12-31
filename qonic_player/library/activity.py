"""Read only proven local holdings. No account lookups or metadata scans."""
from __future__ import annotations

from concurrent.futures import CancelledError
import sqlite3
from threading import Lock
from weakref import finalize

from qonic_extension_api import Holdings
from .safety import mode


class HoldingCount:
    """Pin the confirmed WAL view now. Count on the bounded delivery worker."""

    def __init__(self, repository, group):
        self._lock = Lock()
        self._group = group
        self._result = None
        # This read-only connection crosses threads exactly once. Subsequent
        # consumers/retries share the integer. Rejected observations also close.
        db = sqlite3.connect(repository.database_path.as_uri() + "?mode=ro", uri=True,
                             timeout=0, check_same_thread=False)
        self._close = finalize(self, db.close)
        try:
            db.execute("BEGIN")
            db.execute("SELECT track_id FROM favorites LIMIT 1").fetchone()
        except BaseException:
            self._close()
            raise
        self._db = db

    def __call__(self):
        with self._lock:
            if self._result is None:
                self._result = measure(self._db, self._group)
                self._close()
            return self._result


def pin(repository, group):
    try:
        return HoldingCount(repository, group)
    except (OSError, sqlite3.Error):
        # The edit succeeded. Allow a fresh background measurement when
        # the nonblocking WAL pin is temporarily unavailable.
        return None


def _members(db):
    # Count only available catalog entries. In Safe mode a confirmed merged
    # family is one recording even when two file rows were favorited.
    value = "coalesce(e.leader,t.track_id)" if mode(db) == "safe" else "t.track_id"
    return f"""SELECT {value} AS identity, f.track_id IS NOT NULL AS liked FROM tracks t
        LEFT JOIN evidence e USING(track_id) LEFT JOIN favorites f USING(track_id)
        WHERE e.state IS NULL OR e.state IN ('ready','unchecked')"""


def count(db, group):
    if group == "playlists":
        # This table contains only the user's own lists, including explicit
        # folder imports. Automatic lists and online subscriptions live elsewhere.
        return db.execute("SELECT COUNT(*) FROM playlists").fetchone()[0]
    if group == "favorites":
        # Work from the usually much smaller favorites table. A normal
        # single-row edit must not sort and group the entire track collection.
        value = "COUNT(DISTINCT coalesce(e.leader,f.track_id))" if mode(db) == "safe" else "COUNT(*)"
        return db.execute(f"""SELECT {value} FROM favorites f LEFT JOIN evidence e USING(track_id)
                              WHERE e.state IS NULL OR e.state IN ('ready','unchecked')""").fetchone()[0]
    if group != "library":
        raise ValueError("Unknown local collection")
    return db.execute(f"SELECT COUNT(DISTINCT identity) FROM ({_members(db)})").fetchone()[0]


def measure(db, group):
    if group != "library":
        return count(db, group)
    # One local move, removal or merge can also change the available likes.
    return tuple(db.execute(f"""SELECT COUNT(*), COALESCE(SUM(liked), 0)
                                 FROM (SELECT MAX(liked) AS liked FROM ({_members(db)}) GROUP BY identity)""")
                 .fetchone())


def snapshot(repository, progress=lambda _: None, cancelled=lambda: False):
    """Read one WAL snapshot in bounded pages, and publish nothing on cancellation."""
    with repository._connect() as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        db.set_progress_handler(lambda: int(cancelled()), 1024)
        try:
            if cancelled():
                raise CancelledError()
            progress(5)
            playlists = count(db, "playlists")
            total = db.execute("SELECT COUNT(*) FROM tracks").fetchone()[0]
            rows = db.execute(f"SELECT MAX(liked) FROM ({_members(db)}) GROUP BY identity")
            library = favorites = 0
            step = 5
            while page := rows.fetchmany(512):
                if cancelled():
                    raise CancelledError()
                library += len(page)
                favorites += sum(x[0] for x in page)
                value = 10 + 85 * library // max(1, total)
                if value >= step + 5:
                    progress(value)
                    step = value
            if cancelled():
                raise CancelledError()
            progress(100)
            return Holdings(library, favorites, playlists)
        except sqlite3.OperationalError:
            if cancelled():
                raise CancelledError() from None
            raise
        finally:
            db.set_progress_handler(None, 0)

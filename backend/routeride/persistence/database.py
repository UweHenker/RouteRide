"""Short-lived SQLite connections and atomic transactions shared by repositories."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from routeride.domain.library import LibraryUnavailable

# How long a connection waits for another connection's lock before giving up (#232). A single
# failed history write ends the session's recording, so a short lock on a slow disk (virus
# scanner on the journal file) must not fail it; a genuinely stuck file still fails visibly.
SQLITE_BUSY_TIMEOUT_S = 10.0


class SQLiteDatabase:
    def __init__(self, path: Path) -> None:
        self.path = path
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            raise LibraryUnavailable("Local storage is unavailable") from None

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        connection = None
        try:
            connection = sqlite3.connect(
                self.path, timeout=SQLITE_BUSY_TIMEOUT_S, isolation_level=None
            )
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            yield connection
        except sqlite3.Error:
            raise LibraryUnavailable("Local storage is unavailable") from None
        finally:
            if connection is not None:
                connection.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        with self.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                yield connection
                connection.commit()
            except BaseException:
                connection.rollback()
                raise

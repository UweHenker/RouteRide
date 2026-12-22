"""A short lock by another connection waits instead of failing; a stuck lock still fails (#232)."""

import sqlite3
import threading
import time
from pathlib import Path

import pytest

from routeride.domain.library import LibraryUnavailable
from routeride.persistence import database as database_module
from routeride.persistence.database import SQLITE_BUSY_TIMEOUT_S, SQLiteDatabase

LOCK_HELD_S = 3.5  # longer than the old 3-s timeout


def _hold_write_lock(path: Path, held_s: float, locked: threading.Event) -> None:
    connection = sqlite3.connect(path, isolation_level=None)
    try:
        connection.execute("BEGIN EXCLUSIVE")
        locked.set()
        time.sleep(held_s)
        connection.execute("COMMIT")
    finally:
        connection.close()


def _prepare(path: Path) -> SQLiteDatabase:
    database = SQLiteDatabase(path)
    with database.transaction() as connection:
        connection.execute("CREATE TABLE item (value INTEGER)")
    return database


def test_busy_timeout_outlasts_a_lock_longer_than_three_seconds() -> None:
    assert SQLITE_BUSY_TIMEOUT_S >= 10


def test_read_and_write_wait_for_a_short_foreign_lock(tmp_path: Path) -> None:
    database = _prepare(tmp_path / "routeride.sqlite3")
    locked = threading.Event()
    holder = threading.Thread(target=_hold_write_lock, args=(database.path, LOCK_HELD_S, locked))
    holder.start()
    try:
        assert locked.wait(5)
        started = time.monotonic()
        with database.transaction() as connection:
            connection.execute("INSERT INTO item VALUES (1)")
        with database.connection() as connection:
            assert connection.execute("SELECT COUNT(*) FROM item").fetchone()[0] == 1
        assert time.monotonic() - started >= LOCK_HELD_S - 0.5
    finally:
        holder.join()


def test_a_lock_longer_than_the_timeout_still_fails_visibly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(database_module, "SQLITE_BUSY_TIMEOUT_S", 0.2)
    database = _prepare(tmp_path / "routeride.sqlite3")
    locked = threading.Event()
    holder = threading.Thread(target=_hold_write_lock, args=(database.path, 1.0, locked))
    holder.start()
    try:
        assert locked.wait(5)
        with pytest.raises(LibraryUnavailable), database.connection() as connection:
            connection.execute("SELECT COUNT(*) FROM item").fetchone()
    finally:
        holder.join()

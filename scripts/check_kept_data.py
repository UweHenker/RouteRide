"""Installer test (#274): the update from RouteRide to FreiRad keeps library, history and settings.

    check_kept_data.py save <data folder>    remember every stored row
    check_kept_data.py check <data folder>   every remembered row is still there unchanged
"""

import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path


def rows(folder: Path) -> dict[str, list[str]]:
    with closing(sqlite3.connect(folder / "routes.sqlite3")) as database:
        tables = [name for (name,) in database.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
        )]
        return {table: [repr(row) for row in database.execute(f'SELECT * FROM "{table}"')]
                for table in tables}


def main(action: str, folder: Path) -> None:
    remembered = folder / "kept-data.json"
    if action == "save":
        before = rows(folder)
        if sum(map(len, before.values())) == 0:
            raise SystemExit("Nothing stored: the check would prove nothing.")
        remembered.write_text(json.dumps(before), "utf-8")
        return
    before, now = json.loads(remembered.read_text("utf-8")), rows(folder)
    lost = {table: len(set(kept) - set(now.get(table, []))) for table, kept in before.items()}
    if any(lost.values()):
        raise SystemExit(f"Stored rows lost or changed by the update: {lost}")
    print({table: len(kept) for table, kept in before.items()}, "kept")


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]))

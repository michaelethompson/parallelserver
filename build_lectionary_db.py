#!/usr/bin/env python3
"""Build lectionary.db, a SQLite database of Revised Common Lectionary readings.

Currently populates only Gospel readings (reading_type = "gospel"); other
reading types can be added to lectionary_data.py and this script later.
"""

import sqlite3
from pathlib import Path

from lectionary_data import all_gospel_rows

DB_PATH = Path(__file__).parent / "lectionary.db"


def build(db_path: Path = DB_PATH) -> None:
    db_path.unlink(missing_ok=True)
    connection = sqlite3.connect(db_path)
    try:
        connection.execute(
            """
            CREATE TABLE readings (
                cycle TEXT NOT NULL,
                occasion TEXT NOT NULL,
                reading_type TEXT NOT NULL,
                reference TEXT NOT NULL,
                PRIMARY KEY (cycle, occasion, reading_type)
            )
            """
        )
        connection.executemany(
            "INSERT INTO readings (cycle, occasion, reading_type, reference) VALUES (?, ?, 'gospel', ?)",
            list(all_gospel_rows()),
        )
        connection.commit()
    finally:
        connection.close()


if __name__ == "__main__":
    build()
    print(f"Wrote {DB_PATH}")

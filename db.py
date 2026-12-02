"""SQLite storage for local scan history."""

import os
import sqlite3
import sys
import tempfile
from contextlib import closing, contextmanager
from pathlib import Path

from checker import InvalidURL, redact_url


LEGACY_DB = Path(__file__).resolve().with_name("x7.db")


def default_database_path():
    if os.name == "nt":
        folder = Path(os.environ["LOCALAPPDATA"]) if os.environ.get("LOCALAPPDATA") else Path.home() / "AppData" / "Local"
        return folder / "X7" / "x7.db"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "X7" / "x7.db"
    xdg = Path(os.environ.get("XDG_DATA_HOME", ""))
    folder = xdg if xdg.is_absolute() else Path.home() / ".local" / "share"
    return folder / "x7" / "x7.db"


DB_NAME = default_database_path()
SCHEMA_VERSION = 1


def configured_database():
    if explicit := os.getenv("X7_DATABASE") or os.getenv("X7_DB_PATH"):
        return Path(explicit)
    DB_NAME.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if DB_NAME.exists() or not LEGACY_DB.is_file():
        return DB_NAME

    handle, name = tempfile.mkstemp(prefix=".x7-migration-", dir=DB_NAME.parent)
    os.close(handle)
    staged = Path(name)
    try:
        with closing(sqlite3.connect(LEGACY_DB.as_uri() + "?mode=ro", uri=True)) as old:
            with closing(sqlite3.connect(staged)) as new:
                old.backup(new)
        try:
            if os.name == "nt":
                os.rename(staged, DB_NAME)
            else:
                os.link(staged, DB_NAME)
        except FileExistsError:
            pass
    finally:
        staged.unlink(missing_ok=True)
    return DB_NAME


@contextmanager
def get_connection(database=DB_NAME):
    with closing(sqlite3.connect(database)) as conn, conn:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA secure_delete = ON")
        yield conn


def init_db(database=DB_NAME):
    with get_connection(database) as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS scans (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                url TEXT NOT NULL,
                verdict TEXT NOT NULL,
                score INTEGER NOT NULL,
                reasons TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        if conn.execute("PRAGMA user_version").fetchone()[0] >= SCHEMA_VERSION:
            return

        for row in conn.execute("SELECT id, url FROM scans"):
            try:
                redacted = redact_url(row["url"])
            except InvalidURL:
                redacted = "(invalid legacy URL removed)"
            if redacted != row["url"]:
                conn.execute("UPDATE scans SET url = ? WHERE id = ?", (redacted, row["id"]))
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def save_scan(url, verdict, score, reasons, *, database=DB_NAME):
    with get_connection(database) as conn:
        conn.execute(
            "INSERT INTO scans (url, verdict, score, reasons) VALUES (?, ?, ?, ?)",
            (redact_url(url), verdict, score, " | ".join(reasons)),
        )


@contextmanager
def scan_rows(limit=-1, *, database=DB_NAME):
    with get_connection(database) as conn:
        yield conn.execute(
            "SELECT id, url, verdict, score, reasons, created_at FROM scans ORDER BY id DESC LIMIT ?",
            (limit,),
        )


def get_recent_scans(limit=10, *, database=DB_NAME):
    with scan_rows(limit, database=database) as rows:
        return rows.fetchall()


def clear_scans(*, database=DB_NAME):
    with get_connection(database) as conn:
        conn.execute("DELETE FROM scans")

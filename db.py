"""SQLite storage for local scan history."""

import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from checker import InvalidURL, redact_url


DB_NAME = Path(__file__).resolve().with_name("x7.db")
SCHEMA_VERSION = 1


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

"""Save project notes locally and move them between X7 installations and AI models."""

import argparse
import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from db import DB_NAME, get_connection


@contextmanager
def memory_connection(database):
    with get_connection(database) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS project_memory (
                title TEXT PRIMARY KEY NOT NULL,
                body TEXT NOT NULL
            )
        """)
        yield conn


def validate_note(title, body):
    for value, label, limit in ((title, "Title", 150), (body, "Note", 120_000)):
        if not isinstance(value, str) or not value.strip() or len(value) > limit or "\x00" in value:
            raise ValueError(f"{label} must contain text and be at most {limit:,} characters.")
        value.encode("utf-8")


def remember(database, title, body):
    validate_note(title, body)
    with memory_connection(database) as conn:
        conn.execute("""
            INSERT INTO project_memory (title, body) VALUES (?, ?)
            ON CONFLICT(title) DO UPDATE SET body = excluded.body
        """, (title, body))


def export_memory(database, destination):
    with memory_connection(database) as conn:
        rows = conn.execute("SELECT title, body FROM project_memory ORDER BY title")
        notes = [dict(row) for row in rows]
    with destination.open("x", encoding="utf-8", newline="\n") as output:
        json.dump({"format": "x7-project-memory", "version": 1, "notes": notes}, output,
                  ensure_ascii=False, indent=2)
        output.write("\n")
    return len(notes)


def import_memory(database, source):
    snapshot = json.loads(source.read_text(encoding="utf-8-sig"))
    if (not isinstance(snapshot, dict) or set(snapshot) != {"format", "version", "notes"}
            or snapshot["format"] != "x7-project-memory" or type(snapshot["version"]) is not int
            or snapshot["version"] != 1 or not isinstance(snapshot["notes"], list)):
        raise ValueError("Expected an X7 project memory export (version 1).")

    notes = {}
    for note in snapshot["notes"]:
        if not isinstance(note, dict) or set(note) != {"title", "body"}:
            raise ValueError("Each note must have a title and body.")
        title, body = note["title"], note["body"]
        validate_note(title, body)
        if title in notes:
            raise ValueError(f"Duplicate title in the export: {title!r}.")
        notes[title] = body

    added = 0
    with memory_connection(database) as conn:
        conn.execute("BEGIN IMMEDIATE")
        for title, body in notes.items():
            existing = conn.execute("SELECT body FROM project_memory WHERE title = ?", (title,)).fetchone()
            if existing is None:
                conn.execute("INSERT INTO project_memory (title, body) VALUES (?, ?)", (title, body))
                added += 1
            elif existing["body"] != body:
                raise ValueError(f"A local note with different text already uses the title {title!r}.")
    return added


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=os.getenv("X7_DATABASE") or DB_NAME,
                        help="SQLite file (defaults to X7_DATABASE or x7.db)")
    commands = parser.add_subparsers(dest="command", required=True)
    save = commands.add_parser("remember", help="save or replace a note from a UTF-8 text file")
    save.add_argument("title")
    save.add_argument("file", type=Path)
    commands.add_parser("export", help="write a new JSON handoff file").add_argument("file", type=Path)
    commands.add_parser("import", help="merge notes from a JSON handoff").add_argument("file", type=Path)
    args = parser.parse_args(argv)

    try:
        if args.command == "remember":
            remember(args.database, args.title, args.file.read_text(encoding="utf-8-sig"))
            print("Saved 1 note.")
        elif args.command == "export":
            print(f"Exported {export_memory(args.database, args.file)} note(s).")
        else:
            print(f"Imported {import_memory(args.database, args.file)} new note(s).")
    except (OSError, ValueError, RecursionError, sqlite3.Error) as error:
        parser.exit(1, f"X7 project memory: {error}\n")


if __name__ == "__main__":
    main()

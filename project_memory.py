"""Save project notes locally and move them between X7 installations and AI models."""

import argparse
import hashlib
import json
import os
import sqlite3
import tempfile
from contextlib import contextmanager
from pathlib import Path

from db import DB_NAME, get_connection

MAX_NOTE_CHARS = 120_000
MAX_PACKAGE_BYTES = 16 * 1024 * 1024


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
    for value, label, limit in ((title, "Title", 150), (body, "Note", MAX_NOTE_CHARS)):
        if not isinstance(value, str) or not value.strip() or len(value) > limit or "\x00" in value:
            raise ValueError(f"{label} must contain text and be at most {limit:,} characters.")
        value.encode("utf-8")


def remember(database, title, body, *, replace=True):
    validate_note(title, body)
    with memory_connection(database) as conn:
        conflict = "UPDATE SET body=excluded.body" if replace else "NOTHING"
        result = conn.execute(f"INSERT INTO project_memory(title, body) VALUES (?, ?) ON CONFLICT(title) DO {conflict}",
                              (title, body))
        if result.rowcount == 0:
            raise ValueError("A note already uses this title. Choose a different title.")


def search_memory(database, query="", page=1, page_size=20):
    with memory_connection(database) as conn:
        conn.create_function("casefold", 1, str.casefold, deterministic=True)
        rows = conn.execute("""SELECT rowid AS id, title, substr(body,1,160) AS excerpt
                               FROM project_memory
                               WHERE ?='' OR instr(casefold(title), ?) OR instr(casefold(body), ?)
                               ORDER BY title COLLATE NOCASE, title LIMIT ? OFFSET ?""",
                            (query, query.casefold(), query.casefold(), page_size + 1, (page - 1) * page_size)).fetchall()
    return rows[:page_size], len(rows) > page_size


def read_note(database, note_id):
    with memory_connection(database) as conn:
        return conn.execute("SELECT rowid AS id,title,body FROM project_memory WHERE rowid=?", (note_id,)).fetchone()


def note_version(note):
    return hashlib.sha256((note["title"] + "\0" + note["body"]).encode("utf-8")).hexdigest()


def change_note(database, note_id, version, body=None):
    with memory_connection(database) as conn:
        conn.execute("BEGIN IMMEDIATE")
        note = conn.execute("SELECT title,body FROM project_memory WHERE rowid=?", (note_id,)).fetchone()
        if not note or note_version(note) != version:
            raise ValueError("The note changed. Reopen it before saving or deleting.")
        if body is None:
            conn.execute("DELETE FROM project_memory WHERE rowid=?", (note_id,))
        else:
            validate_note(note["title"], body)
            conn.execute("UPDATE project_memory SET body=? WHERE rowid=?", (body, note_id))


def export_memory(database, destination):
    count = 0
    written = 0
    staged = None
    try:
        with tempfile.NamedTemporaryFile(dir=destination.parent, prefix=".x7-memory-", delete=False) as output:
            staged = Path(output.name)

            def write(text):
                nonlocal written
                chunk = text.encode("utf-8")
                written += len(chunk)
                if written > MAX_PACKAGE_BYTES:
                    raise ValueError("Project memory exceeds the 16 MiB handoff limit.")
                output.write(chunk)

            write('{"format":"x7-project-memory","version":1,"notes":[')
            with memory_connection(database) as conn:
                for row in conn.execute("SELECT title, body FROM project_memory ORDER BY title"):
                    if count:
                        write(",")
                    write("\n" + json.dumps(dict(row), ensure_ascii=False))
                    count += 1
            write("\n]}\n")
            output.flush()
            os.fsync(output.fileno())
        if os.name == "nt":
            os.rename(staged, destination)  # Windows rename refuses to replace an existing file.
        else:
            os.link(staged, destination)
    finally:
        if staged is not None:
            staged.unlink(missing_ok=True)
    return count


def read_bounded_utf8(source, limit):
    with source.open("rb") as file:
        data = file.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"Input exceeds the {limit:,}-byte limit.")
    return data.decode("utf-8-sig")


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate field in the export: {key!r}.")
        result[key] = value
    return result


def import_memory(database, source):
    snapshot = json.loads(read_bounded_utf8(source, MAX_PACKAGE_BYTES), object_pairs_hook=unique_fields)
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
            body = read_bounded_utf8(args.file, MAX_NOTE_CHARS * 4 + 3).replace("\r\n", "\n").replace("\r", "\n")
            remember(args.database, args.title, body)
            print("Saved 1 note.")
        elif args.command == "export":
            print(f"Exported {export_memory(args.database, args.file)} note(s).")
        else:
            print(f"Imported {import_memory(args.database, args.file)} new note(s).")
    except (OSError, ValueError, RecursionError, sqlite3.Error) as error:
        parser.exit(1, f"X7 project memory: {error}\n")


if __name__ == "__main__":
    main()

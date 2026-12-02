import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from db import get_recent_scans, init_db, save_scan
from project_memory import export_memory, import_memory, remember


SCRIPT = Path(__file__).resolve().parents[1] / "project_memory.py"


class ProjectMemoryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.database = self.folder / "x7.db"

    def run_cli(self, database, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), *map(str, args)], cwd=self.folder,
            env={**os.environ, "X7_DATABASE": str(database)},
            capture_output=True, text=True, check=True,
        )

    def test_cli_round_trip_between_databases_across_processes(self):
        note = self.folder / "note.txt"
        note.write_text("Café deployment\nUse the local build.", encoding="utf-8-sig")
        target = self.folder / "other.db"
        export = self.folder / "handoff.json"
        restored = self.folder / "restored.json"
        self.run_cli(self.database, "remember", "Deployment", note)
        self.run_cli(self.database, "export", export)
        self.assertIn("Imported 1 new", self.run_cli(target, "import", export).stdout)
        self.assertIn("Imported 0 new", self.run_cli(target, "import", export).stdout)
        self.run_cli(target, "export", restored)
        self.assertEqual(restored.read_bytes(), export.read_bytes())
        self.assertEqual(json.loads(restored.read_text(encoding="utf-8")), {
            "format": "x7-project-memory", "version": 1,
            "notes": [{"title": "Deployment", "body": "Café deployment\nUse the local build."}],
        })

    def test_conflict_rolls_back_new_notes(self):
        original = self.folder / "original.json"
        restored = self.folder / "restored.json"
        incoming = self.folder / "incoming.json"
        other = self.folder / "other.db"
        remember(self.database, "Z", "Keep this")
        export_memory(self.database, original)
        remember(other, "A", "Would have been inserted first")
        remember(other, "Z", "Conflicts")
        export_memory(other, incoming)
        with self.assertRaisesRegex(ValueError, "different text"):
            import_memory(self.database, incoming)
        export_memory(self.database, restored)
        self.assertEqual(original.read_bytes(), restored.read_bytes())

    def test_bad_version_and_duplicate_titles_leave_database_untouched(self):
        source = self.folder / "incoming.json"
        note = {"title": "Duplicate", "body": "Content"}
        for version, notes in ((True, [note]), (2, [note]), (1, [note, note])):
            with self.subTest(version=version, notes=notes):
                source.write_text(json.dumps({
                    "format": "x7-project-memory", "version": version, "notes": notes,
                }), encoding="utf-8")
                with self.assertRaises(ValueError):
                    import_memory(self.database, source)
                self.assertFalse(self.database.exists())

    def test_memory_coexists_with_scan_history_and_preserves_existing_export(self):
        init_db(self.database)
        save_scan("https://example.com/path", "safe", 0, [], database=self.database)
        remember(self.database, "Decision", "Old text")
        remember(self.database, "Decision", "New text")
        export = self.folder / "handoff.json"
        export_memory(self.database, export)
        original = json.loads(export.read_text(encoding="utf-8"))
        self.assertEqual(original["notes"], [{"title": "Decision", "body": "New text"}])
        remember(self.database, "Decision", "Later edit")
        with self.assertRaises(FileExistsError):
            export_memory(self.database, export)
        self.assertEqual(json.loads(export.read_text(encoding="utf-8")), original)
        self.assertEqual(get_recent_scans(database=self.database)[0]["url"], "https://example.com")

    def test_oversized_transfers_leave_no_partial_file_or_database(self):
        output = self.folder / "handoff.json"
        remember(self.database, "Decision", "Text" * 100)
        with patch("project_memory.MAX_PACKAGE_BYTES", 128):
            with self.assertRaisesRegex(ValueError, "handoff limit"):
                export_memory(self.database, output)
            self.assertFalse(output.exists())
            self.assertEqual(list(self.folder.glob(".x7-memory-*")), [])
            output.write_bytes(b" " * 129)
            restored = self.folder / "restore.db"
            with self.assertRaisesRegex(ValueError, "byte limit"):
                import_memory(restored, output)
            self.assertFalse(restored.exists())

    def test_duplicate_json_fields_are_rejected(self):
        source = self.folder / "handoff.json"
        source.write_text('{"format":"x7-project-memory","version":2,"version":1,"notes":[]}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Duplicate field"):
            import_memory(self.database, source)
        self.assertFalse(self.database.exists())
